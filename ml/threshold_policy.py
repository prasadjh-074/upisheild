"""Shared validation threshold policy for both UPIShield pipelines.

The policy deliberately consumes validation labels only. Test labels are not
accepted by the selector and therefore cannot influence the selected cutoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


DEFAULT_MIN_VALIDATION_CANDIDATES = 50
DEFAULT_MIN_WILSON_LOWER_BOUND = 0.90
DEFAULT_TARGET_PRECISION = 0.90
SAFE_FALLBACK_THRESHOLD = 1.0
WILSON_Z_95 = 1.959963984540054


@dataclass(frozen=True)
class ThresholdPolicySettings:
    target_precision: float = DEFAULT_TARGET_PRECISION
    minimum_validation_candidates: int = DEFAULT_MIN_VALIDATION_CANDIDATES
    minimum_wilson_lower_bound: float = DEFAULT_MIN_WILSON_LOWER_BOUND

    def __post_init__(self) -> None:
        if not 0.0 < self.target_precision <= 1.0:
            raise ValueError("target_precision must be in (0, 1]")
        if self.minimum_validation_candidates <= 0:
            raise ValueError("minimum_validation_candidates must be positive")
        if not 0.0 < self.minimum_wilson_lower_bound <= 1.0:
            raise ValueError("minimum_wilson_lower_bound must be in (0, 1]")


@dataclass(frozen=True)
class ThresholdSelection:
    selected_threshold: float
    selection_succeeded: bool
    candidates: list[dict[str, Any]]
    settings: ThresholdPolicySettings


def wilson_interval(successes: int, total: int) -> tuple[float, float]:
    """Return a two-sided 95% Wilson interval for a binomial proportion."""
    if total <= 0:
        return 0.0, 0.0
    proportion = successes / total
    z_squared = WILSON_Z_95 * WILSON_Z_95
    denominator = 1.0 + z_squared / total
    center = (proportion + z_squared / (2.0 * total)) / denominator
    half_width = WILSON_Z_95 * np.sqrt(
        proportion * (1.0 - proportion) / total + z_squared / (4.0 * total * total)
    ) / denominator
    return float(center - half_width), float(center + half_width)


def select_validation_threshold(
    labels: np.ndarray,
    scores: np.ndarray,
    settings: ThresholdPolicySettings | None = None,
) -> ThresholdSelection:
    """Evaluate all validation score cutoffs and select by recall only.

    Eligible candidates must meet minimum volume, point precision, and Wilson
    lower-bound requirements. Ties are deterministic: highest recall, then
    lower threshold, then higher candidate count, then lower false positives.
    The returned fallback threshold is 1.0 only when no candidate qualifies.
    """
    policy = settings or ThresholdPolicySettings()
    validation_labels = np.asarray(labels, dtype=np.int8)
    validation_scores = np.asarray(scores, dtype=np.float64)
    if validation_labels.ndim != 1 or validation_scores.ndim != 1:
        raise ValueError("labels and scores must be one-dimensional arrays")
    if validation_labels.size != validation_scores.size or validation_labels.size == 0:
        raise ValueError("labels and scores must have the same non-zero length")
    if not np.isin(validation_labels, [0, 1]).all():
        raise ValueError("labels must contain only 0 and 1")

    positive_total = int((validation_labels == 1).sum())

    # Sort once and use cumulative counts. This evaluates every unique score
    # cutoff in O(n log n + u), rather than rescanning n rows for every one of
    # the u unique scores.
    order = np.argsort(-validation_scores, kind="mergesort")
    sorted_scores = validation_scores[order]
    sorted_labels = validation_labels[order]
    group_starts = np.r_[0, np.flatnonzero(sorted_scores[1:] != sorted_scores[:-1]) + 1]
    group_ends = np.r_[group_starts[1:], sorted_scores.size]
    thresholds = sorted_scores[group_starts]
    cumulative_true_positives = np.cumsum(sorted_labels, dtype=np.int64)[group_ends - 1]
    candidates: list[dict[str, Any]] = []
    eligible_indices: list[int] = []
    for index, (threshold, true_positives_value, candidate_count_value) in enumerate(
        zip(thresholds, cumulative_true_positives, group_ends, strict=True)
    ):
        candidate_count = int(candidate_count_value)
        true_positives = int(true_positives_value)
        false_positives = candidate_count - true_positives
        false_negatives = positive_total - true_positives
        point_precision = true_positives / candidate_count if candidate_count else 0.0
        recall = true_positives / positive_total if positive_total else 0.0
        wilson_lower, wilson_upper = wilson_interval(true_positives, candidate_count)
        eligible = bool(
            candidate_count >= policy.minimum_validation_candidates
            and point_precision >= policy.target_precision
            and wilson_lower >= policy.minimum_wilson_lower_bound
        )
        candidate = {
            "threshold": float(threshold),
            "candidate_count": candidate_count,
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "point_precision": float(point_precision),
            "recall": float(recall),
            "wilson_95_lower": float(wilson_lower),
            "wilson_95_upper": float(wilson_upper),
            "eligible": eligible,
        }
        candidates.append(candidate)
        if eligible:
            eligible_indices.append(index)

    if not eligible_indices:
        return ThresholdSelection(
            selected_threshold=SAFE_FALLBACK_THRESHOLD,
            selection_succeeded=False,
            candidates=candidates,
            settings=policy,
        )

    selected_index = min(
        eligible_indices,
        key=lambda candidate_index: (
            -candidates[candidate_index]["recall"],
            candidates[candidate_index]["threshold"],
            -candidates[candidate_index]["candidate_count"],
            candidates[candidate_index]["false_positives"],
        ),
    )
    return ThresholdSelection(
        selected_threshold=float(candidates[selected_index]["threshold"]),
        selection_succeeded=True,
        candidates=candidates,
        settings=policy,
    )
