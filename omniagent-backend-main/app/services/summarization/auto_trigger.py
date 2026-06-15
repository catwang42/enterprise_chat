"""
Auto-trigger handler for streaming flows.

Provides a clean, encapsulated interface for auto-triggered summarization
during streaming. Handles all the complexity internally.
"""

import logging
from types import SimpleNamespace
from typing import Any

from app.agents.config.permissions import should_redact_conversation_messages_for
from app.services.summarization.event_store import EventStore
from app.services.summarization.executor import Executor
from app.services.summarization.threshold_checker import ThresholdChecker

logger = logging.getLogger(__name__)


class AutoTriggerHandler:
    """
    Encapsulated handler for auto-triggered summarization in streaming flows.

    Provides a clean interface that hides all the complexity of:
    - Threshold checking
    - Config adaptation from EventStreamState
    - Execution orchestration
    - Result handling
    - Message retrieval
    """

    @staticmethod
    async def execute_for_streaming(
        state: Any,  # EventStreamState
        current_messages: list,
        load_success: bool,
        checkpointer: Any,
        config: dict
    ) -> tuple[bool, list, dict]:
        """
        Execute auto-summarization for streaming flows.

        This method encapsulates all the complexity of auto-triggered summarization:
        1. Checks if threshold is reached
        2. Adapts state.agent_config for executor
        3. Executes summarization
        4. Retrieves summarized messages
        5. Updates state with results

        Args:
            state: EventStreamState with agent_config, model_name, etc.
            current_messages: Messages from checkpoint/database
            load_success: Whether state was loaded successfully
            checkpointer: LangGraph checkpointer
            config: LangGraph config (will be updated if thread is forked)

        Returns:
            Tuple of (summarization_triggered, summarized_messages, updated_config)
            - summarization_triggered: Whether summarization occurred
            - summarized_messages: Messages after summarization (empty if not triggered)
            - updated_config: Config pointing to new thread (or original if not triggered)
        """
        # Don't attempt summarization if state didn't load or no messages exist
        if not load_success or len(current_messages) == 0:
            return False, [], config

        # Check if model_name is available (required for token counting)
        if not state.model_name:
            logger.warning(f"model_name is None for session {state.thread_id}, skipping summarization")
            return False, [], config

        try:
            # 1. Check if threshold is reached
            check = await ThresholdChecker.check_if_needed(
                thread_id=state.thread_id,
                model_name=state.model_name,
                system_prompt=state.system_prompt,
                tools=state.tools
            )

            if not check.should_trigger:
                return False, [], config

            # Log that summarization is starting
            logger.info(
                f"Triggering summarization for session {state.thread_id}: "
                f"{check.context_status.usage_percentage:.1f}% context usage "
                f"({check.tokens_before}/{check.context_status.context_limit} tokens)"
            )

            # 2. Adapt config from EventStreamState to executor format
            executor_config = AutoTriggerHandler._adapt_state_config_for_executor(
                state=state
            )

            # 3. Execute summarization
            result = await Executor.execute(
                session_id=state.thread_id,
                user_id=state.request.user_id,
                messages=current_messages,
                agent_config=executor_config,
                checkpointer=checkpointer,
                config=config
            )

            if not result.occurred:
                logger.warning(
                    f"Summarization execution failed for {state.thread_id}, "
                    f"continuing with original messages"
                )
                return False, [], config

            # 4. Store result in state for event emission in stream_manager
            state.summarization_result = result

            # 5. Store events to database
            encrypt_message = should_redact_conversation_messages_for(getattr(state.request, "agent_type", None))
            await EventStore.store(
                session_id=state.thread_id,
                user_id=state.request.user_id,
                result=result,
                user_message_timestamp=state.user_message_timestamp,
                overall_counter=state.overall_counter,
                encrypt_message=encrypt_message,
                model_id=getattr(state, "model_name", None),
            )

            # 6. Get updated config with new thread_id
            updated_config = result.new_config

            # 7. Use summarized messages carried in result (avoids broken checkpoint read-back)
            summarized_messages = result.summarized_messages or []

            logger.info(
                f"Summarization complete for session {state.thread_id}: "
                f"{result.messages_before} → {len(summarized_messages)} messages"
            )

            return True, summarized_messages, updated_config

        except Exception as e:
            logger.error(f"Auto-summarization flow failed: {e}", exc_info=True)
            # Clear result on failure and continue with original messages
            state.summarization_result = None
            return False, [], config

    @staticmethod
    def _adapt_state_config_for_executor(state: Any) -> SimpleNamespace:
        """
        Adapt EventStreamState.agent_config to format expected by Executor.

        Extracts the necessary fields from state and creates a clean config object.

        Args:
            state: EventStreamState with agent_config

        Returns:
            SimpleNamespace with fields expected by Executor
        """
        # Extract model parameters from state.agent_config
        llm_provider = getattr(state.agent_config, "llm_provider", None)
        openai_model = getattr(state.agent_config, "openai_model", None)
        anthropic_model = getattr(state.agent_config, "anthropic_model", None)
        google_model = getattr(state.agent_config, "google_model", None)
        azure_ai_model = getattr(state.agent_config, "azure_ai_model", None)

        # Extract agent_name
        agent_name = None
        if hasattr(state.agent_config, "agent_name"):
            agent_name = state.agent_config.agent_name
        elif hasattr(state.agent_config, "agent_type"):
            agent_type = state.agent_config.agent_type
            if hasattr(agent_type, "get_agent_name"):
                agent_name = agent_type.get_agent_name()
            elif isinstance(agent_type, str):
                agent_name = agent_type

        # Create clean config object
        return SimpleNamespace(
            model_name=state.model_name,
            system_prompt=state.system_prompt,
            agent_name=agent_name,
            llm_provider=llm_provider,
            openai_model=openai_model,
            anthropic_model=anthropic_model,
            google_model=google_model,
            azure_ai_model=azure_ai_model
        )
