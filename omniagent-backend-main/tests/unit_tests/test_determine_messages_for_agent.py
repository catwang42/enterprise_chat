"""Tests for determine_messages_for_agent in state_management module."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.streaming.state_management import determine_messages_for_agent


class TestDetermineMessagesForAgent:
    """Tests for determine_messages_for_agent message routing logic."""

    def test_new_session_no_duplicate_user_message(self):
        """New session: recovered user message should not be duplicated (ADW-10928)."""
        user_message = HumanMessage(content="hi")
        current_messages = [HumanMessage(content="hi")]

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=False,
            summarized_messages=[],
            recovered_from_db=True,
            messages_were_cleaned=False,
            current_messages=current_messages,
        )

        assert len(result) == 1
        assert result[0].content == "hi"

    def test_resumed_session_appends_new_user_message(self):
        """Resumed session: new user message should be appended to recovered history."""
        user_message = HumanMessage(content="what's up")
        current_messages = [
            HumanMessage(content="hi"),
            AIMessage(content="hello"),
        ]

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=False,
            summarized_messages=[],
            recovered_from_db=True,
            messages_were_cleaned=False,
            current_messages=current_messages,
        )

        assert len(result) == 3
        assert result[-1].content == "what's up"

    def test_normal_flow_returns_only_user_message(self):
        """Normal flow with checkpoint: only user message is passed (agent loads history)."""
        user_message = HumanMessage(content="hello")

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=False,
            summarized_messages=[],
            recovered_from_db=False,
            messages_were_cleaned=False,
            current_messages=[HumanMessage(content="old"), AIMessage(content="reply")],
        )

        assert len(result) == 1
        assert result[0].content == "hello"

    def test_post_summarization_returns_summary_plus_user_message(self):
        """Post-summarization: summary messages + user message."""
        user_message = HumanMessage(content="continue")
        summarized = [AIMessage(content="Summary of prior conversation")]

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=True,
            summarized_messages=summarized,
            recovered_from_db=False,
            messages_were_cleaned=False,
            current_messages=[],
        )

        assert len(result) == 2
        assert result[0].content == "Summary of prior conversation"
        assert result[1].content == "continue"

    def test_cleaned_messages_returns_cleaned_plus_user_message(self):
        """Post-cleanup: cleaned messages + user message."""
        user_message = HumanMessage(content="retry")
        cleaned = [HumanMessage(content="old"), AIMessage(content="response")]

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=False,
            summarized_messages=[],
            recovered_from_db=False,
            messages_were_cleaned=True,
            current_messages=cleaned,
        )

        assert len(result) == 3
        assert result[-1].content == "retry"

    def test_recovered_different_last_message_appends(self):
        """Recovered from DB where last message differs from user_message: should append."""
        user_message = HumanMessage(content="new question")
        current_messages = [
            HumanMessage(content="old question"),
            AIMessage(content="old answer"),
            HumanMessage(content="different question"),
        ]

        result = determine_messages_for_agent(
            user_message=user_message,
            summarization_triggered=False,
            summarized_messages=[],
            recovered_from_db=True,
            messages_were_cleaned=False,
            current_messages=current_messages,
        )

        assert len(result) == 4
        assert result[-1].content == "new question"
