package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"testing"
	"time"

	"upishield/internal/api"
	"upishield/internal/flags"
)

func TestRedisBackedRiskAndCompatibleRoutes(t *testing.T) {
	addr := os.Getenv("UPISHIELD_REDIS_TEST_ADDR")
	if addr == "" {
		t.Skip("UPISHIELD_REDIS_TEST_ADDR is not configured")
	}
	prefix := fmt.Sprintf("upishield:api-test:%d", time.Now().UnixNano())
	redisStore, err := flags.NewRedisStoreWithPrefix(context.Background(), addr, time.Minute, 8, prefix)
	if err != nil {
		t.Skipf("Redis integration instance unavailable: %v", err)
	}
	defer redisStore.Close()
	server := api.NewServer(flags.NewResilientStore(redisStore, flags.NewStore(8)), flags.NewHub(8))
	if recorder := request(t, server, "POST", "/api/flags", validPayload()); recorder.Code != 202 {
		t.Fatalf("post status=%d body=%s", recorder.Code, recorder.Body.String())
	}
	risk := request(t, server, "GET", "/risk/42", "")
	var riskPayload map[string]any
	if err := json.NewDecoder(risk.Body).Decode(&riskPayload); err != nil {
		t.Fatal(err)
	}
	if risk.Code != 200 || riskPayload["flagged"] != true || riskPayload["decision"] != "manual_review_candidate" {
		t.Fatalf("risk status=%d payload=%v", risk.Code, riskPayload)
	}
	flagsResponse := request(t, server, "GET", "/api/flags?limit=1", "")
	if flagsResponse.Code != 200 || !strings.Contains(flagsResponse.Body.String(), "42") {
		t.Fatalf("flags status=%d body=%s", flagsResponse.Code, flagsResponse.Body.String())
	}
	health := request(t, server, "GET", "/health", "")
	if health.Code != 200 || !strings.Contains(health.Body.String(), `"store":"redis"`) {
		t.Fatalf("health status=%d body=%s", health.Code, health.Body.String())
	}
}
