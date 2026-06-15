from enum import Enum


class EvalThresholds:
    """Evaluation thresholds for CI/CD pass/fail determination."""

    METRIC_SCORE = 0.5
    PASS_RATE = 0.5
    MAX_CASES = 100
    SAMPLE_RATE = 1.0


class Evaluators(str, Enum):
    """
    Evaluator slugs
    """

    OVERALL = "overall"

    @classmethod
    def all(cls) -> list[str]:
        """Get all evaluator slugs."""
        return [e.value for e in cls]
