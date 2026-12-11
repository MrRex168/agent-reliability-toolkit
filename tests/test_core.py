from agent_reliability.core import evaluate_cases
from agent_reliability.failures import FailureCategory, classify_failure
from agent_reliability.tools import ToolCall, ToolTrace


class StableAgent:
    def run(self, prompt: str) -> str:
        return "The answer is 42."


class FlakyAgent:
    def __init__(self):
        self.calls = 0

    def run(self, prompt: str) -> str:
        self.calls += 1
        return "The answer is 42." if self.calls % 2 else "I don't know."


class StructuredAgent:
    def run(self, prompt: str) -> dict:
        return {"answer": "42", "confidence": 0.95}


class ToolAgent:
    def run(self, prompt: str) -> ToolTrace:
        return ToolTrace(
            output="Order 1234 is shipped.",
            calls=[ToolCall(name="search_orders", arguments={"order_id": "1243"})],
        )


def test_stable_agent_is_reliable():
    report = evaluate_cases(StableAgent(), [{"id": "answer", "input": "What is the answer?", "expected": {"contains": ["42"]}}], runs_per_test=4)
    assert report.task_success == 100
    assert report.consistency == 100
    assert report.reliability_score == 100


def test_flaky_agent_exposes_inconsistency():
    report = evaluate_cases(FlakyAgent(), [{"id": "answer", "input": "What is the answer?", "expected": {"contains": ["42"]}}], runs_per_test=4)
    assert report.task_success == 50
    assert report.consistency == 0
    assert report.reliability_score == 50
    assert report.failed == 2
    assert report.runs[1].failure_categories[0].category == FailureCategory.OUTPUT_MISMATCH


def test_structured_output_required_keys():
    report = evaluate_cases(StructuredAgent(), [{"id": "structured", "input": "Return data", "expected": {"required_keys": ["answer", "confidence"]}}], runs_per_test=2)
    assert report.task_success == 100


def test_structured_output_exact_match():
    report = evaluate_cases(StructuredAgent(), [{"id": "structured", "input": "Return data", "expected": {"json_equals": {"answer": "42", "confidence": 0.95}}}], runs_per_test=2)
    assert report.task_success == 100


def test_tool_selection_and_argument_failures_are_classified():
    report = evaluate_cases(
        ToolAgent(),
        [{
            "id": "order-status",
            "input": "Where is order 1234?",
            "expected": {
                "tool_calls": [{"name": "get_order", "arguments": {"order_id": "1234"}}],
                "tool_call_mode": "exact",
            },
        }],
        runs_per_test=1,
    )
    categories = {failure.category for failure in report.runs[0].failure_categories}
    assert FailureCategory.TOOL_SELECTION_ERROR in categories
    assert FailureCategory.TOOL_ARGUMENT_ERROR in categories


def test_failure_classifier_handles_agent_errors():
    failure = classify_failure("agent error: TimeoutError: request timed out")
    assert failure.category == FailureCategory.AGENT_ERROR
    assert failure.severity == "HIGH"


def test_failure_classifier_handles_regex_mismatches():
    failure = classify_failure("regex did not match: 'order \\d+ is shipped'")
    assert failure.category == FailureCategory.OUTPUT_MISMATCH


def test_failure_classifier_handles_invalid_regex():
    failure = classify_failure("invalid regex '[': unterminated character set")
    assert failure.category == FailureCategory.OUTPUT_MISMATCH


def test_consistently_failing_agent_scores_zero():
    report = evaluate_cases(StableAgent(), [{"id": "wrong", "expected": {"equals": "wrong"}}], 3)
    assert (report.reliability_score, report.consistency, report.failed) == (0, 100, 3)


def test_missing_trace_and_judge_both_fail():
    expected = {"tool_names": ["lookup"], "judge": {"criteria": "correct answer"}}
    report = evaluate_cases(StableAgent(), [{"id": "missing", "expected": expected}], 1)
    assert not report.runs[0].success
    assert {f.category for f in report.runs[0].failure_categories} == {
        FailureCategory.MISSING_TOOL_TRACE, FailureCategory.EVALUATOR_ERROR,
    }


def test_evaluator_exception_keeps_the_output():
    class BrokenEvaluator:
        def evaluate(self, *args, **kwargs):
            raise RuntimeError("bad evaluator")

    report = evaluate_cases(StableAgent(), [{"id": "answer", "expected": {"contains": ["42"]}}],
                            1, evaluator=BrokenEvaluator())
    run = report.runs[0]
    assert run.output == "The answer is 42."
    assert run.failure_categories[0].category == FailureCategory.EVALUATOR_ERROR


def test_contains_matches_ordered_distinct_calls_and_requires_null_argument_presence():
    from agent_reliability import evaluate_tool_calls

    trace = ToolTrace(None, [
        ToolCall("unrelated"), ToolCall("lookup"), ToolCall("lookup", {"id": None}),
        ToolCall("respond"),
    ])
    lookup = {"name": "lookup", "arguments": {"id": None}}
    expected = {"tool_calls": [lookup, {"name": "respond"}]}
    assert evaluate_tool_calls(trace, expected) == (True, [])
    for assertion in ({"tool_calls": [lookup, lookup]},
                      {"tool_calls": [{"name": "respond"}, lookup]},
                      {**expected, "tool_call_mode": "exact"}):
        assert not evaluate_tool_calls(trace, assertion)[0]
    success, failures = evaluate_tool_calls(ToolTrace(None, [ToolCall("lookup")]), expected)
    assert not success
    assert classify_failure(failures[0]).category == FailureCategory.TOOL_ARGUMENT_ERROR


def test_failed_tool_is_reported_without_explicit_tool_assertion():
    class Agent:
        def run(self, prompt):
            return ToolTrace("ok", [ToolCall("lookup", success=False)])

    report = evaluate_cases(Agent(), [{"id": "lookup", "expected": {"equals": "ok"}}], 1)
    assert report.runs[0].failure_categories[0].category == FailureCategory.TOOL_EXECUTION_ERROR


def test_json_objects_and_tool_arguments_distinguish_booleans_from_numbers():
    class Agent:
        def run(self, prompt):
            return ToolTrace({"flags": [1]}, [ToolCall("lookup", {"flags": [1]})])

    expected = {
        "json_equals": {"flags": [True]},
        "tool_calls": [{"name": "lookup", "arguments": {"flags": [True]}}],
    }
    report = evaluate_cases(Agent(), [{"id": "flags", "expected": expected}], 1)
    assert {failure.category for failure in report.runs[0].failure_categories} == {
        FailureCategory.STRUCTURED_OUTPUT_ERROR, FailureCategory.TOOL_ARGUMENT_ERROR,
    }
