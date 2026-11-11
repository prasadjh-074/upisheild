# External ML-agent assessment for UPIShield

## Selected agent

The strongest currently maintained, ML-engineering-focused open-source candidate found in the official sources is Microsoft's R&D-Agent. Its repository reports a 30.22% medal rate across MLE-Bench's full 75-competition benchmark for a setup using o3 for research and GPT-4.1 for development. This is benchmark evidence, not a guarantee of better AML results. It is not directly comparable to Google's MLE-STAR result on the smaller MLE-Bench-Lite subset.

R&D-Agent v1.0.0 source was fetched into the ignored local tooling folder:

- Local checkout: `.agents/rd-agent-upstream`
- Tag: `v1.0.0`
- Commit: `484776c211e4fbbeef03e0ec00d6bbee7362a4f4`
- Upstream: https://github.com/microsoft/RD-Agent
- License declared by upstream package metadata: MIT

This source is outside the tracked project files and has not been installed into the existing UPIShield virtual environment.

## Why it is not running here

The official R&D-Agent documentation says the application currently supports Linux and requires Docker for most scenarios. A run also needs a chat model that supports JSON mode and an embedding service. The current Mac environment has no Docker, Conda, or `uv`; the available Python is 3.14.3, while upstream reports Python 3.10/3.11 as well-tested. No supported model API credentials are configured in this environment.

Therefore, the source is fetched and inspected, but the agent itself has not run. Installing its dependencies into the UPIShield `venv` would not fix the Linux/Docker and model-provider requirements and could disturb the project environment.

Google's MLE-STAR was also reviewed. Google Research reports strong MLE-Bench-Lite results, but the corresponding agent sample was removed from the current `google/adk-samples` repository in the July 23, 2026 commit titled “remove deprecated agent samples.” It was not selected as the runnable dependency.

## UPIShield task brief for a compatible runtime

When a Linux/Docker runtime and model/embedding provider are available, run R&D-Agent only in a copied development workspace with these constraints:

1. Use only the existing event-time-v3 feature columns; do not add features in this task.
2. Use the chronological train interval for fitting and internal train-only temporal slices for model/configuration selection. The existing validation interval is previously examined and may be reported only as retrospective development evidence.
3. Do not load or tune on the previously examined test/confirmation labels. Do not claim independent confirmation.
4. Keep the source-order model, event-time-v1/v3 models, thresholds, alerts, review workbooks, release files, and M6 outputs unchanged.
5. Compare ranking quality at fixed review capacity and report AUPRC, precision, recall, confidence intervals, and case-size burden. Do not select a deployment threshold or enable automation.
6. Save every run in a new, non-overwriting experiment directory with source hashes, configuration, predictions, and metrics.

## Existing local baseline evidence

The project already compared LightGBM, Random Forest, and regularized Logistic Regression on the existing v3 features. The previous train-internal selection chose Random Forest with AUPRC 0.01694, but its retrospective validation AUPRC was 0.01700 versus 0.02228 for the saved v3 LightGBM baseline. Logistic Regression scored 0.00134 validation AUPRC. These results show that simply changing model families did not improve the existing evidence; the outstanding limitation is also the shortage of fresh independent labels.

Reference report: `event_time_v3/public_method_reproduction/comparison_full.json`.
