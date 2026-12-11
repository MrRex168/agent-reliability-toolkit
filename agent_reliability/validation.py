"""Validation and stable identities for evaluation cases."""
import hashlib
import json
import re


def _nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def _string_list(value):
    return isinstance(value, list) and bool(value) and all(map(_nonempty_string, value))


def validate_expected(expected):
    if not isinstance(expected, dict) or not expected:
        raise ValueError("expected must be a nonempty assertion mapping")
    supported = {"contains", "regex", "equals", "json_equals", "required_keys",
                 "tool_calls", "tool_names", "tool_call_mode", "judge"}
    unknown = expected.keys() - supported
    if unknown:
        raise ValueError(f"unsupported assertion keys: {sorted(map(str, unknown))}")
    for key in ("contains", "regex", "required_keys", "tool_names"):
        if key in expected and not _string_list(expected[key]):
            raise ValueError(f"{key} must be a nonempty list of nonempty strings")
    for pattern in expected.get("regex", []):
        try:
            re.compile(pattern, re.IGNORECASE | re.MULTILINE)
        except re.error as exc:
            raise ValueError(f"invalid regex {pattern!r}: {exc}") from exc
    if "json_equals" in expected and not isinstance(expected["json_equals"], dict):
        raise ValueError("json_equals must be a mapping")
    if "tool_calls" in expected:
        calls = expected["tool_calls"]
        if not isinstance(calls, list) or not calls:
            raise ValueError("tool_calls must be a nonempty list")
        for call in calls:
            if (not isinstance(call, dict) or call.keys() - {"name", "arguments"}
                    or not _nonempty_string(call.get("name"))
                    or not isinstance(call.get("arguments", {}), dict)):
                raise ValueError("each tool call needs a name and optional arguments mapping")
    if "tool_call_mode" in expected and (
        "tool_calls" not in expected or expected["tool_call_mode"] not in ("contains", "exact")
    ):
        raise ValueError("tool_call_mode requires tool_calls and must be contains or exact")
    if "judge" in expected:
        judge = expected["judge"]
        if not isinstance(judge, dict) or judge.keys() - {"criteria", "threshold"}:
            raise ValueError("judge must be a mapping with criteria and optional threshold")
        criteria = judge.get("criteria")
        if not (_nonempty_string(criteria) or _string_list(criteria)):
            raise ValueError("judge.criteria must contain at least one nonempty criterion")
        threshold = judge.get("threshold", 0.8)
        if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
            raise ValueError("judge.threshold must be a number between 0 and 1")


def _validate_json(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("assertion object keys must be strings")
            _validate_json(item)
    elif isinstance(value, list):
        for item in value:
            _validate_json(item)
    elif value is not None and type(value) not in (str, bool, int, float):
        raise ValueError("assertion values must be JSON-compatible")


def same_value(actual, expected):
    """Use JSON value equality, where booleans and numbers are distinct."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(same_value(actual[key], value) for key, value in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(same_value(got, wanted) for got, wanted in zip(actual, expected)))
    if isinstance(actual, bool) != isinstance(expected, bool):
        return False
    return actual == expected


def case_fingerprints(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases must be a nonempty list")
    fingerprints = {}
    for case in cases:
        if not isinstance(case, dict) or not _nonempty_string(case.get("id")):
            raise ValueError("each case must have a nonempty string id")
        test_id = case["id"]
        if test_id in fingerprints:
            raise ValueError(f"duplicate case id: {test_id!r}")
        prompt = case.get("input", "")
        if not isinstance(prompt, str):
            raise ValueError(f"case {test_id!r}: input must be a string")
        expected = case.get("expected")
        try:
            validate_expected(expected)
            _validate_json(expected)
            canonical = json.dumps([prompt, expected], sort_keys=True, allow_nan=False)
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError(f"case {test_id!r}: {exc}") from exc
        fingerprints[test_id] = hashlib.sha256(canonical.encode()).hexdigest()
    return fingerprints
