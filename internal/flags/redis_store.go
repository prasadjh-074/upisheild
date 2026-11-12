package flags

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"sync"
	"time"

	"github.com/redis/go-redis/v9"
)

const (
	DefaultCandidateTTL = 24 * time.Hour
	defaultRedisPrefix  = "upishield:candidates"
)

// RedisStore persists the latest candidate for each account and a bounded
// recent-candidate list. Account records receive a fresh TTL on every Put.
type RedisStore struct {
	mu       sync.Mutex
	client   *redis.Client
	ttl      time.Duration
	capacity int
	prefix   string
}

// NewRedisStore connects to addr and verifies availability before returning.
// addr may be host:port or a redis:// URL.
func NewRedisStore(ctx context.Context, addr string, ttl time.Duration, capacity int) (*RedisStore, error) {
	return NewRedisStoreWithPrefix(ctx, addr, ttl, capacity, defaultRedisPrefix)
}

// NewRedisStoreWithPrefix is useful for isolated tests and multiple local
// demos sharing one Redis instance.
func NewRedisStoreWithPrefix(ctx context.Context, addr string, ttl time.Duration, capacity int, prefix string) (*RedisStore, error) {
	if strings.TrimSpace(addr) == "" {
		return nil, errors.New("redis address is required")
	}
	if ttl <= 0 {
		ttl = DefaultCandidateTTL
	}
	if capacity <= 0 {
		capacity = 1000
	}
	if strings.TrimSpace(prefix) == "" {
		prefix = defaultRedisPrefix
	}
	options := &redis.Options{}
	var err error
	if strings.HasPrefix(addr, "redis://") || strings.HasPrefix(addr, "rediss://") {
		options, err = redis.ParseURL(addr)
		if err != nil {
			return nil, fmt.Errorf("parse redis address: %w", err)
		}
	} else {
		options.Addr = addr
	}
	client := redis.NewClient(options)
	if err := client.Ping(ctx).Err(); err != nil {
		_ = client.Close()
		return nil, fmt.Errorf("redis ping: %w", err)
	}
	return &RedisStore{client: client, ttl: ttl, capacity: capacity, prefix: prefix}, nil
}

func (s *RedisStore) Put(flag Candidate) (Candidate, error) {
	flag.ID = 0
	flag.ExpiresAt = time.Now().Add(s.ttl)
	return s.persist(flag)
}
func (s *RedisStore) Mirror(flag Candidate) (Candidate, error) { return s.persist(flag) }
func (s *RedisStore) persist(flag Candidate) (Candidate, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if !flag.Active(time.Now()) {
		return flag, nil
	}
	ctx := context.Background()
	fresh := flag.ID == 0
	flag = sanitizeCandidate(flag)
	// Preserve mirrored IDs and advance the Redis sequence above them. This
	// store supports one API writer, not independent writers during a partition.
	id, err := s.client.Eval(ctx, `local n=tonumber(redis.call('GET',KEYS[1]) or '0'); local p=tonumber(ARGV[1]); if p==0 then n=n+1 else n=math.max(n,p) end; redis.call('SET',KEYS[1],n); if p==0 then return n else return p end`, []string{s.idKey()}, flag.ID).Uint64()
	if err != nil {
		return Candidate{}, err
	}
	flag.ID = id
	data, err := json.Marshal(flag)
	if err != nil {
		return Candidate{}, err
	}
	// Absolute PXAT avoids extending a candidate on failure recovery. The list
	// key may live longer, but each entry is independently expiry-filtered.
	_, err = s.client.Eval(ctx, `
 local d=cjson.decode(ARGV[1]); local old=redis.call('GET',KEYS[1]);
 if not old or tonumber(cjson.decode(old).id)<=tonumber(d.id) then redis.call('SET',KEYS[1],ARGV[1],'PXAT',ARGV[2]) end;
 local present=false; if ARGV[5]=='false' then for _,v in ipairs(redis.call('LRANGE',KEYS[2],0,-1)) do if cjson.decode(v).id==d.id then present=true; break end end end;
 if not present then
  if redis.call('LLEN',KEYS[2])>=tonumber(ARGV[3]) then redis.call('INCR',KEYS[3]) end;
  redis.call('LPUSH',KEYS[2],ARGV[1]); redis.call('LTRIM',KEYS[2],0,tonumber(ARGV[3])-1);
 end;
 redis.call('PEXPIRE',KEYS[2],ARGV[4]); return 1`, []string{s.accountKey(flag.AccountID), s.recentKey(), s.droppedKey()}, string(data), flag.ExpiresAt.UnixMilli(), s.capacity, s.ttl.Milliseconds(), fmt.Sprint(fresh)).Result()
	return flag, err
}
func (s *RedisStore) RecentCandidates(limit int) ([]Candidate, error) {
	if limit <= 0 || limit > s.capacity {
		limit = s.capacity
	}
	values, err := s.client.LRange(context.Background(), s.recentKey(), 0, int64(s.capacity-1)).Result()
	if err != nil {
		return nil, err
	}
	result := make([]Candidate, 0, len(values))
	for _, value := range values {
		var flag Candidate
		if err := json.Unmarshal([]byte(value), &flag); err != nil {
			return nil, fmt.Errorf("decode Redis candidate: %w", err)
		}
		if flag.Active(time.Now()) && len(result) < limit {
			result = append(result, flag)
		}
	}
	return result, nil
}

func (s *RedisStore) CandidateForAccount(account string) (Candidate, bool, error) {
	value, err := s.client.Get(context.Background(), s.accountKey(account)).Result()
	if errors.Is(err, redis.Nil) {
		return Candidate{}, false, nil
	}
	if err != nil {
		return Candidate{}, false, err
	}
	var flag Candidate
	if err := json.Unmarshal([]byte(value), &flag); err != nil {
		return Candidate{}, false, fmt.Errorf("decode Redis account candidate: %w", err)
	}
	if !flag.Active(time.Now()) {
		return Candidate{}, false, nil
	}
	return flag, true, nil
}

func (s *RedisStore) Length() (int, error) {
	items, err := s.RecentCandidates(s.capacity)
	return len(items), err
}

func (s *RedisStore) DroppedCount() (uint64, error) {
	dropped, err := s.client.Get(context.Background(), s.droppedKey()).Uint64()
	if errors.Is(err, redis.Nil) {
		return 0, nil
	}
	return dropped, err
}

// LastID seeds failover after an API restart. Looking up an old account must
// not lower the identity floor used by newly accepted fallback candidates.
func (s *RedisStore) LastID() (uint64, error) {
	v, err := s.client.Get(context.Background(), s.idKey()).Uint64()
	if errors.Is(err, redis.Nil) {
		return 0, nil
	}
	return v, err
}

func (s *RedisStore) Backend() string { return "redis" }

// TTL returns the remaining account-candidate TTL for verification and
// operational diagnostics.
func (s *RedisStore) TTL(ctx context.Context, account string) (time.Duration, error) {
	return s.client.TTL(ctx, s.accountKey(account)).Result()
}

func (s *RedisStore) Close() error {
	if s == nil || s.client == nil {
		return nil
	}
	return s.client.Close()
}

func (s *RedisStore) accountKey(account string) string { return s.prefix + ":account:" + account }
func (s *RedisStore) recentKey() string                { return s.prefix + ":recent" }
func (s *RedisStore) idKey() string                    { return s.prefix + ":next_id" }
func (s *RedisStore) droppedKey() string               { return s.prefix + ":dropped" }
