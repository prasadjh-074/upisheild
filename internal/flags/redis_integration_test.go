package flags

import (
	"context"
	"fmt"
	"os"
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
