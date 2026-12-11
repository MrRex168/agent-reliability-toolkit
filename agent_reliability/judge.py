from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .validation import validate_expected


class Judge(Protocol):
    """Provider-agnostic interface for semantic evaluation.

    A judge receives the agent output, the original input, and evaluation criteria,
    then returns a score from 0.0 to 1.0 plus a short explanation.
    """

    def judge(
        self, output: Any, input_text: str, criteria: list[str]
    ) -> tuple[float, str]: ...


@dataclass(frozen=True)
class JudgeResult:
    score: float
    explanation: str


class LLMJudgeEvaluator:
    """Semantic evaluator backed by a caller-supplied judge.

    The toolkit deliberately does not require an LLM provider. Pass any callable
    object implementing ``judge(output, input_text, criteria)``.
    """

    def __init__(self, judge: Judge):
        self.judge = judge

    def evaluate(
        self,
        output: Any,
        expected: dict[str, Any],
        *,
        input_text: str = "",
    ) -> tuple[bool, list[str]]:
        if "judge" not in expected:
            return True, []
        config = expected["judge"]
        validate_expected({"judge": config})
        criteria = config["criteria"]
        if isinstance(criteria, str):
            criteria = [criteria]
        threshold = config.get("threshold", 0.8)

        score, explanation = self.judge.judge(output, input_text, criteria)
        if type(score) not in (int, float) or not 0.0 <= score <= 1.0:
            raise ValueError("judge score must be between 0 and 1")

        if score < threshold:
            failures = [
                f"judge score {score:.2f} below threshold {threshold:.2f}: {explanation}"
            ]
            return False, failures
        return True, []
