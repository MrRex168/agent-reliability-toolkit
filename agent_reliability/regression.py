from __future__ import annotations

from dataclasses import dataclass, asdict
from math import isclose
from typing import Any

from .core import SCORING_VERSION


@dataclass(frozen=True)
class RegressionChange:
    metric: str
    baseline: float
    current: float
    delta: float
    regressed: bool


@dataclass(frozen=True)
class RegressionReport:
    passed: bool
    threshold: float
    changes: list[RegressionChange]
    new_failures: int
    resolved_failures: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _report_outcomes(report):
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    if type(report.get("scoring_version")) is not int or report["scoring_version"] != SCORING_VERSION:
        raise ValueError("unsupported scoring version; regenerate the baseline with this release")
    count = report.get("runs_per_test")
    fingerprints = report.get("case_fingerprints")
    runs = report.get("runs")
    if type(count) is not int or count < 1:
        raise ValueError("invalid runs_per_test")
    if not isinstance(fingerprints, dict) or not fingerprints or any(
        not isinstance(key, str) or not key.strip() or not isinstance(value, str)
        or len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
        for key, value in fingerprints.items()
    ):
        raise ValueError("invalid case fingerprints")
    if not isinstance(runs, list) or len(runs) != count * len(fingerprints):
        raise ValueError("run count does not match the cases and runs_per_test")
    outcomes = {}
    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("each run must be an object")
        test_id, number, success = (run.get(key) for key in ("test_id", "run_number", "success"))
        if (not isinstance(test_id, str) or test_id not in fingerprints
                or type(number) is not int or not 1 <= number <= count or type(success) is not bool
                or (test_id, number) in outcomes):
            raise ValueError("invalid or duplicate run identity or success value")
        outcomes[test_id, number] = success
    successful = sum(outcomes.values())
    rates = {
        test_id: sum(outcomes[test_id, i] for i in range(1, count + 1)) / count * 100
        for test_id in fingerprints
    }
    consistent = sum(rate in (0, 100) for rate in rates.values()) / len(rates) * 100
    task_success = successful / len(runs) * 100
    for field, expected in {
        "tests": len(fingerprints), "total_runs": len(runs), "successful": successful,
        "failed": len(runs) - successful, "task_success": task_success,
        "consistency": consistent, "reliability_score": task_success,
    }.items():
        value = report.get(field)
        if type(value) not in (int, float) or value != expected:
            raise ValueError(f"report field {field!r} disagrees with run outcomes")
    return outcomes, rates


def validate_threshold(threshold: float) -> None:
    if type(threshold) not in (int, float) or not 0 <= threshold <= 100:
        raise ValueError("threshold must be a number from 0 to 100 percentage points")


def _exceeds_threshold(delta: float, threshold: float) -> bool:
    return delta < -threshold and not isclose(delta, -threshold, rel_tol=0, abs_tol=1e-12)


def compare_reports(
    baseline: dict[str, Any],
    current: dict[str, Any],
    threshold: float = 0.0,
) -> RegressionReport:
    """Compare compatible runs, gating on overall and per-case success."""
    validate_threshold(threshold)
    snapshots = []
    for name, report in (("baseline", baseline), ("current", current)):
        try:
            snapshots.append(_report_outcomes(report))
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
    (before, baseline_rates), (after, current_rates) = snapshots
    if baseline["runs_per_test"] != current["runs_per_test"]:
        raise ValueError("incompatible reports: different runs per test")
    old_cases, new_cases = baseline["case_fingerprints"], current["case_fingerprints"]
    removed = sorted(old_cases.keys() - new_cases.keys())
    added = sorted(new_cases.keys() - old_cases.keys())
    changed = sorted(key for key in old_cases.keys() & new_cases.keys() if old_cases[key] != new_cases[key])
    if removed or added or changed:
        raise ValueError(f"incompatible cases: removed={removed}, added={added}, changed={changed}")

    changes = []
    for metric in ("task_success", "consistency", "reliability_score"):
        start, end = baseline[metric], current[metric]
        delta = end - start
        changes.append(RegressionChange(metric, start, end, delta, metric != "consistency" and _exceeds_threshold(delta, threshold)))
    for test_id in sorted(baseline_rates):
        start, end = baseline_rates[test_id], current_rates[test_id]
        delta = end - start
        changes.append(RegressionChange(f"test:{test_id}", start, end, delta, _exceeds_threshold(delta, threshold)))

    # Stochastic run indices do not identify equivalent trials. Count net
    # increases and decreases within each case so opposing changes stay visible.
    failure_deltas = [
        sum(before[test_id, i] - after[test_id, i] for i in range(1, baseline["runs_per_test"] + 1))
        for test_id in baseline_rates
    ]
    return RegressionReport(
        not any(change.regressed for change in changes),
        threshold,
        changes,
        sum(max(0, delta) for delta in failure_deltas),
        sum(max(0, -delta) for delta in failure_deltas),
    )
