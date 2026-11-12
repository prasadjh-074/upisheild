package batchsim

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"strings"
	"testing"
	"time"
	"upishield/internal/api"
	"upishield/internal/eventtime"
	"upishield/internal/flags"
	"upishield/internal/replayer"
)

// Engineering fixture only: no laundering precision/generalization claim.
func TestCurrencyAwareDetectorThroughRedisAPIAndSSE(t *testing.T) {
	addr := os.Getenv("UPISHIELD_REDIS_TEST_ADDR")
	if addr == "" {
		t.Skip("Redis endpoint not configured")
	}
	redisStore, err := flags.NewRedisStoreWithPrefix(context.Background(), addr, time.Second, 8, fmt.Sprintf("upishield:phase3:currency:%d", time.Now().UnixNano()))
	if err != nil {
		t.Fatal(err)
	}
	defer redisStore.Close()
	server := api.NewServer(flags.NewResilientStore(redisStore, flags.NewStore(8)), nil)
	httpServer := httptest.NewServer(server.Handler())
	defer httpServer.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	request, _ := http.NewRequestWithContext(ctx, "GET", httpServer.URL+"/events", nil)
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	book := newCurrencyBook()
	fixture := exampleRows()
	sources := 0
	// Same topology but USD inbound and INR outbound must not create a flag.
	mixed := exampleRows()
	for i := 0; i < 3; i++ {
		mixed[i].Payment = "USD"
		mixed[i].Receiving = "USD"
	}
	if got := detectLedger(mixed); len(got) != 0 {
		t.Fatal("currency contamination")
	}
	for i, row := range fixture {
		book.advance(row.Timestamp)
		tx := eventtime.Transaction{Timestamp: row.Timestamp, FromID: row.From, ToID: row.To, Amount: float64(row.Paid) / float64(moneyScale), SourceRowPosition: int64(i)}
		for _, f := range book.detect(tx, row) {
			source := f.SourceRowPosition
			input := flags.IncomingFlag{SourceRowPosition: &source, AccountID: strconv.FormatUint(uint64(f.Account), 10), EventTimestamp: f.EventTimestamp, DetectionTimestamp: f.DetectionTimestamp, Amount: f.Amount, ReasonCodes: f.ReasonCodes}
			if err := (replayer.HTTPSink{URL: httpServer.URL}).Send(ctx, input); err != nil {
				t.Fatal(err)
			}
			sources++
		}
		book.ingest(row)
	}
	if sources != 1 {
		t.Fatalf("candidates=%d", sources)
	}
	scanner := bufio.NewScanner(response.Body)
	wireID := ""
	found := false
	for scanner.Scan() {
		line := scanner.Text()
		if strings.HasPrefix(line, "id: ") {
			wireID = strings.TrimPrefix(line, "id: ")
		}
		if strings.HasPrefix(line, "data: ") {
			var e flags.Event
			if err := json.Unmarshal([]byte(strings.TrimPrefix(line, "data: ")), &e); err != nil {
				t.Fatal(err)
			}
			if e.Flag.AccountID != "10" || e.Flag.Amount != 19500 || e.Flag.ReleaseStatus != flags.ManualReviewOnly || e.Flag.SourceRowPosition == nil || *e.Flag.SourceRowPosition != 5 || !strings.Contains(strings.Join(e.Flag.ReasonCodes, ","), "FANIN_3_6H") {
				t.Fatalf("bad live event %+v", e)
			}
			found = true
			break
		}
	}
	if !found || wireID == "" {
		t.Fatal("missing live SSE candidate")
	}
	got, ok, err := redisStore.CandidateForAccount("10")
	if err != nil || !ok || got.Amount != 19500 {
		t.Fatal("Redis lookup mismatch")
	}
	t.Logf("6 INR transfers -> causal currency graph -> one 19500 INR candidate -> HTTP/Redis/lookup/SSE; mixed-currency negative has zero candidates; wire_id=%s", wireID)
}
