package flags

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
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
	if s == nil || s.client == nil {
		return Candidate{}, errors.New("redis store is not initialized")
	}
	flag = sanitizeCandidate(flag)
	id, err := s.client.Incr(context.Background(), s.idKey()).Result()
	if err != nil {
		return Candidate{}, err
	}
	flag.ID = uint64(id)
	data, err := json.Marshal(flag)
	if err != nil {
		return Candidate{}, err
	}
	ctx := context.Background()
	currentLength, err := s.client.LLen(ctx, s.recentKey()).Result()
	if err != nil {
		return Candidate{}, err
	}
	pipe := s.client.TxPipeline()
	pipe.Set(ctx, s.accountKey(flag.AccountID), data, s.ttl)
	pipe.LPush(ctx, s.recentKey(), data)
	pipe.LTrim(ctx, s.recentKey(), 0, int64(s.capacity-1))
	pipe.Expire(ctx, s.recentKey(), s.ttl)
	if currentLength >= int64(s.capacity) {
		pipe.Incr(ctx, s.droppedKey())
	}
	if _, err := pipe.Exec(ctx); err != nil {
		return Candidate{}, err
	}
	return flag, nil
}

func (s *RedisStore) RecentCandidates(limit int) ([]Candidate, error) {
	if limit <= 0 || limit > s.capacity {
		limit = s.capacity
	}
	values, err := s.client.LRange(context.Background(), s.recentKey(), 0, int64(limit-1)).Result()
	if err != nil {
		return nil, err
	}
	result := make([]Candidate, 0, len(values))
	for _, value := range values {
		var flag Candidate
		if err := json.Unmarshal([]byte(value), &flag); err != nil {
			return nil, fmt.Errorf("decode Redis candidate: %w", err)
		}
		result = append(result, flag)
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
	return flag, true, nil
}

func (s *RedisStore) Length() (int, error) {
	length, err := s.client.LLen(context.Background(), s.recentKey()).Result()
	return int(length), err
}

func (s *RedisStore) DroppedCount() (uint64, error) {
	dropped, err := s.client.Get(context.Background(), s.droppedKey()).Uint64()
	if errors.Is(err, redis.Nil) {
		return 0, nil
	}
	return dropped, err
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
