package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"strconv"
	"time"

	"upishield/internal/graph"
)

func main() {
	csvPath := "HI-Small_Clean.csv"
	if len(os.Args) > 1 {
		csvPath = os.Args[1]
	}

	file, err := os.Open(csvPath)
	if err != nil {
		fmt.Printf("Error: could not open %s: %v\n", csvPath, err)
		os.Exit(1)
	}
	defer file.Close()

	reader := csv.NewReader(bufio.NewReaderSize(file, 1024*1024))

	// Skip header
	if _, err := reader.Read(); err != nil {
		fmt.Printf("Error reading header: %v\n", err)
		os.Exit(1)
	}

	maxAccounts := 520000
	windowSecs := int64(86400) // 24 hours sliding window

	fmt.Println("==================================================")
	fmt.Printf("Initializing Sliding Graph (MaxAccounts: %d, Window: 24h)\n", maxAccounts)
	fmt.Printf("Streaming dataset: %s\n", csvPath)
	fmt.Println("==================================================")

	g := graph.NewSlidingGraph(maxAccounts, windowSecs)

	startTime := time.Now()
	lastReport := startTime
	count := 0

	for {
		record, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			continue
		}

		ts, _ := strconv.ParseInt(record[0], 10, 64)
		fromID, _ := strconv.ParseUint(record[1], 10, 32)
		toID, _ := strconv.ParseUint(record[2], 10, 32)
		amount, _ := strconv.ParseFloat(record[3], 64)

		g.Ingest(graph.CompactTx{
			Timestamp: ts,
			FromID:    uint32(fromID),
			ToID:      uint32(toID),
			Amount:    amount,
		})

		count++
		if count%1000000 == 0 {
			now := time.Now()
			batchDuration := now.Sub(lastReport)
			rate := float64(1000000) / batchDuration.Seconds()
			windowLen := g.ActiveTransactionCount()

			fmt.Printf("Ingested %d rows | Rate: %.0f tx/s | Window Active Txs: %d | Evicted: %d\n",
				count, rate, windowLen, g.TotalEvicted())
			lastReport = now
		}
	}

	totalDuration := time.Since(startTime)
	overallRate := float64(count) / totalDuration.Seconds()
	windowLen := g.ActiveTransactionCount()

	fmt.Println("==================================================")
	fmt.Println("INGESTION COMPLETE")
	fmt.Println("==================================================")
	fmt.Printf("Total Transactions Ingested : %d\n", count)
	fmt.Printf("Total Transactions Evicted  : %d\n", g.TotalEvicted())
	fmt.Printf("Active Txs in Final Window  : %d\n", windowLen)
	fmt.Printf("Total Time Elapsed          : %v\n", totalDuration)
	fmt.Printf("Overall Ingestion Rate      : %.0f tx/sec\n", overallRate)
	fmt.Println("==================================================")
}
