"""Unit tests for ADK agent route streaming toggle."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.server import app
from app.streaming import ConsolidatedStreamResponse, StreamEvent


class TestADKAgentStreamToggle:
    """Test suite for the stream parameter in chat_adk_agent endpoint."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def mock_user_info(self):
        """Mock user info dependency."""
        return ("test_user", ["test_group"])

    @pytest.fixture
    def mock_events(self):
        """Sample events that would be streamed."""
        return [
            {"type": "session_init", "session_id": "test-thread-123"},
            {"type": "tool_call", "content": {"parts": [{"function_call": {"name": "test_tool", "args": {}}}]}, "session_id": "test-thread-123"},
            {"type": "tool_response", "content": {"parts": [{"function_response": {"name": "test_tool", "response": {"result": "Tool result"}}}]}, "session_id": "test-thread-123"},
            {"type": "agent_response", "content": {"role": "assistant", "parts": [{"text": "Intermediate response"}]}, "session_id": "test-thread-123"},
            {"content": {"role": "assistant", "parts": [{"text": "Final answer"}]}, "session_id": "test-thread-123", "final": True},
        ]

    @pytest.fixture
    def mock_stream_events(self, mock_events):
        """Sample StreamEvent objects for non-streaming mode (with merged agent_response)."""
        return [
            StreamEvent(type="tool_call", content="test_tool: {}", raw_event=mock_events[1], timestamp=0),
            StreamEvent(type="tool_response", content="Tool result", raw_event=mock_events[2], timestamp=1),
            StreamEvent(type="agent_response", content="Intermediate response", raw_event=mock_events[3], timestamp=2),
        ]

    @pytest.fixture
    def base_request_payload(self):
        """Base request payload for tests."""
        return {
            "user_input": "Hello, test input",
            "session_id": "test-session",
            "user_id": "test_user",
            "title": "test_agent",
        }

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.create_event_stream")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_true_returns_streaming_response(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_create_event_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        mock_events,
        base_request_payload,
    ):
        """Test that stream=True (default) returns a StreamingResponse."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        async def mock_event_generator(*args, **kwargs):
            for event in mock_events:
                yield json.dumps(event) + "\n"

        mock_create_event_stream.return_value = mock_event_generator()

        # Make request with stream=True (default)
        payload = {**base_request_payload, "stream": True}
        response = client.post("/api/agent/adk/chat", json=payload)

        # Verify streaming response
        assert response.status_code == status.HTTP_200_OK
        assert response.headers.get("content-type") == "application/x-ndjson"

        # Verify events are streamed
        lines = [line for line in response.text.strip().split("\n") if line]
        assert len(lines) == len(mock_events)

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_returns_json_response(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        mock_events,
        mock_stream_events,
        base_request_payload,
    ):
        """Test that stream=False returns a JSONResponse with all events."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Mock the consolidated response with new structure
        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="Final answer",
            events=mock_stream_events,
            raw_events=mock_events,
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        # Verify JSON response
        assert response.status_code == status.HTTP_200_OK
        assert response.headers.get("content-type") == "application/json"

        # Verify response structure
        data = response.json()
        assert "message" in data
        assert "events" in data
        assert "session_id" in data
        assert "raw_events" in data

        # Verify final message is extracted
        assert data["message"] == "Final answer"
        assert data["session_id"] == "test-thread-123"

        # Verify events are in chronological order
        assert len(data["events"]) == 3  # tool_call, tool_response, agent_response
        assert data["events"][0]["type"] == "tool_call"
        assert data["events"][0]["timestamp"] == 0
        assert data["events"][1]["type"] == "tool_response"
        assert data["events"][1]["timestamp"] == 1
        assert data["events"][2]["type"] == "agent_response"
        assert data["events"][2]["timestamp"] == 2

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_includes_all_event_types(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        mock_events,
        mock_stream_events,
        base_request_payload,
    ):
        """Test that non-streaming mode includes tool calls, thinking blocks, and all intermediate events."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Mock the consolidated response
        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="Final answer",
            events=mock_stream_events,
            raw_events=mock_events,
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        data = response.json()
        event_types = [e.get("type") for e in data["events"]]

        # Verify different event types are preserved
        assert "tool_call" in event_types
        assert "tool_response" in event_types
        assert "agent_response" in event_types

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_handles_empty_final_response(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        base_request_payload,
    ):
        """Test that non-streaming mode handles case where final event has empty content."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Events with empty final content
        raw_events_with_empty_final = [
            {"type": "session_init", "session_id": "test-thread-123"},
            {"content": {"role": "assistant", "parts": []}, "session_id": "test-thread-123", "final": True},
        ]

        # Mock the consolidated response with empty final message
        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="",
            events=[],
            raw_events=raw_events_with_empty_final,
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        data = response.json()
        # Should handle empty parts gracefully
        assert data["message"] == ""

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_includes_thinking_blocks(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        base_request_payload,
    ):
        """Test that non-streaming mode includes thinking blocks when present."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Raw events with thinking block
        raw_events_with_thinking = [
            {"type": "session_init", "session_id": "test-thread-123"},
            {"type": "thinking_block", "content": {"role": "assistant", "parts": [{"text": "[THINKING_BLOCK]Let me think...[/THINKING_BLOCK]"}]}, "session_id": "test-thread-123"},
            {"type": "agent_response", "content": {"role": "assistant", "parts": [{"text": "Here is my response"}]}, "session_id": "test-thread-123"},
            {"content": {"role": "assistant", "parts": [{"text": "Final answer"}]}, "session_id": "test-thread-123", "final": True},
        ]

        # StreamEvent objects including thinking block
        stream_events_with_thinking = [
            StreamEvent(type="thinking_block", content="[THINKING_BLOCK]Let me think...[/THINKING_BLOCK]", raw_event=raw_events_with_thinking[1], timestamp=0),
            StreamEvent(type="agent_response", content="Here is my response", raw_event=raw_events_with_thinking[2], timestamp=1),
        ]

        # Mock the consolidated response with thinking blocks
        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="Final answer",
            events=stream_events_with_thinking,
            raw_events=raw_events_with_thinking,
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        data = response.json()

        # Verify thinking blocks are included in events
        thinking_events = [e for e in data["events"] if e["type"] == "thinking_block"]
        assert len(thinking_events) == 1
        assert "Let me think" in thinking_events[0]["content"]

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_events_in_chronological_order(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        base_request_payload,
    ):
        """Test that events are returned in chronological order based on timestamp."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Create events in specific order
        ordered_events = [
            StreamEvent(type="thinking_block", content="Thinking first...", raw_event={}, timestamp=0),
            StreamEvent(type="tool_call", content="search_data: {}", raw_event={}, timestamp=1),
            StreamEvent(type="tool_response", content="Data found", raw_event={}, timestamp=2),
            StreamEvent(type="agent_response", content="Based on the data...", raw_event={}, timestamp=3),
        ]

        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="Final answer",
            events=ordered_events,
            raw_events=[],
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        data = response.json()

        # Verify chronological order
        assert len(data["events"]) == 4
        assert data["events"][0]["type"] == "thinking_block"
        assert data["events"][0]["timestamp"] == 0
        assert data["events"][1]["type"] == "tool_call"
        assert data["events"][1]["timestamp"] == 1
        assert data["events"][2]["type"] == "tool_response"
        assert data["events"][2]["timestamp"] == 2
        assert data["events"][3]["type"] == "agent_response"
        assert data["events"][3]["timestamp"] == 3

    @patch("app.routes.adk_agent.get_current_user_info")
    @patch("app.routes.adk_agent.run_langgraph_agent")
    @patch("app.routes.adk_agent.StreamingManager.collect_stream_response")
    @patch("app.routes.adk_agent.initialize_conversation_session")
    @patch("app.routes.adk_agent.parse_user_input")
    @patch("app.routes.adk_agent.ToolsetManager.safe_close_toolset")
    def test_stream_false_merges_consecutive_agent_responses(
        self,
        mock_close_toolset,
        mock_parse_input,
        mock_init_session,
        mock_collect_stream,
        mock_run_agent,
        mock_get_user_info,
        client,
        mock_user_info,
        base_request_payload,
    ):
        """Test that consecutive agent_response events are merged into a single event."""
        # Setup mocks
        mock_get_user_info.return_value = mock_user_info
        mock_run_agent.return_value = (MagicMock(), MagicMock(), "test-thread-123")
        mock_parse_input.return_value = "parsed input"
        mock_init_session.return_value = None

        # Simulate what happens after consolidation:
        # Multiple consecutive agent_response chunks get merged into one
        # Example: "Hello", " world", "!" -> "Hello world!"
        merged_events = [
            StreamEvent(type="tool_call", content="search: {}", raw_event={}, timestamp=0),
            StreamEvent(type="tool_response", content="Results found", raw_event={}, timestamp=1),
            # This represents merged consecutive agent_responses
            StreamEvent(
                type="agent_response",
                content="Hello world! This is a complete merged response.",
                raw_event={"merged_events": [{}, {}, {}]},  # 3 chunks merged
                timestamp=2
            ),
        ]

        mock_collect_stream.return_value = ConsolidatedStreamResponse(
            session_id="test-thread-123",
            final_message="Hello world! This is a complete merged response.",
            events=merged_events,
            raw_events=[],
        )

        # Make request with stream=False
        payload = {**base_request_payload, "stream": False}
        response = client.post("/api/agent/adk/chat", json=payload)

        data = response.json()

        # Verify only 3 events (tool_call, tool_response, merged agent_response)
        assert len(data["events"]) == 3

        # Verify the agent_response is a single merged event
        agent_events = [e for e in data["events"] if e["type"] == "agent_response"]
        assert len(agent_events) == 1
        assert agent_events[0]["content"] == "Hello world! This is a complete merged response."


class TestPostWebTurnToSlack:
    """Tests for post_web_turn_to_slack (web → Slack mirror for Slack-originated sessions)."""

    @staticmethod
    def _session_local_factory(adk_row, msg_row):
        """First SessionLocal() → ADK query; second → latest assistant message query."""
        call_idx = [0]

        def _session_local():
            db = MagicMock()
            if call_idx[0] == 0:
                call_idx[0] += 1
                q = MagicMock()
                q.filter.return_value.first.return_value = adk_row
                db.query.return_value = q
            else:
                q = MagicMock()
                q.filter.return_value.order_by.return_value.first.return_value = msg_row
                db.query.return_value = q
            return db

        return _session_local

    @staticmethod
    def _omniagent_link_context_blocks(blocks):
        return [
            b
            for b in blocks
            if b.get("type") == "context"
            and any(
                el.get("type") == "mrkdwn" and "View on OmniAgent" in el.get("text", "")
                for el in b.get("elements", [])
            )
        ]

    @pytest.mark.asyncio
    async def test_no_mirror_for_non_slack_session(self):
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {"source": "web"}
        factory = self._session_local_factory(adk_row, None)
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        mock_instance.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_mirror_when_adk_session_missing(self):
        from app.routes.slack import post_web_turn_to_slack

        factory = self._session_local_factory(None, None)
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        mock_instance.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_mirror_when_no_assistant_message(self):
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        factory = self._session_local_factory(adk_row, None)
        mock_redis = AsyncMock()
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        mock_redis.set.assert_not_called()
        mock_instance.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_skips_when_mirror_dedup_key_exists(self):
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 42
        msg_row.content = "reply"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = None  # mirror SETNX not acquired
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="reply"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        mock_instance.chat_postMessage.assert_not_awaited()
        mirror_key = mock_redis.set.call_args.args[0]
        assert "web_mirrored" in mirror_key and "42" in mirror_key

    @pytest.mark.asyncio
    async def test_no_mirror_when_redis_dedup_unavailable(self):
        """Both SETNX attempts fail: log and return without posting to Slack."""
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 42
        msg_row.content = "reply"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.side_effect = Exception("down")
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="reply"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("app.routes.slack._reset_slack_redis_client"),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        assert mock_redis.set.await_count == 2
        mock_instance.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_web_turn_posts_mirror_with_link(self):
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 7
        msg_row.content = "Assistant says hi"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True  # mirror SETNX acquired
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="Assistant says hi"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("app.routes.slack.agent_service.get_display_name", return_value="Insights Lab"),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = "https://omniagent.example.com"
            await post_web_turn_to_slack("sess-xyz", "Question from web")

        mock_redis.set.assert_awaited_once()
        mock_instance.chat_postMessage.assert_awaited_once()
        kwargs = mock_instance.chat_postMessage.call_args.kwargs
        assert kwargs["channel"] == "C123"
        assert kwargs["thread_ts"] == "111.222"
        assert kwargs["metadata"]["event_type"] == "omniagent_web_mirror"
        blocks = kwargs.get("blocks") or []
        assert "Question from web" in str(blocks)
        link_ctx = self._omniagent_link_context_blocks(blocks)
        assert len(link_ctx) == 1
        text = link_ctx[0]["elements"][0]["text"]
        assert "https://omniagent.example.com/insights?load_session=sess-xyz" in text
        assert "View on OmniAgent - Insights Lab" in text
        assert blocks[-1]["type"] == "context"

    @pytest.mark.asyncio
    async def test_web_turn_json_question_shows_plain_text_in_blocks(self):
        """OmniAgent sends user_input as JSON; Slack mirror should show text data, not raw JSON."""
        import json

        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 7
        msg_row.content = "2"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance
        user_json = json.dumps([{"type": "text", "data": "what is 1+1"}])

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="2"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = ""
            await post_web_turn_to_slack("sess-xyz", user_json)

        blocks = mock_instance.chat_postMessage.call_args.kwargs.get("blocks") or []
        joined = str(blocks)
        assert "what is 1+1" in joined
        assert user_json not in joined

    @pytest.mark.asyncio
    async def test_web_turn_posts_multiple_messages_when_chunked(self):
        """Slack allows max 50 blocks; chunking produces follow-up thread posts without metadata."""
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 7
        msg_row.content = "long"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        def _split_batches(blocks):
            mid = max(1, len(blocks) // 2)
            return [blocks[:mid], blocks[mid:]]

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="part-a\n\npart-b"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("app.routes.slack.chunk_blocks_for_slack_messages", side_effect=_split_batches),
            patch("app.routes.slack.agent_service.get_display_name", return_value="Insights Lab"),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = "https://omniagent.example.com"
            await post_web_turn_to_slack("sess-xyz", "Q")

        assert mock_instance.chat_postMessage.await_count == 2
        first = mock_instance.chat_postMessage.await_args_list[0].kwargs
        second = mock_instance.chat_postMessage.await_args_list[1].kwargs
        assert first["metadata"]["event_type"] == "omniagent_web_mirror"
        assert "metadata" not in second
        combined = (str(first.get("blocks")) + str(second.get("blocks")))
        assert "View on OmniAgent - Insights Lab" in combined

    @pytest.mark.asyncio
    async def test_continuation_batch_failure_no_duplicate_post(self):
        """If a non-first batch fails, do not retry an identical chat_postMessage (no double post)."""
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 7
        msg_row.content = "long"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()

        async def _post(**_kwargs):
            _post.n += 1
            if _post.n == 2:
                raise RuntimeError("simulated Slack/client failure")
            return {}

        _post.n = 0
        mock_instance.chat_postMessage = AsyncMock(side_effect=_post)
        mock_ac.return_value = mock_instance

        def _split_batches(blocks):
            mid = max(1, len(blocks) // 2)
            return [blocks[:mid], blocks[mid:]]

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="part-a\n\npart-b"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("app.routes.slack.chunk_blocks_for_slack_messages", side_effect=_split_batches),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = ""
            await post_web_turn_to_slack("sess-xyz", "Q")

        assert _post.n == 2
        assert mock_instance.chat_postMessage.await_count == 2

    @pytest.mark.asyncio
    async def test_web_turn_posts_mirror_without_link_when_frontend_url_missing(self):
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {
            "source": "slack",
            "channel_id": "C123",
            "thread_ts": "111.222",
        }
        msg_row = MagicMock()
        msg_row.id = 8
        msg_row.content = "Second reply"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="Second reply"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = ""
            await post_web_turn_to_slack("sess-xyz", "Follow-up")

        mock_instance.chat_postMessage.assert_awaited_once()
        kwargs = mock_instance.chat_postMessage.call_args.kwargs
        blocks = kwargs.get("blocks") or []
        assert len(self._omniagent_link_context_blocks(blocks)) == 0

    @pytest.mark.asyncio
    async def test_web_turn_mirror_plan_block_has_details_when_tool_items_passed(self):
        """Non-empty tool_items → task_card in posted blocks contains 'details'."""
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {"source": "slack", "channel_id": "C123", "thread_ts": "111.222"}
        msg_row = MagicMock()
        msg_row.id = 9
        msg_row.content = "The answer is 42"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        tools = [{"name": "search", "args": {"q": "revenue"}, "result": "42"}]
        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="The answer is 42"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = ""
            await post_web_turn_to_slack("sess-xyz", "What is revenue?", tools)

        blocks = mock_instance.chat_postMessage.call_args.kwargs.get("blocks") or []
        task_cards = [b for b in blocks if b.get("type") == "task_card"]
        assert len(task_cards) == 1
        assert "details" in task_cards[0]

    @pytest.mark.asyncio
    async def test_web_turn_mirror_plan_block_no_details_when_no_tool_items(self):
        """Empty / omitted tool_items → task_card has no 'details' (bare Completed badge)."""
        from app.routes.slack import post_web_turn_to_slack

        adk_row = MagicMock()
        adk_row.metadata_json = {"source": "slack", "channel_id": "C123", "thread_ts": "111.222"}
        msg_row = MagicMock()
        msg_row.id = 10
        msg_row.content = "Simple answer"
        msg_row.user_id = "u1"
        factory = self._session_local_factory(adk_row, msg_row)
        mock_redis = AsyncMock()
        mock_redis.set.return_value = True
        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=factory),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("app.utils.conversation_utils.try_decrypt_content", return_value="Simple answer"),
            patch("app.routes.slack._get_slack_redis", return_value=mock_redis),
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            mock_cfg.frontend_url = ""
            await post_web_turn_to_slack("sess-xyz", "Simple question")  # no tool_items

        blocks = mock_instance.chat_postMessage.call_args.kwargs.get("blocks") or []
        task_cards = [b for b in blocks if b.get("type") == "task_card"]
        assert len(task_cards) == 1
        assert "details" not in task_cards[0]

    @pytest.mark.asyncio
    async def test_db_error_does_not_raise(self):
        from app.routes.slack import post_web_turn_to_slack

        mock_ac = MagicMock()
        mock_instance = MagicMock()
        mock_instance.chat_postMessage = AsyncMock()
        mock_ac.return_value = mock_instance

        with (
            patch("app.storage.connection.SessionLocal", side_effect=Exception("db down")),
            patch("app.routes.slack.app_config") as mock_cfg,
            patch("slack_sdk.web.async_client.AsyncWebClient", mock_ac),
        ):
            mock_cfg.slack_bot_token = "xoxb-test"
            await post_web_turn_to_slack("sess-xyz", "hello")

        mock_instance.chat_postMessage.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_background_task_wrapper_calls_slack_mirror(self):
        from app.routes.adk_agent import _post_web_turn_to_slack_task

        mock_mirror = AsyncMock()
        with patch("app.routes.slack.post_web_turn_to_slack", mock_mirror):
            await _post_web_turn_to_slack_task("sid-1", "hi")

        mock_mirror.assert_awaited_once_with("sid-1", "hi", [])

    @pytest.mark.asyncio
    async def test_background_task_wrapper_forwards_tool_items(self):
        from app.routes.adk_agent import _post_web_turn_to_slack_task

        tools = [{"name": "search", "args": {"q": "revenue"}, "result": "42"}]
        mock_mirror = AsyncMock()
        with patch("app.routes.slack.post_web_turn_to_slack", mock_mirror):
            await _post_web_turn_to_slack_task("sid-2", "hello", tools)

        mock_mirror.assert_awaited_once_with("sid-2", "hello", tools)

    # ------------------------------------------------------------------
    # _collect_tool_item_from_event
    # ------------------------------------------------------------------

    def test_collect_tool_item_from_event_appends_tool_call(self):
        import json
        from app.routes.adk_agent import _collect_tool_item_from_event

        line = json.dumps({
            "type": "tool_call",
            "content": {"parts": [{"function_call": {"name": "search", "args": {"q": "revenue"}}}]},
        })
        items: list = []
        _collect_tool_item_from_event(line, items)
        assert items == [{"name": "search", "args": {"q": "revenue"}, "result": None}]

    def test_collect_tool_item_from_event_attaches_result(self):
        import json
        from app.routes.adk_agent import _collect_tool_item_from_event

        call_line = json.dumps({
            "type": "tool_call",
            "content": {"parts": [{"function_call": {"name": "search", "args": {}}}]},
        })
        result_line = json.dumps({
            "type": "tool_response",
            "content": {"parts": [{"function_response": {"name": "search", "response": {"result": "42"}}}]},
        })
        items: list = []
        _collect_tool_item_from_event(call_line, items)
        _collect_tool_item_from_event(result_line, items)
        assert items == [{"name": "search", "args": {}, "result": "42"}]

    def test_collect_tool_item_from_event_multi_line(self):
        """Two JSON objects in one yield (tool_event + token_count) — only tool entry created."""
        import json
        from app.routes.adk_agent import _collect_tool_item_from_event

        tool_line = json.dumps({
            "type": "tool_call",
            "content": {"parts": [{"function_call": {"name": "fetch", "args": {}}}]},
        })
        token_line = json.dumps({"type": "token_count", "input_tokens": 10})
        combined = tool_line + "\n" + token_line
        items: list = []
        _collect_tool_item_from_event(combined, items)
        assert len(items) == 1
        assert items[0]["name"] == "fetch"

    def test_collect_tool_item_from_event_invalid_json(self):
        """Malformed line is silently skipped."""
        from app.routes.adk_agent import _collect_tool_item_from_event

        items: list = []
        _collect_tool_item_from_event("not json at all", items)
        assert items == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
