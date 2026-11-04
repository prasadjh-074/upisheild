package main

import (
	"bufio"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"time"
)

func main() {
	inFile, err := os.Open("HI-Small_Trans.csv")
	if err != nil {
		panic(fmt.Sprintf("Error opening input file: %v", err))
	}
	defer inFile.Close()

	outFile, err := os.Create("HI-Small_Clean.csv")
	if err != nil {
		panic(fmt.Sprintf("Error creating output file: %v", err))
	}
	defer outFile.Close()

	reader := csv.NewReader(bufio.NewReader(inFile))
	writer := csv.NewWriter(bufio.NewWriter(outFile))
	defer writer.Flush()

	accountMap := make(map[string]uint32)
	var nextID uint32 = 0

	getOrAssign := func(bank, acct string) uint32 {
		key := bank + ":" + acct
		if id, exists := accountMap[key]; exists {
			return id
		}
		accountMap[key] = nextID
		nextID++
		return nextID - 1
	}

	// Read and discard the header
	if _, err := reader.Read(); err != nil {
		panic(err)
	}
	writer.Write([]string{"timestamp", "from_id", "to_id", "amount", "is_laundering"})

	count := 0
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			continue
		}

		// Columns mapping based on IBM dataset:
		// 0: Timestamp, 1: From Bank, 2: Account, 3: To Bank, 4: Account.1, 7: Amount Paid, 10: Is Laundering
		fromID := getOrAssign(row[1], row[2])
		toID := getOrAssign(row[3], row[4])

		// Parse timestamp to Unix epoch
		t, parseErr := time.Parse("2006/01/02 15:04", row[0])
		var unixTime int64
		if parseErr == nil {
			unixTime = t.Unix()
		}

		writer.Write([]string{
			fmt.Sprintf("%d", unixTime),
			fmt.Sprintf("%d", fromID),
			fmt.Sprintf("%d", toID),
			row[7],
			row[10],
		})

		count++
		if count%1000000 == 0 {
			fmt.Printf("Processed %d rows...\n", count)
		}
	}
	fmt.Printf("Done! Total Unique Accounts: %d, Total Transactions: %d\n", nextID, count)
}
