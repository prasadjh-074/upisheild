package flags

import (
	"context"
	"fmt"
	"os"
	"sync"
	"testing"
	"time"
)

func newIntegrationRedisStore(t *testing.T, ttl time.Duration) *RedisStore {
	t.Helper()
	addr := os.Getenv("UPISHIELD_REDIS_TEST_ADDR")
	if addr == "" {
		t.Skip("UPISHIELD_REDIS_TEST_ADDR is not configured")
	}
	prefix := fmt.Sprintf("upishield:test:%d", time.Now().UnixNano())
	store, err := NewRedisStoreWithPrefix(context.Background(), addr, ttl, 8, prefix)
	if err != nil {
		t.Skipf("Redis integration instance unavailable: %v", err)
	}
	t.Cleanup(func() {
		keys, _ := store.client.Keys(context.Background(), prefix+":*").Result()
		if len(keys) > 0 {
			_ = store.client.Del(context.Background(), keys...).Err()
		}
		_ = store.Close()
	})
	return store
}

func TestRedisCandidateStorageAndTTLRefresh(t *testing.T) {
	store := newIntegrationRedisStore(t, 5*time.Second)
	candidate := testCandidate(t, "9001")
	score := 0.91
	candidate.ModelScore = &score
	candidate.ReasonCodes = []string{"FANIN_3", "PASSTHRU_99"}
	if _, err := store.Put(candidate); err != nil {
		t.Fatal(err)
	}
	found, ok, err := store.CandidateForAccount("9001")
	if err != nil || !ok {
		t.Fatalf("candidate found=%v err=%v", ok, err)
	}
	if found.ModelScore == nil || *found.ModelScore != score || found.Decision != "manual_review_candidate" || found.ReleaseStatus != ManualReviewOnly {
		t.Fatalf("stored candidate=%+v", found)
	}
	ctx := context.Background()
	configuredTTL := 5 * time.Second
	firstTTL, err := store.client.PTTL(ctx, store.accountKey("9001")).Result()
	if err != nil || firstTTL <= 0 || firstTTL > configuredTTL {
		t.Fatalf("initial PTTL=%s err=%v", firstTTL, err)
	}
	time.Sleep(1200 * time.Millisecond)
	countedDownTTL, err := store.client.PTTL(ctx, store.accountKey("9001")).Result()
	if err != nil || countedDownTTL <= 0 || countedDownTTL >= firstTTL {
		t.Fatalf("counted-down PTTL=%s initial=%s err=%v", countedDownTTL, firstTTL, err)
	}
	second := candidate
	second.DetectionTimestamp++
	if _, err := store.Put(second); err != nil {
		t.Fatal(err)
	}
	refreshedTTL, err := store.client.PTTL(ctx, store.accountKey("9001")).Result()
	if err != nil {
		t.Fatalf("refreshed PTTL read failed: %v", err)
	}
	if refreshedTTL <= countedDownTTL {
		t.Fatalf("PTTL did not rise after refresh: counted_down=%s refreshed=%s", countedDownTTL, refreshedTTL)
	}
	if refreshedTTL < configuredTTL-500*time.Millisecond || refreshedTTL > configuredTTL {
		t.Fatalf("refreshed PTTL=%s is not close to configured TTL=%s", refreshedTTL, configuredTTL)
	}
}

func TestRedisDefaultCandidateTTLIs24Hours(t *testing.T) {
	store := newIntegrationRedisStore(t, DefaultCandidateTTL)
	candidate := testCandidate(t, "9002")
	if _, err := store.Put(candidate); err != nil {
		t.Fatal(err)
	}
	pttl, err := store.client.PTTL(context.Background(), store.accountKey("9002")).Result()
	if err != nil {
		t.Fatal(err)
	}
	if pttl <= 23*time.Hour+59*time.Minute || pttl > 24*time.Hour {
		t.Fatalf("default 24-hour TTL produced PTTL=%s", pttl)
	}
}

func TestRedisCandidateExpiresAndLookupClears(t *testing.T) {
	store := newIntegrationRedisStore(t, 100*time.Millisecond)
	candidate := testCandidate(t, "9003")
	if _, err := store.Put(candidate); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		_, ok, err := store.CandidateForAccount("9003")
		if err != nil {
			t.Fatal(err)
		}
		if !ok {
			return
		}
		time.Sleep(20 * time.Millisecond)
	}
	t.Fatal("candidate remained visible after its Redis TTL elapsed")
}

func TestRedisRecentExpiryAndRecoveryDoNotExtendTTL(t *testing.T) {
	primary := newIntegrationRedisStore(t, 180*time.Millisecond)
	r := NewResilientStore(primary, NewStore(8))
	first, err := r.Put(testCandidate(t, "9100"))
	if err != nil {
		t.Fatal(err)
	}
	time.Sleep(110 * time.Millisecond)
	second, err := r.Put(testCandidate(t, "9101"))
	if err != nil {
		t.Fatal(err)
	}
	// Explicitly exercise memory fallback, then recover against the real Redis.
	r.mu.Lock()
	r.deactivate()
	r.mu.Unlock()
	before := second.ExpiresAt
	if err := r.Recover(); err != nil {
		t.Fatal(err)
	}
	got, ok, err := r.CandidateForAccount("9101")
	if err != nil || !ok || !got.ExpiresAt.Equal(before) || got.ID != second.ID {
		t.Fatal("recovery changed identity/expiry")
	}
	time.Sleep(time.Until(first.ExpiresAt) + 20*time.Millisecond)
	for _, store := range []CandidateStore{primary, r, r.fallback} {
		if _, ok, err := store.CandidateForAccount("9100"); err != nil || ok {
			t.Fatalf("expired candidate active %T", store)
		}
		rows, err := store.RecentCandidates(8)
		if err != nil {
			t.Fatal(err)
		}
		for _, f := range rows {
			if f.AccountID == "9100" {
				t.Fatalf("expired recent entry %T", store)
			}
		}
	}
}
func TestRedisConcurrentWritesPreserveLatestID(t *testing.T) {
	primary := newIntegrationRedisStore(t, time.Second)
	r := NewResilientStore(primary, NewStore(8))
	var wg sync.WaitGroup
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 10; j++ {
				if _, err := r.Put(Candidate{AccountID: "9200"}); err != nil {
					t.Error(err)
				}
				r.CandidateForAccount("9200")
				r.RecentCandidates(8)
			}
		}()
	}
	wg.Wait()
	rows, err := r.RecentCandidates(8)
	if err != nil {
		t.Fatal(err)
	}
	got, ok, err := r.CandidateForAccount("9200")
	if err != nil || !ok || len(rows) == 0 || got.ID != rows[0].ID {
		t.Fatal("inconsistent latest candidate")
	}
}

func TestRestartedAPIFallbackCannotReuseAnOlderRedisID(t *testing.T) {
	p := newIntegrationRedisStore(t, time.Second)
	var latest Candidate
	for i := 0; i < 5; i++ {
		var err error
		latest, err = p.Put(Candidate{AccountID: fmt.Sprint(9300 + i)})
		if err != nil {
			t.Fatal(err)
		}
	}
	r := NewResilientStore(p, NewStore(8))
	r.CandidateForAccount("9300")
	r.mu.Lock()
	r.deactivate()
	r.mu.Unlock()
	fresh, err := r.Put(Candidate{AccountID: "9400"})
	if err != nil || fresh.ID <= latest.ID {
		t.Fatalf("fallback ID reused after restart: latest=%d new=%d err=%v", latest.ID, fresh.ID, err)
	}
	if err := r.Recover(); err != nil {
		t.Fatal(err)
	}
	next, err := r.Put(Candidate{AccountID: "9401"})
	if err != nil || next.ID <= fresh.ID {
		t.Fatal("recovery did not advance ID floor")
	}
}
