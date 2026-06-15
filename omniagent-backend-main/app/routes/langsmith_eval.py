from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage
from llm_evaluation.evaluators import (
    EXPECTED_OUTPUT_KEY,
    bleu_score_evaluator,
    llm_as_judge_evaluator,
    rouge_score_evaluator,
)
from llm_evaluation.test_cases_handler import EvaluateLLMAgent
from pydantic.main import BaseModel

from app.agents.simple_agent import SimpleAgent
from app.agents.simple_react_agent import (
    create_simple_react_agent,
)
from app.core.config import app_config, logger
from tests.langsmith_evaluation.custom_evaluator import (
    must_mention_evaluator,
)
from tests.langsmith_evaluation.simple_agent_test_cases import (
    simple_agent_test_case_datas,
)
from tests.langsmith_evaluation.simple_react_agent_test_cases import (
    simple_react_agent_test_case_datas,
)

langsmith_evaluation_router = APIRouter()


class AgentLangsmithEvalResponse(BaseModel):
    message: str
    test_run_name: str


@langsmith_evaluation_router.get(
    "/agent/simple-react/langsmith-eval",
    response_model=AgentLangsmithEvalResponse,
    summary="Langsmith Evaluation on Simple React Agent Response",
)
def run_langsmith_evaluation_simple_react_agent() -> dict[str, str]:
    """Performs Langsmith Evaluation on agent"""

    try:
        test_output = EvaluateLLMAgent(
            environment=app_config.environment,
            test_project_name="simple_react_agent_langsmith_test",
            test_project_description="Test cases for simple react agent",
            evaluators=[
                *rouge_score_evaluator(
                    path_to_agent_output="messages.-1.content",
                ),
                bleu_score_evaluator(
                    path_to_agent_output="messages.-1.content",
                ),
                llm_as_judge_evaluator(
                    path_to_agent_output="messages.-1.content",
                    api_key=app_config.enterprisegpt_api_key,
                    enterprisegpt_env=app_config.environment,
                ),
            ],
            test_case_output=lambda test_case_data: {
                EXPECTED_OUTPUT_KEY: getattr(test_case_data, "ExpectedOutput", ""),
            },
            agent=lambda inputs: create_simple_react_agent()
            .invoke(
                input={
                    "messages": inputs["chat_history"]
                    + [HumanMessage(content=inputs["input"])]
                }
            )
            .__dict__,
            test_case_datas=simple_react_agent_test_case_datas,
        ).evaluate()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except (
        Exception  # , because we want to log the unexpected exceptions
    ) as e:
        logger.error(f"Error occurred while running the test project: {e!s}")
        raise HTTPException(status_code=500, detail=str(e)) from e

    return {
        "message": "Test completed",
        "test_run_name": test_output.experiment_name,
    }


@langsmith_evaluation_router.get(
    "/agent/simple/langsmith-eval",
    response_model=AgentLangsmithEvalResponse,
    summary="Langsmith Evaluation on Agent Response",
)
def run_langsmith_evaluation() -> dict[str, str]:
    """Performs Langsmith Evaluation on agent"""
    try:
        test_output = EvaluateLLMAgent(
            environment=app_config.environment,
            test_project_name="simple_agent_langsmith_test",
            test_project_description="Test cases for simple agent",
            evaluators=[
                must_mention_evaluator,
                *rouge_score_evaluator(),
                bleu_score_evaluator(),
                llm_as_judge_evaluator(
                    api_key=app_config.enterprisegpt_api_key,
                    enterprisegpt_env=app_config.environment,
                ),
            ],
            test_case_output=lambda test_case_data: {
                EXPECTED_OUTPUT_KEY: getattr(test_case_data, "ExpectedOutput", ""),
                "eval_must_mention": getattr(test_case_data, "EvalMustMention", ""),
            },
            agent=SimpleAgent().invoke,
            test_case_datas=simple_agent_test_case_datas,
        ).evaluate()

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except (
        Exception  # , because we want to log the unexpected exceptions
    ) as e:
        logger.error(f"Error occurred while running the test project: {e!s}")
        raise HTTPException(status_code=500, detail=str(e)) from e

    return {
        "message": "Test completed",
        "test_run_name": test_output.experiment_name,
    }
