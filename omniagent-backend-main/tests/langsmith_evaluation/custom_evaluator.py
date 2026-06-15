from langsmith.evaluation import EvaluationResult, run_evaluator
from langsmith.schemas import Example, Run


@run_evaluator
def must_mention_evaluator(run: Run, example: Example) -> EvaluationResult:
    output = run.outputs.get("output", "").lower()
    must_mention_phrase = (
        example.outputs.get(
            "eval_must_mention",
        )
        or []
    )
    score = all(phrase.lower() in output for phrase in must_mention_phrase)
    return EvaluationResult(key="Must Mention", score=score)
