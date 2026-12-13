package main

import (
	"flag"
	"fmt"
	"os"
	"time"

	features "upishield/experimental/samldtransfer"
)

func run() error {
	var input features.InputConfig
	flag.StringVar(&input.Dataset, "dataset", "", "ibm-hi-small or saml-d-v2")
	flag.StringVar(&input.Path, "input", "", "original IBM CSV or verified SAML-D ZIP")
	flag.StringVar(&input.CSVHash, "csv-sha256", "", "expected source CSV SHA-256")
	flag.StringVar(&input.ArchiveHash, "archive-sha256", "", "expected SAML-D ZIP SHA-256")
	flag.IntVar(&input.ExpectedRows, "rows", 0, "expected number of input rows")
	out := flag.String("out-dir", "", "new destination directory in private local storage")
	flag.Parse()
	if *out == "" || input.Path == "" || input.ExpectedRows <= 0 {
		return fmt.Errorf("input, expected row count and new output directory are required")
	}
	if _, err := os.Lstat(*out); !os.IsNotExist(err) {
		return fmt.Errorf("output path already exists or cannot be checked: %s", *out)
	}
	start := time.Now()
	loaded, err := features.Load(input)
	if err != nil {
		return err
	}
	fmt.Printf("Verified %s source: %d rows, %d accounts, %d adjacent timestamp inversions\n", input.Dataset, len(loaded.Events), loaded.Stats.Accounts, loaded.Stats.SourceTimeInversions)
	manifest, err := features.WriteBundle(loaded, *out)
	if err != nil {
		return err
	}
	fmt.Printf("Wrote %d rows and %d features in %s through %d timestamp groups\n", manifest.Replay.Rows, manifest.Shape[1], time.Since(start).Round(time.Millisecond), manifest.Replay.Groups)
	return nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
