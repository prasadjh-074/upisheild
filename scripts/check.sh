#!/usr/bin/env bash
# Run the repository regression test groups.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

case "${1:-all}" in
  go)
    go test -count=1 ./...
    go vet ./...
    ;;
  race)
    go test -race -count=1 ./internal/flags ./internal/api ./internal/replayer ./internal/batchsim ./cmd/api
    ;;
  python)
    export PYTHONDONTWRITEBYTECODE=1
    export PYTHONPATH="ml${PYTHONPATH:+:$PYTHONPATH}"
    python_bin="${UPISHIELD_PYTHON:-python3}"
    "$python_bin" -m unittest \
      ml.test_threshold_policy \
      ml.test_evaluate_locked_threshold \
      ml.test_event_time_v2 \
      ml.test_feedback_workflow \
      ml.test_analyze_event_time_failure \
      ml.test_train_event_time_lgbm \
      ml.test_pattern_recall
    "$python_bin" -m unittest discover -s scripts -p 'test_ml_reproduction.py'
    for suite in experimental/independent_validation experimental/samldtransfer \
      reports/ml/approach_comparison_20261212 reports/ml/stress_feature_confirmation_20261212; do
      "$python_bin" -m unittest discover -s "$suite" -p 'test_*.py'
    done
    card_suite=reports/ml/card_false_alert_study_20261212
    if [[ -f "$card_suite/test_study.py" ]]; then
      "$python_bin" -m unittest discover -s "$card_suite" -p 'test_study.py'
    fi
    ;;
  dashboard)
    npm run check
    npm test
    ;;
  all)
    bash scripts/check.sh go
    bash scripts/check.sh python
    bash scripts/check.sh dashboard
    ;;
  *)
    echo "Usage: bash scripts/check.sh [all|go|race|python|dashboard]" >&2
    exit 2
    ;;
esac
