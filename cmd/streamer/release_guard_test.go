package main

import (
	"testing"
)

func TestCurrentModelReleaseIsManualReviewOnly(t *testing.T) {
	status, reason := resolveReleaseStatus("../../ml/release_status.json", "../../lgbm_model.txt", "../../lgbm_threshold.txt")
	if status != manualReviewOnly {
		t.Fatalf("current model release status=%q, want %q (%s)", status, manualReviewOnly, reason)
	}
	if reason == "" {
		t.Fatal("release guard should report why high-precision mode is unavailable")
	}
}
