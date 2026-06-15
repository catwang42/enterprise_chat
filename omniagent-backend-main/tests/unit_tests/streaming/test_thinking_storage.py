"""Tests that thinking blocks are stored with message_type='thinking_block'."""

import pytest
from unittest.mock import MagicMock, patch

from app.streaming.storage import ConversationManager, StorageManager


class TestConversationManagerStoreMessage:
    def test_passes_message_type_to_service(self):
        with patch("app.streaming.storage.ConversationService.add_message", return_value=5) as mock_add, \
             patch("app.streaming.storage.should_redact_conversation_messages_for", return_value=False):
            ConversationManager.store_message(
                "sess-1", "assistant", "[THINKING] foo", 1000.0, "user1",
                message_type="thinking_block",
            )
            assert mock_add.call_args.kwargs["message_type"] == "thinking_block"

    def test_defaults_message_type_to_none(self):
        with patch("app.streaming.storage.ConversationService.add_message", return_value=5) as mock_add, \
             patch("app.streaming.storage.should_redact_conversation_messages_for", return_value=False):
            ConversationManager.store_message("sess-1", "assistant", "response", 1000.0, "user1")
            assert mock_add.call_args.kwargs["message_type"] is None


class TestStoreThinkingBlockImmediately:
    def _make_state(self):
        state = MagicMock()
        state.immediate_storage_enabled = True
        state.thread_id = "thread-1"
        state.user_message_timestamp = 1000.0
        state.request.user_id = "user1"
        state.request.agent_type = None
        state.overall_counter = 0
        state.stored_responses = []
        return state

    @pytest.mark.asyncio
    async def test_non_extended_passes_thinking_block_message_type(self):
        state = self._make_state()
        with patch("app.streaming.storage.ConversationManager.store_message") as mock_store:
            await StorageManager.store_thinking_block_immediately(
                state, "think hard", is_extended_thinking=False
            )
        mock_store.assert_called_once()
        assert mock_store.call_args.kwargs["message_type"] == "thinking_block"

    @pytest.mark.asyncio
    async def test_extended_passes_thinking_block_message_type(self):
        state = self._make_state()
        with patch("app.streaming.storage.ConversationManager.store_message") as mock_store:
            await StorageManager.store_thinking_block_immediately(
                state, "think deep", is_extended_thinking=True
            )
        mock_store.assert_called_once()
        assert mock_store.call_args.kwargs["message_type"] == "thinking_block"

    @pytest.mark.asyncio
    async def test_skipped_when_immediate_storage_disabled(self):
        state = self._make_state()
        state.immediate_storage_enabled = False
        with patch("app.streaming.storage.ConversationManager.store_message") as mock_store:
            await StorageManager.store_thinking_block_immediately(
                state, "think", is_extended_thinking=False
            )
        mock_store.assert_not_called()

    @pytest.mark.asyncio
    async def test_content_prefixed_with_thinking_tag(self):
        state = self._make_state()
        with patch("app.streaming.storage.ConversationManager.store_message") as mock_store:
            await StorageManager.store_thinking_block_immediately(
                state, "my thought", is_extended_thinking=False
            )
        stored_content = mock_store.call_args.args[2]
        assert stored_content == "[THINKING] my thought"
