#!/usr/bin/env python3
"""Log an existing development-only model comparison to a local MLflow store.

This reads a completed JSON report; it does not retrain, tune, register, or
deploy a model and does not inspect test rows.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "event_time_v3" / "dev_model_comparison" / "development_comparison.json"
DEFAULT_TRACKING_DIR = ROOT / "outputs" / "mlflow"


def metric_values(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    comparison = report.get("validation_comparison", {})
    for key, value in comparison.items():
        if not isinstance(value, dict):
            continue
        row: dict[str, Any] = {
            "run_name": str(value.get("model", key)),
            "result_role": key,
            "validation_auprc": float(value["validation_auprc"]),
            "validation_positive_prevalence": float(value.get("validation_positive_prevalence", 0.0)),
        }
        budgets = value.get("validation_case_budgets", {}).get("budgets", {})
        for budget, metrics in budgets.items():
            prefix = f"cases_per_day_{budget}"
            for source_key, output_key in (
                ("transaction_precision", "precision"),
                ("transaction_recall", "recall"),
                ("selected_transactions", "transactions"),
                ("max_transactions_per_case", "max_case_transactions"),
            ):
                if source_key in metrics:
                    row[f"{prefix}_{output_key}"] = float(metrics[source_key])
        rows.append(row)

    for candidate in report.get("candidate_models", []):
        if not isinstance(candidate, dict):
            continue
        rows.append(
            {
                "run_name": f"internal_selection_{candidate.get('model', 'candidate')}",
                "result_role": "internal_chronological_selection",
                "internal_selection_auprc": float(candidate["internal_chronological_selection_auprc"]),
                "best_iteration": float(candidate.get("best_iteration", 0)),
                "parameters_json": json.dumps(candidate.get("parameters", {}), sort_keys=True),
            }
        )
    return rows


def log_report(report_path: Path, tracking_dir: Path, experiment_name: str) -> dict[str, Any]:
    try:
        import mlflow
    except ImportError as exc:
        raise RuntimeError("MLflow is not installed; use ml/requirements-experiment-tools.txt in the isolated tools environment") from exc

    report = json.loads(report_path.read_text(encoding="utf-8"))
    tracking_dir.mkdir(parents=True, exist_ok=True)
    tracking_dir = tracking_dir.resolve()
    database = tracking_dir / "mlflow.db"
    mlflow.set_tracking_uri(f"sqlite:///{database}")
    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        mlflow.create_experiment(
            experiment_name,
            artifact_location=(tracking_dir / "artifacts").as_uri(),
        )
    mlflow.set_experiment(experiment_name)

    logged = []
    for row in metric_values(report):
        run_name = row.pop("run_name")
        result_role = row.pop("result_role")
        params = {
            "study": str(report.get("study", "development_comparison")),
            "feature_schema": str(report.get("feature_schema", "unknown")),
            "selection_status": "retrospective_development_only",
            "test_rows_loaded": str(report.get("test_rows_loaded", "unknown")),
            "test_labels_used": str(report.get("test_labels_used", "unknown")),
            "release_artifacts_modified": str(report.get("release_artifacts_modified", "unknown")),
        }
        if "parameters_json" in row:
            params["model_parameters"] = row.pop("parameters_json")
        metrics = {key: float(value) for key, value in row.items()}
        with mlflow.start_run(run_name=run_name):
            mlflow.set_tags(
                {
                    "study_role": result_role,
                    "evidence_status": "previously_examined_development_data",
                    "release_status": "manual_review_only",
                    "automated_actions_allowed": "false",
                }
            )
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            mlflow.log_dict(report, "source_report.json")
            logged.append({"run_name": run_name, "role": result_role, "metrics": metrics})

    return {
        "tracking_dir": str(tracking_dir),
        "experiment_name": experiment_name,
        "run_count": len(logged),
        "runs": logged,
        "models_registered": False,
        "release_artifacts_modified": False,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--tracking-dir", type=Path, default=DEFAULT_TRACKING_DIR)
    parser.add_argument("--experiment", default="upishield-event-time-development")
    args = parser.parse_args()
    if not args.report.is_file():
        parser.error(f"comparison report not found: {args.report}")
    return args


def main() -> None:
    args = parse_args()
    print(json.dumps(log_report(args.report, args.tracking_dir, args.experiment), indent=2))


if __name__ == "__main__":
    main()
