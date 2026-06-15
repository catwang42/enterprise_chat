"""Unit tests for app.utils.slack_tile_router."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.utils.slack_tile_router import (
    _is_timeout,
    classify_message_to_tile,
    get_accessible_chat_tiles,
    route_slack_message,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_app(display_name: str, description: str | None = None) -> MagicMock:
    app = MagicMock()
    app.metadata.app_name = display_name
    app.metadata.description = description
    return app


def _tile(agent_name: str, display_name: str = "", description: str = "") -> dict:
    return {
        "agent_name": agent_name,
        "display_name": display_name or agent_name,
        "description": description or display_name or agent_name,
    }


def _mock_registry(apps: dict) -> MagicMock:
    reg = MagicMock()
    reg.get_chat_apps.return_value = apps
    return reg


# ---------------------------------------------------------------------------
# get_accessible_chat_tiles
# ---------------------------------------------------------------------------


class TestGetAccessibleChatTiles:
    def test_filters_by_can_view_agent(self):
        apps = {
            "tile_a": _make_app("Tile A"),
            "tile_b": _make_app("Tile B"),
            "tile_c": _make_app("Tile C"),
        }

        def can_view(username, groups, agent_name):
            return agent_name != "tile_b"

        with (
            patch("app.apps.registry.portal_registry", _mock_registry(apps)),
            patch("app.agents.config.permissions.can_view_agent", side_effect=can_view),
        ):
            result = get_accessible_chat_tiles("user@example.com", ["group_a"])

        assert [t["agent_name"] for t in result] == ["tile_a", "tile_c"]

    def test_excludes_routing_excluded_tiles(self):
        apps = {
            "tile_a": _make_app("Tile A"),
            "dev_harness": _make_app("Dev Harness"),
        }

        with (
            patch("app.apps.registry.portal_registry", _mock_registry(apps)),
            patch("app.agents.config.permissions.can_view_agent", return_value=True),
            patch(
                "app.utils.slack_tile_router.ROUTING_EXCLUDED_TILES",
                frozenset({"dev_harness"}),
            ),
        ):
            result = get_accessible_chat_tiles("user", [])

        assert len(result) == 1
        assert result[0]["agent_name"] == "tile_a"

    def test_sorted_ascending_by_agent_name(self):
        apps = {
            "zebra": _make_app("Zebra"),
            "alpha": _make_app("Alpha"),
            "mango": _make_app("Mango"),
        }

        with (
            patch("app.apps.registry.portal_registry", _mock_registry(apps)),
            patch("app.agents.config.permissions.can_view_agent", return_value=True),
        ):
            result = get_accessible_chat_tiles("user", [])

        assert [t["agent_name"] for t in result] == ["alpha", "mango", "zebra"]

    def test_description_falls_back_to_display_name(self):
        app = _make_app("Tile Alpha", description=None)
        app.metadata.description = None

        with (
            patch("app.apps.registry.portal_registry", _mock_registry({"tile_a": app})),
            patch("app.agents.config.permissions.can_view_agent", return_value=True),
        ):
            result = get_accessible_chat_tiles("user", [])

        assert result[0]["description"] == "Tile Alpha"


# ---------------------------------------------------------------------------
# classify_message_to_tile — short-circuit paths
# ---------------------------------------------------------------------------


class TestClassifyMessageToTile:
    @pytest.mark.asyncio
    async def test_zero_tiles_returns_fallback_no_llm(self):
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit:
            result = await classify_message_to_tile(
                "hello",
                [],
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "insights_generation"
        mock_emit.assert_called_once_with("short_circuit_zero_tiles")

    @pytest.mark.asyncio
    async def test_single_tile_returns_it_without_llm(self):
        tiles = [_tile("cortana")]
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit:
            result = await classify_message_to_tile(
                "some question",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "cortana"
        mock_emit.assert_called_once_with("short_circuit_single_tile")

    @pytest.mark.asyncio
    async def test_single_tile_non_insights_returns_that_tile(self):
        """Author decision #5: one accessible tile always returns that tile, not fallback."""
        tiles = [_tile("cortana")]
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"):
            result = await classify_message_to_tile(
                "cortana query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "cortana"  # NOT "insights_generation"

    @pytest.mark.asyncio
    async def test_routing_flag_off_skips_llm(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch("app.llm.unified_provider.UnifiedProvider.create_unified_llm") as mock_create,
        ):
            result = await classify_message_to_tile(
                "question",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=False,
            )

        mock_create.assert_not_called()
        assert result == "insights_generation"
        mock_emit.assert_called_once_with("routing_disabled_flag")

    @pytest.mark.asyncio
    async def test_routing_flag_off_returns_first_tile_when_fallback_inaccessible(self):
        tiles = [_tile("cortana"), _tile("finsight")]  # insights_generation not in list
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"):
            result = await classify_message_to_tile(
                "question",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=False,
            )
        assert result == "cortana"  # first sorted tile


# ---------------------------------------------------------------------------
# classify_message_to_tile — LLM paths
# ---------------------------------------------------------------------------


def _llm_returning(content: str) -> MagicMock:
    """Return a mock LLM instance whose ainvoke returns the given content."""
    response = MagicMock()
    response.content = content
    instance = MagicMock()
    instance.ainvoke = AsyncMock(return_value=response)
    return instance


class TestClassifyLLMPaths:
    @pytest.mark.asyncio
    async def test_valid_llm_response_returns_agent(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("cortana"),
            ),
        ):
            result = await classify_message_to_tile(
                "cortana query",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        assert result == "cortana"
        mock_emit.assert_called_once_with("classified")

    @pytest.mark.asyncio
    async def test_llm_response_normalized(self):
        """Model output with surrounding whitespace / quotes is normalized."""
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("  'Cortana'  "),
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "cortana"

    @pytest.mark.asyncio
    async def test_llm_hallucinated_name_fallback_to_insights_when_accessible(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("completely_unknown_tile_xyz"),
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        assert result == "insights_generation"
        mock_emit.assert_called_once_with("fallback_invalid_model_output")

    @pytest.mark.asyncio
    async def test_llm_hallucinated_name_returns_first_tile_when_fallback_inaccessible(self):
        tiles = [_tile("cortana"), _tile("finsight")]  # no insights_generation
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("totally_unknown"),
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "cortana"  # first sorted accessible tile

    @pytest.mark.asyncio
    async def test_primary_timeout_triggers_secondary_success(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]

        call_count = 0
        success_response = MagicMock()
        success_response.content = "cortana"

        async def mock_ainvoke(messages):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise asyncio.TimeoutError()
            return success_response

        mock_instance = MagicMock()
        mock_instance.ainvoke = mock_ainvoke

        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=mock_instance,
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        emit_results = [c.args[0] for c in mock_emit.call_args_list]
        assert "fallback_timeout_primary" in emit_results
        assert "classified" in emit_results
        assert result == "cortana"

    @pytest.mark.asyncio
    async def test_primary_timeout_secondary_also_times_out(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]

        async def mock_ainvoke(messages):
            raise asyncio.TimeoutError()

        mock_instance = MagicMock()
        mock_instance.ainvoke = mock_ainvoke

        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=mock_instance,
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        emit_results = [c.args[0] for c in mock_emit.call_args_list]
        assert "fallback_timeout_primary" in emit_results
        assert "fallback_timeout_secondary" in emit_results
        assert result == "insights_generation"

    @pytest.mark.asyncio
    async def test_openai_timeout_error_triggers_secondary(self):
        """openai.APITimeoutError from the primary triggers the secondary attempt."""
        import openai

        tiles = [_tile("cortana"), _tile("insights_generation")]

        call_count = 0
        success_response = MagicMock()
        success_response.content = "cortana"

        async def mock_ainvoke(messages):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise openai.APITimeoutError(request=MagicMock())
            return success_response

        mock_instance = MagicMock()
        mock_instance.ainvoke = mock_ainvoke

        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=mock_instance,
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                        primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        emit_results = [c.args[0] for c in mock_emit.call_args_list]
        assert "fallback_timeout_primary" in emit_results
        assert result == "cortana"

    @pytest.mark.asyncio
    async def test_api_error_on_primary_skips_secondary(self):
        """Non-timeout errors on the primary skip the secondary."""
        tiles = [_tile("cortana"), _tile("insights_generation")]
        call_count = 0

        async def mock_ainvoke(messages):
            nonlocal call_count
            call_count += 1
            raise ValueError("API error")

        mock_instance = MagicMock()
        mock_instance.ainvoke = mock_ainvoke

        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=mock_instance,
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        assert call_count == 1  # secondary NOT called
        mock_emit.assert_called_once_with("fallback_error")
        assert result == "insights_generation"

    @pytest.mark.asyncio
    async def test_mixed_case_agent_name_matched_and_actual_case_returned(self):
        """BUG 3: agent names with uppercase letters are matched after lowercasing,
        and the actual-case name (not the lowercased LLM output) is returned."""
        tiles = [_tile("CamelCaseAgent"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("camelcaseagent"),
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "CamelCaseAgent"
        mock_emit.assert_called_once_with("classified")

    @pytest.mark.asyncio
    async def test_never_raises_on_exception(self):
        """classify_message_to_tile never raises under any circumstance."""
        tiles = [_tile("cortana"), _tile("insights_generation")]

        async def mock_ainvoke(messages):
            raise RuntimeError("unexpected crash")

        mock_instance = MagicMock()
        mock_instance.ainvoke = mock_ainvoke

        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=mock_instance,
            ),
        ):
            result = await classify_message_to_tile(
                "query",
                tiles,
                fallback="insights_generation",
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )

        assert result == "insights_generation"


# ---------------------------------------------------------------------------
# classify_message_to_tile — metric emission per outcome
# ---------------------------------------------------------------------------


class TestMetricEmission:
    @pytest.mark.asyncio
    async def test_emits_short_circuit_zero_tiles(self):
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit:
            await classify_message_to_tile(
                "q", [], primary_model="m1", fallback_model="m2", routing_enabled=True
            )
        mock_emit.assert_called_once_with("short_circuit_zero_tiles")

    @pytest.mark.asyncio
    async def test_emits_short_circuit_single_tile(self):
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit:
            await classify_message_to_tile(
                "q",
                [_tile("only_tile")],
                primary_model="m1",
                fallback_model="m2",
                routing_enabled=True,
            )
        mock_emit.assert_called_once_with("short_circuit_single_tile")

    @pytest.mark.asyncio
    async def test_emits_routing_disabled_flag(self):
        tiles = [_tile("a"), _tile("b")]
        with patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit:
            await classify_message_to_tile(
                "q", tiles, primary_model="m1", fallback_model="m2", routing_enabled=False
            )
        mock_emit.assert_called_once_with("routing_disabled_flag")

    @pytest.mark.asyncio
    async def test_emits_classified(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("cortana"),
            ),
        ):
            await classify_message_to_tile(
                "q",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        mock_emit.assert_called_once_with("classified")

    @pytest.mark.asyncio
    async def test_emits_fallback_invalid_model_output(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric") as mock_emit,
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("not_a_valid_tile"),
            ),
        ):
            await classify_message_to_tile(
                "q",
                tiles,
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        mock_emit.assert_called_once_with("fallback_invalid_model_output")


# ---------------------------------------------------------------------------
# route_slack_message — end-to-end
# ---------------------------------------------------------------------------


class TestRouteSlackMessage:
    @pytest.mark.asyncio
    async def test_end_to_end_delegates_to_classify(self):
        tiles = [_tile("cortana"), _tile("insights_generation")]
        with (
            patch(
                "app.utils.slack_tile_router.get_accessible_chat_tiles",
                return_value=tiles,
            ),
            patch("app.utils.slack_tile_router.emit_slack_tile_routing_metric"),
            patch(
                "app.llm.unified_provider.UnifiedProvider.create_unified_llm",
                return_value=_llm_returning("insights_generation"),
            ),
        ):
            result = await route_slack_message(
                "analytics question",
                "user@example.com",
                ["group_a"],
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "insights_generation"

    @pytest.mark.asyncio
    async def test_never_raises_on_exception(self):
        with patch(
            "app.utils.slack_tile_router.get_accessible_chat_tiles",
            side_effect=RuntimeError("registry down"),
        ):
            result = await route_slack_message(
                "query",
                "user",
                [],
                primary_model="gpt-5-mini",
                fallback_model="gpt-4.1-nano",
                routing_enabled=True,
            )
        assert result == "insights_generation"


# ---------------------------------------------------------------------------
# _is_timeout helper
# ---------------------------------------------------------------------------


class TestIsTimeout:
    def test_asyncio_timeout_error(self):
        assert _is_timeout(asyncio.TimeoutError())

    def test_openai_api_timeout_error(self):
        import openai

        assert _is_timeout(openai.APITimeoutError(request=MagicMock()))

    def test_httpx_timeout_exception(self):
        import httpx

        assert _is_timeout(httpx.TimeoutException("timed out"))

    def test_non_timeout_exception(self):
        assert not _is_timeout(ValueError("not a timeout"))
        assert not _is_timeout(RuntimeError("crash"))
        assert not _is_timeout(Exception("generic"))
