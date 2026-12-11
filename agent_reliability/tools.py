from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .validation import same_value, validate_expected


@dataclass
class ToolCall:
    """A normalized record of one tool invocation made by an agent."""
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    result: Any = None
    success: bool = True


@dataclass
class ToolTrace:
    """Execution trace returned by an instrumented agent."""
    output: Any
    calls: list[ToolCall] = field(default_factory=list)


class ToolRecorder:
    """Wrap tool functions and record every invocation."""

    def __init__(self, tools: dict[str, Callable[..., Any]]):
        self.tools = tools
        self.calls: list[ToolCall] = []

    def call(self, name: str, **arguments: Any) -> Any:
        if name not in self.tools:
            raise KeyError(f"unknown tool: {name}")
        call = ToolCall(name=name, arguments=arguments)
        try:
            call.result = self.tools[name](**arguments)
            return call.result
        except Exception:
            call.success = False
            raise
        finally:
            self.calls.append(call)


def evaluate_tool_calls(trace: ToolTrace, expected: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate expected tool names and argument values against an execution trace."""
    tool_assertions = {key: expected[key] for key in ("tool_calls", "tool_names", "tool_call_mode") if key in expected}
    if tool_assertions:
        try:
            validate_expected(tool_assertions)
        except ValueError as exc:
            return False, [f"evaluator error: {exc}"]
    failures: list[str] = []
    actual = trace.calls

    expected_tools = expected.get("tool_calls", [])
    if expected.get("tool_call_mode") == "exact":
        if len(actual) != len(expected_tools):
            failures.append(f"expected exactly {len(expected_tools)} tool calls, got {len(actual)}")
        for index, wanted in enumerate(expected_tools, start=1):
            if index > len(actual):
                failures.append(f"missing expected tool call #{index}: {wanted['name']!r}")
            else:
                failures.extend(_call_mismatches(actual[index - 1], wanted, index))
    else:
        next_index = 0
        for wanted in expected_tools:
            nearest = []
            for index in range(next_index, len(actual)):
                got = actual[index]
                if got.name != wanted["name"]:
                    continue
                mismatches = _call_mismatches(got, wanted, index + 1)
                if not mismatches:
                    next_index = index + 1
                    break
                if not nearest or len(mismatches) < len(nearest):
                    nearest = mismatches
            else:
                failures.extend(nearest or [f"missing expected tool call after position {next_index}: {wanted['name']!r}"])
                break

    expected_any = expected.get("tool_names", [])
    if expected_any:
        actual_names = [call.name for call in actual]
        for name in expected_any:
            if name not in actual_names:
                failures.append(f"expected tool was not called: {name!r}")

    failed_calls = [call.name for call in actual if not call.success]
    for name in failed_calls:
        failures.append(f"tool call failed: {name!r}")

    return not failures, failures


def _call_mismatches(got: ToolCall, wanted: dict[str, Any], index: int) -> list[str]:
    failures = []
    if got.name != wanted["name"]:
        failures.append(f"tool call #{index}: expected {wanted['name']!r}, got {got.name!r}")
    for key, value in wanted.get("arguments", {}).items():
        if key not in got.arguments:
            failures.append(f"tool call #{index} argument {key!r}: missing (expected {value!r})")
        elif not same_value(got.arguments[key], value):
            failures.append(f"tool call #{index} argument {key!r}: expected {value!r}, got {got.arguments[key]!r}")
    return failures
