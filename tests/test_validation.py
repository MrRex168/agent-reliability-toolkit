import pytest

from agent_reliability import evaluate_cases
from agent_reliability.cli import _load_cases


class NoExecution:
    def run(self, prompt):
        pytest.fail("invalid configuration reached the agent")


@pytest.mark.parametrize("expected", [
    {}, None, [], {"contians": ["x"]}, {"contains": "x"}, {"contains": [" "]},
    {"regex": ["["]}, {"required_keys": []}, {"json_equals": []},
    {"tool_calls": []}, {"tool_calls": [{"arguments": {}}]},
    {"tool_calls": [{"name": "lookup", "arguments": []}]},
    {"tool_call_mode": "exact"}, {"tool_names": []}, {"equals": {1: "ambiguous key"}},
    {"judge": {}}, {"judge": {"criteria": "quality", "threshold": float("nan")}},
])
def test_malformed_assertions_fail_before_running(expected):
    with pytest.raises(ValueError, match="case 'a'"):
        evaluate_cases(NoExecution(), [{"id": "a", "expected": expected}])


def test_duplicate_ids_are_rejected_before_any_execution():
    case = {"id": "duplicate", "expected": {"equals": True}}
    with pytest.raises(ValueError, match="duplicate case id"):
        evaluate_cases(NoExecution(), [case, case])


@pytest.mark.parametrize("cases,runs", [
    ([], 1), ({}, 1), ([{"id": 4}], 1), ([{"id": ""}], 1),
    ([{"id": "a", "input": 4, "expected": {"equals": 4}}], 1),
    ([{"id": "a", "expected": {"equals": 4}}], True),
    ([{"id": "a", "expected": {"equals": 4}}], 0),
])
def test_invalid_configuration(cases, runs):
    with pytest.raises(ValueError):
        evaluate_cases(NoExecution(), cases, runs)


def test_duplicate_yaml_keys_cannot_override_assertions(tmp_path):
    path = tmp_path / "cases.yaml"
    path.write_text(
        "agent: dummy:agent\ncases:\n  - id: test\n    expected:\n"
        "      equals: correct\n      equals: incorrect\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate YAML key"):
        _load_cases(path)
