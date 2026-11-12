# Reproduction

Run from the repository root with the existing venv and Go toolchain. These commands create experimental outputs only; do not run init/worker on this completed locked result directory. Preserve frozen caches and original ground truth. Never replace the released model or threshold.

```bash
cd /Users/prasadhemadri99/Desktop/upisheild
GOCACHE=/tmp/upisheild-go-cache go test ./experimental/mlprecision ./experimental/phase3
PYTHONDONTWRITEBYTECODE=1 venv/bin/python -m unittest discover -s experimental/mlprecision -p 'test_*.py' -v
```

## Completed finite sequence

The actual sequence was: study.py init; two separate feature replays; worker A_corrected_context; worker B_behavior_only; worker C_motif_regularized; worker C_motif_weight3; evaluate.py lock; evaluate.py evaluate; analyze.py integrity/perturb/inference; standalone Go encoded inference; report.py. Stages and exits are captured in pipeline_stages.json. Selection was locked before current historical scores. All fits use the preserved plan and seed42.

```bash
go run ./experimental/mlprecision/cmd -h
venv/bin/python experimental/mlprecision/study.py --help
venv/bin/python experimental/mlprecision/evaluate.py --help
venv/bin/python experimental/mlprecision/analyze.py --help
go run ./experimental/mlprecision/predictcmd -h
venv/bin/python experimental/mlprecision/report.py
```

Full replay example (only use new output directories):

```bash
go run ./experimental/mlprecision/cmd -input HI-Small_Trans.csv -out-dir reports/final_completion/ml_precision_research/work/new_replay
```

The replay manifest records input SHA and complete schema. Prerequisite corrected cache reports/ml/phase4/work has original83raw/148encoded features and train-only preprocessing; no dataset weights or private f32 cache are committed. Exact arrays/schema/model hashes are in evidence and result manifests. Existing study guards refuse refitting after selection lock. To repeat all training, use a new experimental output root in a copied research script/branch, preserve plan and run order, and do not inspect historical outcomes before locking. This is development replication, never independent validation.

Regression used an isolated Redis on26399 and API28100, no persistence, owned process IDs recorded privately. Do not stop unrelated services or flush Redis. Run Redis tests only on an explicitly owned/test endpoint. Go/race/Python/client logs and live engineering fixture JSON are included as evidence; raw private transaction fixture and cache are excluded.
