from __future__ import annotations

import inspect
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from .failures import Failure, classify_failures
from .judge import LLMJudgeEvaluator
from .tools import ToolTrace, evaluate_tool_calls
from .validation import case_fingerprints, same_value, validate_expected

SCORING_VERSION = 2


class Agent(Protocol):
    """Minimal interface an agent adapter needs to implement."""
    def run(self, prompt: str) -> Any: ...


class Evaluator(Protocol):
    """Protocol for pluggable evaluators."""
    def evaluate(
        self, output: Any, expected: dict[str, Any], *, input_text: str = ""
    ) -> tuple[bool, list[str]]: ...


@dataclass
class RunResult:
    test_id: str
    run_number: int
    success: bool
    output: Any
    latency_seconds: float
    failures: list[str] = field(default_factory=list)
    failure_categories: list[Failure] = field(default_factory=list)


@dataclass
class EvaluationReport:
    tests: int
    runs_per_test: int
    total_runs: int
    successful: int
    failed: int
    task_success: float
    consistency: float
    average_latency_seconds: float
    reliability_score: float
    runs: list[RunResult]

    scoring_version: int = SCORING_VERSION
    case_fingerprints: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BasicEvaluator:
    """Deterministic evaluator for text and structured agent outputs."""

    def __init__(self, judge: LLMJudgeEvaluator | None = None):
        self.judge = judge

    def evaluate(
        self,
        output: Any,
        expected: dict[str, Any],
        *,
        input_text: str = "",
    ) -> tuple[bool, list[str]]:
        return self._evaluate(output, expected, input_text=input_text, tools_handled=False)

    def _evaluate(self, output, expected, *, input_text, tools_handled):
        try:
            validate_expected(expected)
        except ValueError as exc:
            return False, [f"evaluator error: {exc}"]
        failures: list[str] = []
        if not tools_handled and ("tool_calls" in expected or "tool_names" in expected):
            failures.append("missing tool trace: use evaluate_cases with a ToolTrace")
        for phrase in expected.get("contains", []):
            if str(phrase).lower() not in str(output).lower():
                failures.append(f"missing expected text: {phrase!r}")
        for pattern in expected.get("regex", []):
            if not re.search(pattern, str(output), re.IGNORECASE | re.MULTILINE):
                failures.append(f"regex did not match: {pattern!r}")
        if "equals" in expected and not same_value(output, expected["equals"]):
            failures.append(f"expected exact output {expected['equals']!r}, got {output!r}")
        if "json_equals" in expected:
            wanted = expected["json_equals"]
            if not isinstance(output, dict):
                failures.append("expected structured JSON output, got non-object output")
            elif not same_value(output, wanted):
                failures.append(f"expected JSON {wanted!r}, got {output!r}")
        required_keys = expected.get("required_keys", [])
        if required_keys:
            if not isinstance(output, dict):
                failures.append("required_keys can only be checked against a structured object")
            else:
                for key in required_keys:
                    if key not in output:
                        failures.append(f"missing required key: {key!r}")
        if "judge" in expected and self.judge is None:
            failures.append("evaluator error: judge assertion requires a configured judge")
        elif "judge" in expected:
            judge_success, judge_failures = self.judge.evaluate(
                output, expected, input_text=input_text
            )
            if not judge_success:
                failures.extend(judge_failures or ["judge assertion failed"])
        return not failures, failures


ContainsEvaluator = BasicEvaluator


def evaluate_cases(
    agent: Agent,
    cases: list[dict[str, Any]],
    runs_per_test: int = 10,
    evaluator: Evaluator | None = None,
) -> EvaluationReport:
    """Run each test repeatedly and calculate reliability with failure diagnostics."""
    if type(runs_per_test) is not int or runs_per_test < 1:
        raise ValueError("runs_per_test must be at least 1")
    fingerprints = case_fingerprints(cases)
    if not callable(getattr(agent, "run", None)):
        raise ValueError("agent must expose a callable run(prompt) method")
    if evaluator is None:
        evaluator = BasicEvaluator()
    results: list[RunResult] = []

    for case in cases:
        test_id = str(case["id"])
        prompt = str(case.get("input", ""))
        expected = case.get("expected", {})
        for run_number in range(1, runs_per_test + 1):
            started = time.perf_counter()
            try:
                raw_output = agent.run(prompt)
                if inspect.isawaitable(raw_output):
                    if inspect.iscoroutine(raw_output):
                        raw_output.close()
                    raise TypeError("run(prompt) must return synchronously")
            except Exception as exc:
                output, success = "", False
                failures = [f"agent error: {type(exc).__name__}: {exc}"]
            else:
                trace = raw_output if isinstance(raw_output, ToolTrace) else None
                output = trace.output if trace is not None else raw_output
                try:
                    if getattr(evaluator.evaluate, "__func__", None) is BasicEvaluator.evaluate:
                        success, failures = evaluator._evaluate(
                            output, expected, input_text=prompt, tools_handled=True
                        )
                    else:
                        success, failures = evaluator.evaluate(output, expected, input_text=prompt)
                    if type(success) is not bool or not isinstance(failures, list) or not all(
                        isinstance(message, str) for message in failures
                    ):
                        raise TypeError("evaluator must return a boolean and a list of diagnostic strings")
                    failures = list(failures)
                    if not success and not failures:
                        failures.append("evaluator error: assertion failed without a diagnostic")
                    if trace is not None:
                        _, tool_failures = evaluate_tool_calls(trace, expected)
                        failures.extend(tool_failures)
                    elif "tool_calls" in expected or "tool_names" in expected:
                        failures.append("missing tool trace: agent must return a ToolTrace")
                    success = success and not failures
                except Exception as exc:
                    success = False
                    failures = [f"evaluator error: {type(exc).__name__}: {exc}"]
            categories = classify_failures(failures)
            results.append(
                RunResult(
                    test_id,
                    run_number,
                    success,
                    output,
                    time.perf_counter() - started,
                    failures,
                    categories,
                )
            )

    total = len(results)
    successful = sum(r.success for r in results)
    task_success = successful / total * 100 if total else 0.0
    consistent_tests = 0
    for case in cases:
        outcomes = [r.success for r in results if r.test_id == str(case["id"])]
        if outcomes and len(set(outcomes)) == 1:
            consistent_tests += 1
    consistency = consistent_tests / len(cases) * 100 if cases else 0.0
    average_latency = sum(r.latency_seconds for r in results) / total if total else 0.0
    return EvaluationReport(
        len(cases),
        runs_per_test,
        total,
        successful,
        total - successful,
        task_success,
        consistency,
        average_latency,
        task_success,
        results,
        case_fingerprints=fingerprints,
    )
