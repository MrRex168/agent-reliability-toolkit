from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FailureCategory(str, Enum):
    AGENT_ERROR = "AGENT_ERROR"
    EVALUATOR_ERROR = "EVALUATOR_ERROR"
    MISSING_TOOL_TRACE = "MISSING_TOOL_TRACE"
    JUDGE_MISMATCH = "JUDGE_MISMATCH"
    OUTPUT_MISMATCH = "OUTPUT_MISMATCH"
    STRUCTURED_OUTPUT_ERROR = "STRUCTURED_OUTPUT_ERROR"
    TOOL_SELECTION_ERROR = "TOOL_SELECTION_ERROR"
    TOOL_ARGUMENT_ERROR = "TOOL_ARGUMENT_ERROR"
    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Failure:
    category: FailureCategory
    message: str
    severity: str = "MEDIUM"


def classify_failure(message: str) -> Failure:
    """Classify a deterministic evaluator failure into a useful diagnostic category."""
    text = message.lower()
    if text.startswith("agent error:"):
        return Failure(FailureCategory.AGENT_ERROR, message, "HIGH")
    if text.startswith("evaluator error:"):
        return Failure(FailureCategory.EVALUATOR_ERROR, message, "HIGH")
    if text.startswith("missing tool trace:"):
        return Failure(FailureCategory.MISSING_TOOL_TRACE, message, "HIGH")
    if text.startswith("judge score"):
        return Failure(FailureCategory.JUDGE_MISMATCH, message)
    if text.startswith("tool call failed:"):
        return Failure(FailureCategory.TOOL_EXECUTION_ERROR, message, "HIGH")

    # Argument mismatches are checked before selection because a wrong tool call
    # can also carry incorrect arguments; both diagnostics should be preserved.
    if text.startswith("tool call #") and " argument " in text.split(":", 1)[0]:
        return Failure(FailureCategory.TOOL_ARGUMENT_ERROR, message, "HIGH")

    # Tool-selection failures include a wrong tool name at a specific call index
    # as well as missing/unexpected tool-call counts or names.
    if (
        (text.startswith("expected exactly") and "tool call" in text)
        or text.startswith(("expected tool", "missing expected tool call"))
        or (text.startswith("tool call #") and "expected " in text and ", got " in text)
    ):
        return Failure(FailureCategory.TOOL_SELECTION_ERROR, message, "HIGH")

    if text.startswith(("expected structured json", "required_keys", "missing required key", "expected json")):
        return Failure(FailureCategory.STRUCTURED_OUTPUT_ERROR, message, "HIGH")
    if text.startswith(("missing expected text", "expected exact output",
                        "regex did not match", "invalid regex")):
        return Failure(FailureCategory.OUTPUT_MISMATCH, message, "MEDIUM")
    return Failure(FailureCategory.UNKNOWN, message, "MEDIUM")


def classify_failures(messages: list[str]) -> list[Failure]:
    return [classify_failure(message) for message in messages]
