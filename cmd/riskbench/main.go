// Command riskbench measures successful GET /risk/{account} latency against a
// running local API. It intentionally measures the real HTTP path, including
// Redis-backed lookup and JSON response handling.
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"runtime"
	"sort"
	"strings"
	"time"

	"github.com/redis/go-redis/v9"
)

func main() {
	apiURL := flag.String("api-url", "http://127.0.0.1:8080", "running UPIShield API base URL")
	account := flag.String("account", "42", "numeric account to seed and benchmark")
	redisAddr := flag.String("redis-addr", os.Getenv("UPISHIELD_REDIS_ADDR"), "Redis address for server details")
	samples := flag.Int("samples", 10000, "number of /risk requests")
	warmup := flag.Int("warmup", 100, "warmup requests excluded from measurement")
	flag.Parse()
	if *samples < 1 || *warmup < 0 {
		fatal("samples must be positive and warmup must be non-negative")
	}
	base := strings.TrimRight(*apiURL, "/")
	client := &http.Client{Timeout: 10 * time.Second}
	health := getHealth(client, base)
	if health.Store != "redis" {
		fatal(fmt.Sprintf("API health reports store=%q; start the API with Redis before measuring", health.Store))
	}
	seed(client, base, *account)
	for i := 0; i < *warmup; i++ {
		getRisk(client, base, *account)
	}

	latencies := make([]time.Duration, 0, *samples)
	errors := 0
	for i := 0; i < *samples; i++ {
		started := time.Now()
		if err := getRisk(client, base, *account); err != nil {
			errors++
			continue
		}
		latencies = append(latencies, time.Since(started))
	}
	sort.Slice(latencies, func(i, j int) bool { return latencies[i] < latencies[j] })
	fmt.Printf("UPIShield /risk/{account} Redis latency\n")
	fmt.Printf("sample_count=%d successful=%d errors=%d\n", *samples, len(latencies), errors)
	if len(latencies) > 0 {
		fmt.Printf("p50_ms=%.3f p95_ms=%.3f p99_ms=%.3f\n", percentile(latencies, .50), percentile(latencies, .95), percentile(latencies, .99))
	}
	fmt.Printf("redis_address=%s redis_version=%s machine=%s/%s cpus=%d\n", *redisAddr, redisVersion(*redisAddr), runtime.GOOS, runtime.GOARCH, runtime.NumCPU())
}

type healthResponse struct {
	Store string `json:"store"`
}

func getHealth(client *http.Client, base string) healthResponse {
	response, err := client.Get(base + "/health")
	if err != nil {
		fatal("health request: " + err.Error())
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK {
		fatal(fmt.Sprintf("health status=%d", response.StatusCode))
	}
	var health healthResponse
	if err := json.NewDecoder(response.Body).Decode(&health); err != nil {
		fatal("decode health: " + err.Error())
	}
	return health
}

func seed(client *http.Client, base, account string) {
	body := fmt.Sprintf(`{"account_id":%q,"event_timestamp":%d,"detection_timestamp":%d,"amount":1,"reason_codes":["BENCHMARK_RULE"]}`, account, time.Now().Unix(), time.Now().Unix())
	response, err := client.Post(base+"/api/flags", "application/json", strings.NewReader(body))
	if err != nil {
		fatal("seed request: " + err.Error())
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusAccepted {
		fatal(fmt.Sprintf("seed status=%d", response.StatusCode))
	}
}

func getRisk(client *http.Client, base, account string) error {
	response, err := client.Get(base + "/risk/" + account)
	if err != nil {
		return err
	}
	defer response.Body.Close()
	_, _ = io.Copy(io.Discard, response.Body)
	if response.StatusCode != http.StatusOK {
		return fmt.Errorf("status=%d", response.StatusCode)
	}
	return nil
}

func redisVersion(addr string) string {
	if strings.TrimSpace(addr) == "" {
		return "unknown"
	}
	options := &redis.Options{Addr: addr}
	if strings.HasPrefix(addr, "redis://") || strings.HasPrefix(addr, "rediss://") {
		parsed, err := redis.ParseURL(addr)
		if err != nil {
			return "unknown"
		}
		options = parsed
	}
	client := redis.NewClient(options)
	defer client.Close()
	info, err := client.Info(context.Background(), "server").Result()
	if err != nil {
		return "unknown"
	}
	for _, line := range strings.Split(info, "\n") {
		if strings.HasPrefix(line, "redis_version:") {
			return strings.TrimSpace(strings.TrimPrefix(line, "redis_version:"))
		}
	}
	return "unknown"
}

func percentile(values []time.Duration, q float64) float64 {
	index := int(float64(len(values)-1) * q)
	return float64(values[index]) / float64(time.Millisecond)
}

func fatal(message string) {
	fmt.Fprintln(os.Stderr, "riskbench:", message)
	os.Exit(1)
}
