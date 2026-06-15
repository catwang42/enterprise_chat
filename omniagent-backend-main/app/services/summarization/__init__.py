"""
Summarization Service Package.

## Two entry points — chosen based on context:

**MANUAL trigger (API endpoint):**
    from app.services.summarization import ManualTriggerHandler

    result = await ManualTriggerHandler.summarize(
        session_id=session_id,
        user_id=user_id,
        model_id=model_id,
        checkpointer=checkpointer,
        config=config,
        current_messages=current_messages
    )

**AUTO trigger (streaming flow):**
    from app.services.summarization import AutoTriggerHandler

    triggered, messages, config = await AutoTriggerHandler.execute_for_streaming(
        state=state,
        current_messages=current_messages,
        load_success=load_success,
        checkpointer=checkpointer,
        config=config
    )

## Why two separate entry points?

ManualTriggerHandler:
- Receives a model_id override, resolves agent config from DB
- Returns SummarizationResult

AutoTriggerHandler:
- Receives an EventStreamState, adapts its agent_config format
- Mutates state.summarization_result for stream_manager to emit events
- Returns (triggered, messages, config) for the streaming pipeline

## Internal components (used by the above):
- service.py            — Core LLM orchestration
- executor.py           — Runs SummarizationService, tracks metrics
- threshold_checker.py  — Checks 85% context threshold
- config_resolver.py    — Loads agent config from database
- event_store.py        — Stores events to conversation_messages
- state_loader.py       — Loads checkpointer and messages
- types.py              — Shared dataclasses
"""

from app.services.summarization.auto_trigger import AutoTriggerHandler
from app.services.summarization.manual_trigger import ManualTriggerHandler
from app.services.summarization.service import SummarizationService, get_forked_thread_id
from app.services.summarization.types import SummarizationResult

__all__ = [
    "ManualTriggerHandler",
    "AutoTriggerHandler",
    "SummarizationResult",
    "SummarizationService",
    "get_forked_thread_id",
]
