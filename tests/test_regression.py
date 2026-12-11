from copy import deepcopy

import pytest

from agent_reliability import compare_reports, evaluate_cases


class Outcomes:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)

    def run(self, prompt):
        return next(self.outcomes)


def report(first=(True, True), second=(True, False)):
    cases = [{"id": name, "input": name, "expected": {"equals": True}} for name in ("a", "b")]
    return evaluate_cases(Outcomes(first + second), cases, len(first)).to_dict()


def test_per_case_drop_is_detected_when_aggregate_is_flat():
    result = compare_reports(report(), report((True, False), (True, True)))
    assert not result.passed
    assert {c.metric for c in result.changes if c.regressed} == {"test:a"}
    assert (result.new_failures, result.resolved_failures) == (1, 1)


def test_threshold_allows_drop_at_limit():
    assert compare_reports(report(), report((True, False)), threshold=50).passed


def test_consistency_is_informational():
    result = compare_reports(report(second=(False, False)), report())
    assert result.passed
    assert any(change.metric == "consistency" and change.delta < 0 for change in result.changes)


@pytest.mark.parametrize("threshold", [True, -1, 101, float("nan"), float("inf"), "1"])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError, match="threshold"):
        compare_reports(report(), report(), threshold=threshold)


@pytest.mark.parametrize("field,value,message", [
    ("scoring_version", 1, "regenerate"),
    ("case_fingerprints", {}, "fingerprints"),
    ("task_success", 0, "disagrees"),
    ("runs", [], "run count"),
])
def test_invalid_report(field, value, message):
    original = report()
    malformed = {**original, field: value}
    with pytest.raises(ValueError, match=message):
        compare_reports(original, malformed)


def test_duplicate_identity_and_nonboolean_result_are_rejected():
    original = report()
    for replacement in (original["runs"][0], {**original["runs"][1], "success": "false"}):
        malformed = deepcopy(original)
        malformed["runs"][1] = replacement
        with pytest.raises(ValueError, match="run identity or success"):
            compare_reports(original, malformed)


def test_different_run_counts_are_rejected():
    with pytest.raises(ValueError, match="runs per test"):
        compare_reports(report(), report((True,), (False,)))


@pytest.mark.parametrize("ids,match", [
    (("a",), r"removed=\['b'\]"),
    (("a", "b", "c"), r"added=\['c'\]"),
    (("a", "b"), r"changed=\['b'\]"),
])
def test_suite_changes_are_rejected(ids, match):
    cases = [
        {"id": name, "input": "changed" if name == "b" and len(ids) == 2 else name,
         "expected": {"equals": True}}
        for name in ids
    ]
    current = evaluate_cases(Outcomes((True,) * (2 * len(ids))), cases, 2).to_dict()
    with pytest.raises(ValueError, match=match):
        compare_reports(report(), current)
