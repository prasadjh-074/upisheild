// Command deliverybench measures candidate POST-to-SSE delivery latency
// against a running local UPIShield API.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"time"
)

func main() {
	apiURL := flag.String("api-url", "http://127.0.0.1:8080", "running UPIShield API base URL")
	samples := flag.Int("samples", 1000, "number of measured POST-to-SSE candidate deliveries")
	warmup := flag.Int("warmup", 20, "warmup deliveries excluded from measurements")
	timeout := flag.Duration("timeout", 5*time.Second, "maximum time allowed for each POST and SSE delivery")
	flag.Parse()
	if *samples < 1 || *warmup < 0 || *timeout <= 0 {
		fatal("samples must be positive, warmup non-negative, and timeout positive")
	}
	base := strings.TrimRight(*apiURL, "/")
	client := &http.Client{Timeout: *timeout}
	health := getHealth(client, base)
	if health.Status != "ok" || health.Subscribers < 0 {
		fatal("API health check did not return a usable response")
	}

	streamClient := &http.Client{}
	request, err := http.NewRequest(http.MethodGet, base+"/events", nil)
	if err != nil {
		fatal("create SSE request: " + err.Error())
	}
	streamResponse, err := streamClient.Do(request)
	if err != nil {
		fatal("open SSE stream: " + err.Error())
	}
	if streamResponse.StatusCode != http.StatusOK || !strings.HasPrefix(streamResponse.Header.Get("Content-Type"), "text/event-stream") {
		_ = streamResponse.Body.Close()
		fatal(fmt.Sprintf("SSE response status=%d content_type=%q", streamResponse.StatusCode, streamResponse.Header.Get("Content-Type")))
	}
	defer streamResponse.Body.Close()

	events := make(chan receivedEvent, 16)
	readerErrors := make(chan error, 1)
	go readEvents(streamResponse.Body, events, readerErrors)
	if err := waitForSubscriber(client, base, 5*time.Second); err != nil {
		fatal("wait for SSE subscriber: " + err.Error())
	}

	all := *warmup + *samples
	accountBase := uint64(time.Now().UnixNano())
	latencies := make([]time.Duration, 0, *samples)
	errors := 0
	for i := 0; i < all; i++ {
		account := strconv.FormatUint(accountBase+uint64(i), 10)
		started := time.Now()
		if err := postCandidate(client, base, account); err != nil {
			errors++
			fmt.Fprintf(os.Stderr, "delivery %d POST failed: %v\n", i, err)
			continue
		}
		ctx, cancel := context.WithTimeout(context.Background(), *timeout)
		if err := waitForAccount(ctx, events, readerErrors, account); err != nil {
			cancel()
			errors++
			fmt.Fprintf(os.Stderr, "delivery %d SSE failed: %v\n", i, err)
			continue
		}
		cancel()
		latency := time.Since(started)
		if i >= *warmup {
			latencies = append(latencies, latency)
		}
	}

	sort.Slice(latencies, func(i, j int) bool { return latencies[i] < latencies[j] })
	fmt.Println("UPIShield candidate POST-to-SSE delivery latency")
	fmt.Printf("sample_count=%d successful=%d errors=%d warmup=%d\n", *samples, len(latencies), errors, *warmup)
	if len(latencies) > 0 {
		fmt.Printf("p50_ms=%.3f p95_ms=%.3f p99_ms=%.3f\n", percentile(latencies, .50), percentile(latencies, .95), percentile(latencies, .99))
	}
	fmt.Printf("store=%s machine=%s/%s cpus=%d\n", health.Store, runtime.GOOS, runtime.GOARCH, runtime.NumCPU())
	fmt.Println("scope=HTTP POST, API validation, candidate persistence, and delivery to one active SSE subscriber; excludes detector and browser rendering")
	if errors > 0 {
		os.Exit(1)
	}
}

type healthResponse struct {
	Status      string `json:"status"`
	Store       string `json:"store"`
	Subscribers int    `json:"subscribers"`
}

type receivedEvent struct {
	Type string `json:"type"`
	Flag struct {
		AccountID    string `json:"account_id"`
		Decision     string `json:"decision"`
		ReleaseState string `json:"release_status"`
	} `json:"flag"`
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

func waitForSubscriber(client *http.Client, base string, timeout time.Duration) error {
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		health := getHealth(client, base)
		if health.Subscribers > 0 {
			return nil
		}
		time.Sleep(20 * time.Millisecond)
	}
	return fmt.Errorf("no active SSE subscriber")
}

func readEvents(body io.Reader, events chan<- receivedEvent, failures chan<- error) {
	scanner := bufio.NewScanner(body)
	scanner.Buffer(make([]byte, 4096), 1<<20)
	var data strings.Builder
	for scanner.Scan() {
		line := scanner.Text()
		if strings.HasPrefix(line, "data: ") {
			data.WriteString(strings.TrimPrefix(line, "data: "))
			continue
		}
		if line != "" || data.Len() == 0 {
			continue
		}
		var event receivedEvent
		if err := json.Unmarshal([]byte(data.String()), &event); err != nil {
			select {
			case failures <- fmt.Errorf("decode SSE event: %w", err):
			default:
			}
			return
		}
		select {
		case events <- event:
		default:
			select {
			case failures <- fmt.Errorf("SSE event buffer is full"):
			default:
			}
			return
		}
		data.Reset()
	}
	if err := scanner.Err(); err != nil {
		select {
		case failures <- err:
		default:
		}
	}
}

func postCandidate(client *http.Client, base, account string) error {
	now := time.Now().Unix()
	body := fmt.Sprintf(`{"account_id":%q,"event_timestamp":%d,"detection_timestamp":%d,"amount":1,"reason_codes":["DELIVERY_BENCHMARK"]}`, account, now, now)
	request, err := http.NewRequest(http.MethodPost, base+"/api/flags", strings.NewReader(body))
	if err != nil {
		return err
	}
	request.Header.Set("Content-Type", "application/json")
	response, err := client.Do(request)
	if err != nil {
		return err
	}
	defer response.Body.Close()
	_, _ = io.Copy(io.Discard, response.Body)
	if response.StatusCode != http.StatusAccepted {
		return fmt.Errorf("POST status=%d", response.StatusCode)
	}
	return nil
}

func waitForAccount(ctx context.Context, events <-chan receivedEvent, failures <-chan error, account string) error {
	for {
		select {
		case event := <-events:
			if event.Type != "flag" || event.Flag.AccountID != account {
				continue
			}
			if event.Flag.Decision != "manual_review_candidate" || event.Flag.ReleaseState != "manual_review_only" {
				return fmt.Errorf("unsafe candidate decision/release status: %q/%q", event.Flag.Decision, event.Flag.ReleaseState)
			}
			return nil
		case err := <-failures:
			return err
		case <-ctx.Done():
			return fmt.Errorf("timed out waiting for account %s: %w", account, ctx.Err())
		}
	}
}

func percentile(sorted []time.Duration, quantile float64) float64 {
	index := int(float64(len(sorted)-1) * quantile)
	return float64(sorted[index]) / float64(time.Millisecond)
}

func fatal(message string) {
	fmt.Fprintln(os.Stderr, "deliverybench:", message)
	os.Exit(1)
}
