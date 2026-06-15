"""ADK Agent wrapper for EvalsHub evaluation.

This module provides a simplified interface for running the analytics-portal
ADK agent in evaluation mode using EvalsHub.
"""

import logging
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.config import AgentType, EnterpriseGPTAnthropicModel, LLMProvider
from app.utils.constants import (
    DEFAULT_AZURE_AI_MODEL,
    DEFAULT_GOOGLE_MODEL,
    DEFAULT_OPENAI_MODEL,
)

logger = logging.getLogger(__name__)


class ADKEvaluationAgent:
    """ADK Agent wrapper for EvalsHub evaluation.

    Wraps the analytics-portal LangGraph ADK agent to provide a simplified
    interface for running evaluations without user session or auth context.
    """

    def __init__(
        self,
        agent_type: AgentType,
        llm_provider: LLMProvider = LLMProvider.ANTHROPIC,
        openai_model: str = DEFAULT_OPENAI_MODEL,
        anthropic_model: str | None = None,
        google_model: str = DEFAULT_GOOGLE_MODEL,
        azure_ai_model: str = DEFAULT_AZURE_AI_MODEL,
    ) -> None:
        """Initialize the ADKEvaluationAgent.

        Args:
            agent_type: The type of agent to use for evaluation.
            llm_provider: LLM provider to use.
            openai_model: OpenAI model name.
            anthropic_model: Anthropic model name.
            google_model: Google model name.
            azure_ai_model: Azure AI model name.
        """
        self.agent_type = agent_type
        self.llm_provider = llm_provider
        self.openai_model = openai_model
        self.anthropic_model = anthropic_model or EnterpriseGPTAnthropicModel.CLAUDE_35_SONNET.value
        self.google_model = google_model
        self.azure_ai_model = azure_ai_model
        self._agent_factory = None
        self._client_manager = None

    async def initialize(self) -> None:
        """Initialize the agent factory with no user session context."""
        if self._agent_factory is not None:
            logger.info("ADKEvaluationAgent already initialized")
            return

        logger.info("Initializing ADKEvaluationAgent for agent_type: %s", self.agent_type)

        from app.agents.adk_agent import create_agent_factory

        self._agent_factory, self._client_manager = await create_agent_factory(
            username=None,
            agent_type=self.agent_type,
            session_id=None,
        )

        logger.info("ADKEvaluationAgent initialized successfully")

    async def run_prediction(self, user_input: str) -> dict[str, Any]:
        """Run a single prediction for evaluation.

        Args:
            user_input: The user's input query from the evaluation case.

        Returns:
            Dictionary containing the agent's output.
        """
        if self._agent_factory is None:
            msg = "Agent not initialized. Call initialize() first."
            raise RuntimeError(msg)

        checkpointer = InMemorySaver()
        agent = self._agent_factory(
            checkpointer=checkpointer,
            llm_provider=self.llm_provider,
            openai_model=self.openai_model,
            anthropic_model=self.anthropic_model,
            google_model=self.google_model,
            azure_ai_model=self.azure_ai_model,
        )

        thread_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": thread_id}}

        logger.info("Running prediction for thread_id: %s", thread_id)

        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_input)]},
            config=config,
        )

        output = self._extract_output(result)

        logger.info("Prediction completed for thread_id: %s", thread_id)

        return {"output": output}

    @staticmethod
    def _extract_output(result: dict[str, Any]) -> str:
        """Extract the final AI response text from the agent result.

        Args:
            result: The raw LangGraph agent result.

        Returns:
            The final AI response as a string.
        """
        messages = result.get("messages", [])

        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                continue

            content = getattr(msg, "content", None)
            if content is None:
                continue

            if isinstance(content, list):
                text_parts = [
                    block.get("text", "") if isinstance(block, dict) else str(block)
                    for block in content
                ]
                return "".join(text_parts)

            return str(content)

        return ""

    async def cleanup(self) -> None:
        """Release MCP client resources."""
        if self._client_manager is not None:
            from app.agents.adk_agent import close_agent_resources

            await close_agent_resources(self._client_manager)
            self._client_manager = None
