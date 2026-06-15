from langchain import hub
from langchain_core.messages import (
    SystemMessage,
)
from langchain_core.runnables import RunnableLambda

from app.core.config import app_config, logger

BASE_PROMPT_COMMIT = "llm-scaffolding/adversarial-safe-base-prompt"


def get_safe_final_prompt(system_prompt: str) -> str:
    """This function fetches the base prompt from the LangChain Hub and appends the system prompt to it.
    Following links for the base prompt:
    Stg: https://langsmith.cauldron.example.net/hub/llm-scaffolding/adversarial-safe-base-prompt
    Prd: https://langsmith.stg.cauldron.example.net/hub/llm-scaffolding/adversarial-safe-base-prompt

    Args:
        system_prompt (str): System prompt to append to the base prompt

    Returns:
        str: Final prompt to be used for the agent
    """
    try:
        base_prompt = hub.pull(
            owner_repo_commit=BASE_PROMPT_COMMIT,
            api_url=app_config.langchain_endpoint,
        )
        return base_prompt.template + system_prompt
    except Exception as e:  # noqa: BLE001
        logger.error(
            "Failed to pull base prompt %s, err: %s", BASE_PROMPT_COMMIT, str(e)
        )

    return system_prompt


def get_messages_runnable(system_prompt: str) -> RunnableLambda:
    """Get a system message runnable with the final prompt."""
    system_message = SystemMessage(
        content=get_safe_final_prompt(system_prompt),
    )
    return RunnableLambda(
        lambda messages: [system_message, *messages],
        name="get_system_prompt",
    )
