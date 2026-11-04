// Package flagreplay posts existing candidate CSV rows to the local review API.
package flagreplay

import (
	"context"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"upishield/internal/flags"
)

var Header = []string{"SourceRowPosition", "EventTimestamp", "DetectionTimestamp", "FlagAvailabilityTimestamp", "Account", "FromID", "ToID", "Amount", "ReasonCodes", "HistoricalLabel"}

type Config struct {
	InputPath  string
	APIBaseURL string
	Rate       float64
	Limit      int
	HTTPClient *http.Client
}

type Stats struct {
	Posted   int `json:"posted"`
	Accepted int `json:"accepted"`
	Rejected int `json:"rejected"`
	Failed   int `json:"failed"`
}

func Run(ctx context.Context, config Config) (Stats, error) {
	if config.InputPath == "" || config.APIBaseURL == "" {
		return Stats{}, fmt.Errorf("input and API base URL are required")
	}
	client := config.HTTPClient
	if client == nil {
		client = http.DefaultClient
	}
	return Replay(ctx, config.InputPath, config.Rate, config.Limit, func(ctx context.Context, input flags.IncomingFlag) error {
		return post(ctx, client, strings.TrimRight(config.APIBaseURL, "/")+"/api/flags", input)
	})
}

// Replay reads the existing candidate CSV and sends each validated row through
// the supplied publisher. It is used by both the HTTP replay command and the
// one-command dashboard demo.
func Replay(ctx context.Context, inputPath string, rate float64, limit int, publish func(context.Context, flags.IncomingFlag) error) (Stats, error) {
	var stats Stats
	if inputPath == "" || publish == nil {
		return stats, fmt.Errorf("input path and publisher are required")
	}
	if rate < 0 {
		return stats, fmt.Errorf("rate cannot be negative")
	}
	file, err := openInput(inputPath)
	if err != nil {
		return stats, err
	}
	defer file.Close()
	reader := csv.NewReader(file)
	header, err := reader.Read()
	if err != nil {
		return stats, err
	}
	if !same(header, Header) {
		return stats, fmt.Errorf("unexpected candidate header: %v", header)
	}
	var delay time.Duration
	if rate > 0 {
		delay = time.Duration(float64(time.Second) / rate)
	}
	rowNumber := 1
	for limit == 0 || stats.Posted < limit {
		if limit > 0 && stats.Posted >= limit {
			break
		}
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			return stats, err
		}
		input, err := rowToInput(row)
		if err != nil {
			stats.Rejected++
			return stats, fmt.Errorf("invalid candidate row %d: %w", rowNumber+1, err)
		}
		stats.Posted++
		if err := publish(ctx, input); err != nil {
			if ctx.Err() != nil {
				return stats, ctx.Err()
			}
			if strings.HasPrefix(err.Error(), "rejected:") {
				stats.Rejected++
			} else {
				stats.Failed++
			}
		} else {
			stats.Accepted++
		}
		if delay > 0 {
			timer := time.NewTimer(delay)
			select {
			case <-ctx.Done():
				timer.Stop()
				return stats, ctx.Err()
			case <-timer.C:
			}
		}
		rowNumber++
	}
	return stats, nil
}

func openInput(path string) (io.ReadCloser, error) { return os.Open(path) }

func rowToInput(row []string) (flags.IncomingFlag, error) {
	if len(row) != len(Header) {
		return flags.IncomingFlag{}, fmt.Errorf("candidate row has %d columns", len(row))
	}
	parseI := func(value string) (int64, error) { return strconv.ParseInt(value, 10, 64) }
	source, err := parseI(row[0])
	if err != nil || source < 0 {
		return flags.IncomingFlag{}, fmt.Errorf("invalid source row")
	}
	event, err := parseI(row[1])
	if err != nil || event <= 0 {
		return flags.IncomingFlag{}, fmt.Errorf("invalid event timestamp")
	}
	detection, err := parseI(row[2])
	if err != nil || detection <= 0 {
		return flags.IncomingFlag{}, fmt.Errorf("invalid detection timestamp")
	}
	availability, err := parseI(row[3])
	if err != nil || availability < detection {
		return flags.IncomingFlag{}, fmt.Errorf("invalid flag availability timestamp")
	}
	amount, err := strconv.ParseFloat(row[7], 64)
	if err != nil {
		return flags.IncomingFlag{}, fmt.Errorf("invalid amount")
	}
	reasons := make([]string, 0)
	for _, reason := range strings.Split(row[8], ",") {
		if strings.TrimSpace(reason) != "" {
			reasons = append(reasons, strings.TrimSpace(reason))
		}
	}
	return flags.IncomingFlag{SourceRowPosition: &source, EventTimestamp: event, DetectionTimestamp: detection, FlagAvailabilityTimestamp: &availability, AccountID: row[4], FromID: row[5], ToID: row[6], Amount: amount, ReasonCodes: reasons}, nil
}

func post(ctx context.Context, client *http.Client, url string, input flags.IncomingFlag) error {
	body, err := json.Marshal(input)
	if err != nil {
		return err
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, url, strings.NewReader(string(body)))
	if err != nil {
		return err
	}
	request.Header.Set("Content-Type", "application/json")
	response, err := client.Do(request)
	if err != nil {
		return err
	}
	defer response.Body.Close()
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		return fmt.Errorf("rejected: HTTP %s", response.Status)
	}
	return nil
}

func same(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}
