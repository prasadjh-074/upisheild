# Verification record

- `go test ./...` passed after the sensitivity replay and analysis code were
  added.
- The focused Go tests passed for `internal/detectors` and the new
  `cmd/windowreplay` package. They cover default 24-hour compatibility,
  configurable 7-day detection, equal-timestamp isolation, and refusal to
  read a malformed confirmation row after validation-end-exclusive.
- Six focused Python tests passed. They cover transitive same-role case
  grouping, stable tie-breaking, the per-day case budget, label-free selection,
  pattern-label filtering, and average-precision tie handling.
- The two independent 24h/7d/30d signal replays had identical CSV SHA-256
  values and identical replay summaries. The two analysis runs had identical
  normalized JSON results, Markdown, budget CSV, and protected-artifact hashes.
  See `determinism_check.json`.
- The 35 protected artifact hashes matched the preceding project hash ledger
  before and after analysis. This includes source transactions, saved models
  and thresholds, model features, alert files, M6 files, review workbooks, and
  all release-status files.
- All four release files remain `manual_review_only` with automated actions
  disabled. No production threshold or artifact was changed.

The experiment is validation-only development analysis. It does not provide
independent confirmation or justify automated decisions.
