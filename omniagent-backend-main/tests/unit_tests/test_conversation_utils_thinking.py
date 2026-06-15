"""Tests that thinking blocks in conversation_utils are stored with message_type='thinking_block'."""

import pytest
from unittest.mock import MagicMock, call, patch


def _make_request(user_id="user1", agent_type=None):
    req = MagicMock()
    req.user_id = user_id
    req.agent_type = agent_type
    return req


_PATCH_ADD = "app.utils.conversation_utils.ConversationService.add_message"
_PATCH_REDACT = "app.utils.conversation_utils.should_redact_conversation_messages_for"
_PATCH_EXTRACT = "app.utils.conversation_utils.extract_text_for_storage"


class TestStoreConversationMessagesThinking:
    """store_conversation_messages stores thinking with message_type='thinking_block'."""

    @pytest.mark.asyncio
    async def test_thinking_content_stored_with_thinking_block_type(self):
        from app.utils.conversation_utils import store_conversation_messages

        request = _make_request()
        with patch(_PATCH_ADD, return_value=5) as mock_add, \
             patch(_PATCH_REDACT, return_value=False), \
             patch(_PATCH_EXTRACT, side_effect=lambda x: x):
            await store_conversation_messages(
                thread_id="sess-1",
                user_content="hello",
                user_message_timestamp=1000.0,
                request=request,
                tool_call_events=[],
                final_response="done",
                extracted_thinking_content="some reasoning",
            )

        thinking_calls = [
            c for c in mock_add.call_args_list
            if "[THINKING]" in c.kwargs.get("content", "")
        ]
        assert len(thinking_calls) == 1
        assert thinking_calls[0].kwargs["message_type"] == "thinking_block"

    @pytest.mark.asyncio
    async def test_no_thinking_content_no_thinking_block_call(self):
        from app.utils.conversation_utils import store_conversation_messages

        request = _make_request()
        with patch(_PATCH_ADD, return_value=5) as mock_add, \
             patch(_PATCH_REDACT, return_value=False), \
             patch(_PATCH_EXTRACT, side_effect=lambda x: x):
            await store_conversation_messages(
                thread_id="sess-1",
                user_content="hello",
                user_message_timestamp=1000.0,
                request=request,
                tool_call_events=[],
                final_response="done",
                extracted_thinking_content=None,
            )

        thinking_calls = [
            c for c in mock_add.call_args_list
            if "[THINKING]" in c.kwargs.get("content", "")
        ]
        assert len(thinking_calls) == 0


class TestStoreConversationMessagesMinimalThinking:
    """store_conversation_messages_minimal stores thinking with message_type='thinking_block'."""

    @pytest.mark.asyncio
    async def test_single_block_via_extracted_content(self):
        from app.utils.conversation_utils import store_conversation_messages_minimal

        request = _make_request()
        with patch(_PATCH_ADD, return_value=5) as mock_add, \
             patch(_PATCH_REDACT, return_value=False), \
             patch(_PATCH_EXTRACT, side_effect=lambda x: x):
            await store_conversation_messages_minimal(
                thread_id="sess-1",
                user_content="hello",
                user_message_timestamp=1000.0,
                request=request,
                tool_call_events=[],
                extracted_thinking_content="one block",
                thinking_blocks_already_stored=False,
            )

        thinking_calls = [
            c for c in mock_add.call_args_list
            if "[THINKING]" in c.kwargs.get("content", "")
        ]
        assert len(thinking_calls) == 1
        assert thinking_calls[0].kwargs["message_type"] == "thinking_block"

    @pytest.mark.asyncio
    async def test_multiple_blocks_via_extracted_blocks(self):
        from app.utils.conversation_utils import store_conversation_messages_minimal

        request = _make_request()
        with patch(_PATCH_ADD, return_value=5) as mock_add, \
             patch(_PATCH_REDACT, return_value=False), \
             patch(_PATCH_EXTRACT, side_effect=lambda x: x):
            await store_conversation_messages_minimal(
                thread_id="sess-1",
                user_content="hello",
                user_message_timestamp=1000.0,
                request=request,
                tool_call_events=[],
                extracted_thinking_blocks=["block one", "block two"],
                thinking_blocks_already_stored=False,
            )

        thinking_calls = [
            c for c in mock_add.call_args_list
            if "[THINKING]" in c.kwargs.get("content", "")
        ]
        assert len(thinking_calls) == 2
        for c in thinking_calls:
            assert c.kwargs["message_type"] == "thinking_block"

    @pytest.mark.asyncio
    async def test_skipped_when_already_stored(self):
        from app.utils.conversation_utils import store_conversation_messages_minimal

        request = _make_request()
        with patch(_PATCH_ADD, return_value=5) as mock_add, \
             patch(_PATCH_REDACT, return_value=False), \
             patch(_PATCH_EXTRACT, side_effect=lambda x: x):
            await store_conversation_messages_minimal(
                thread_id="sess-1",
                user_content="hello",
                user_message_timestamp=1000.0,
                request=request,
                tool_call_events=[],
                extracted_thinking_blocks=["block one"],
                thinking_blocks_already_stored=True,
            )

        thinking_calls = [
            c for c in mock_add.call_args_list
            if "[THINKING]" in c.kwargs.get("content", "")
        ]
        assert len(thinking_calls) == 0
