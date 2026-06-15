"""
Unit tests for MCP Tool Service.

Tests the tool filtering, ranking generation, and cache functionality.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.services.mcp_tool_service import (
    MCPToolService,
    MCPToolsCache,
    generate_ranking_from_servers,
    get_tools_for_servers,
)


class MockTool:
    """Mock tool object for testing."""
    def __init__(self, name: str, description: str = "Test description"):
        self.name = name
        self.description = description


class TestFilterToolsByUserSelection:
    """Tests for filter_tools_by_user_selection method."""

    def test_none_tool_selections_returns_all_tools(self):
        """When tool_selections is None, all tools should be returned (backward compatibility)."""
        tools = [MockTool("tool1"), MockTool("tool2"), MockTool("tool3")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections=None
        )

        assert len(result) == 3
        assert result == tools

    def test_empty_dict_tool_selections_returns_all_tools(self):
        """When tool_selections is empty dict {}, all tools should be returned (bug fix for ADW-11263)."""
        tools = [MockTool("tool1"), MockTool("tool2"), MockTool("tool3")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={}
        )

        # This is the key fix - empty dict should behave same as None
        assert len(result) == 3
        assert result == tools

    def test_server_not_in_selections_returns_empty(self):
        """When server is not in tool_selections, no tools should be returned."""
        tools = [MockTool("tool1"), MockTool("tool2")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={"midas": ["search"]}  # grab-data not included
        )

        assert len(result) == 0

    def test_empty_tool_list_for_server_returns_empty(self):
        """When server has empty tool list, no tools should be returned."""
        tools = [MockTool("tool1"), MockTool("tool2")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={"grab-data": []}  # Explicit empty list
        )

        assert len(result) == 0

    def test_explicit_tool_selection_filters_correctly(self):
        """When specific tools are selected, only those should be returned."""
        tools = [MockTool("tool1"), MockTool("tool2"), MockTool("tool3")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={"grab-data": ["tool1", "tool3"]}
        )

        assert len(result) == 2
        tool_names = [t.name for t in result]
        assert "tool1" in tool_names
        assert "tool3" in tool_names
        assert "tool2" not in tool_names

    def test_missing_tool_in_selection_logged_but_not_returned(self):
        """When selected tool doesn't exist, it's not included in result."""
        tools = [MockTool("tool1"), MockTool("tool2")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={"grab-data": ["tool1", "nonexistent_tool"]}
        )

        assert len(result) == 1
        assert result[0].name == "tool1"

    def test_null_value_for_server_returns_all_tools(self):
        """When server has None value (not empty list), all tools should be returned.

        This handles the case where we couldn't authenticate with the server to fetch
        the tool list, so we default to "all tools available".
        """
        tools = [MockTool("tool1"), MockTool("tool2"), MockTool("tool3")]

        result = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="grab-data",
            tool_selections={"grab-data": None}  # None value, not empty list
        )

        # None value means "all tools available"
        assert len(result) == 3
        assert result == tools

    def test_null_value_different_from_empty_list(self):
        """None value (all tools) is semantically different from [] (no tools)."""
        tools = [MockTool("tool1"), MockTool("tool2")]

        # None = all tools
        result_none = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="server",
            tool_selections={"server": None}
        )

        # [] = no tools
        result_empty = MCPToolService.filter_tools_by_user_selection(
            tools=tools,
            server_name="server",
            tool_selections={"server": []}
        )

        assert len(result_none) == 2, "None should return all tools"
        assert len(result_empty) == 0, "Empty list should return no tools"


class TestGenerateRankingFromServers:
    """Tests for generate_ranking_from_servers helper function."""

    def test_single_server_gets_rank_1(self):
        """Single server should get rank 1."""
        result = generate_ranking_from_servers(["grab-data"])

        assert result == [{"id": "grab-data", "rank": 1}]

    def test_multiple_servers_ranked_sequentially(self):
        """Multiple servers should be ranked 1, 2, 3... (1-indexed)."""
        result = generate_ranking_from_servers(["grab-data", "midas", "hubble"])

        assert result == [
            {"id": "grab-data", "rank": 1},
            {"id": "midas", "rank": 2},
            {"id": "hubble", "rank": 3}
        ]

    def test_empty_list_returns_empty(self):
        """Empty server list should return empty ranking."""
        result = generate_ranking_from_servers([])

        assert result == []

    def test_ranking_preserves_order(self):
        """Ranking should preserve the input order."""
        # Different order
        result = generate_ranking_from_servers(["hubble", "grab-data", "midas"])

        assert result == [
            {"id": "hubble", "rank": 1},
            {"id": "grab-data", "rank": 2},
            {"id": "midas", "rank": 3}
        ]


class TestMCPToolsCache:
    """Tests for MCPToolsCache class."""

    @patch("app.agents.services.mcp_tool_service.RedisCache")
    def test_cache_is_singleton(self, mock_redis_cache):
        """MCPToolsCache should be a singleton."""
        # Reset singleton for test
        MCPToolsCache._instance = None

        cache1 = MCPToolsCache()
        cache2 = MCPToolsCache()

        assert cache1 is cache2

    @patch("app.agents.services.mcp_tool_service.RedisCache")
    def test_get_tools_returns_cached_value(self, mock_redis_cache):
        """get_tools should return value from Redis cache."""
        MCPToolsCache._instance = None

        mock_cache_instance = MagicMock()
        mock_cache_instance.get.return_value = ["tool1", "tool2"]
        mock_redis_cache.return_value = mock_cache_instance

        cache = MCPToolsCache()
        result = cache.get_tools("grab-data")

        assert result == ["tool1", "tool2"]
        mock_cache_instance.get.assert_called_once_with("grab-data")

    @patch("app.agents.services.mcp_tool_service.RedisCache")
    def test_cache_tools_stores_value(self, mock_redis_cache):
        """cache_tools should store value in Redis cache."""
        MCPToolsCache._instance = None

        mock_cache_instance = MagicMock()
        mock_redis_cache.return_value = mock_cache_instance

        cache = MCPToolsCache()
        cache.cache_tools("grab-data", ["tool1", "tool2"])

        mock_cache_instance.set.assert_called_once_with("grab-data", ["tool1", "tool2"])


class TestGetToolsForServers:
    """Tests for get_tools_for_servers async function.

    Note: These tests patch at the source module level since the function
    uses inline imports (from X import Y) inside the function body.
    """

    @pytest.mark.asyncio
    async def test_returns_empty_for_empty_server_list(self):
        """Should return empty dict when no servers requested."""
        # This is a simple test case that doesn't require complex mocking
        with patch("app.agents.services.mcp_tool_service.get_mcp_tools_cache") as mock_cache_fn:
            mock_cache = MagicMock()
            mock_cache.get_tools.return_value = None
            mock_cache_fn.return_value = mock_cache

            with patch("app.agents.services.mcp_auth_service.MCPAuthService") as mock_auth:
                mock_auth_instance = MagicMock()
                mock_auth_instance.get_tokens_for_servers = AsyncMock(return_value={})
                mock_auth.return_value = mock_auth_instance

                with patch("app.agents.services.mcp_connection_service.MCPConnectionService"):
                    result = await get_tools_for_servers([], session_id=None)

                    # Empty input should return empty output
                    assert result == {}

    @pytest.mark.asyncio
    async def test_uses_cache_when_available(self):
        """Should return cached tools without network calls when cache hit."""
        with patch("app.agents.services.mcp_tool_service.get_mcp_tools_cache") as mock_get_cache:
            mock_cache = MagicMock()
            mock_cache.get_tools.return_value = ["cached_tool1", "cached_tool2"]
            mock_get_cache.return_value = mock_cache

            # When all servers are cached, auth service should still be created
            # but get_tokens_for_servers shouldn't be called since servers_to_fetch is empty
            with patch("app.agents.services.mcp_auth_service.MCPAuthService") as mock_auth:
                mock_auth_instance = MagicMock()
                mock_auth_instance.get_tokens_for_servers = AsyncMock(return_value={})
                mock_auth.return_value = mock_auth_instance

                with patch("app.agents.services.mcp_connection_service.MCPConnectionService"):
                    result = await get_tools_for_servers(["grab-data"], session_id=None)

                    assert result == {"grab-data": ["cached_tool1", "cached_tool2"]}
                    # Auth service is still instantiated (minor inefficiency)
                    # but get_tokens_for_servers should not be called when servers_to_fetch is empty


class TestToolSelectionsSemantics:
    """
    Tests documenting the semantic difference between None, {}, and explicit selections.

    These tests serve as documentation of the expected behavior after the ADW-11263 fix.
    """

    def test_none_means_backward_compatibility_all_tools(self):
        """
        None = backward compatibility mode.

        When tool_selections is None (not provided), ALL tools are returned.
        This maintains backward compatibility with agents created before
        the tool selection feature was added.
        """
        tools = [MockTool("t1"), MockTool("t2"), MockTool("t3")]
        result = MCPToolService.filter_tools_by_user_selection(tools, "server", None)
        assert len(result) == len(tools), "None should return ALL tools"

    def test_empty_dict_also_means_all_tools(self):
        """
        {} = treated same as None (after ADW-11263 fix).

        When frontend sends empty dict (which happens when effective-config
        returns null for tool_selections), it should be treated the same as
        None to maintain consistent behavior.
        """
        tools = [MockTool("t1"), MockTool("t2"), MockTool("t3")]
        result = MCPToolService.filter_tools_by_user_selection(tools, "server", {})
        assert len(result) == len(tools), "{} should return ALL tools (same as None)"

    def test_server_with_empty_list_means_disable_all(self):
        """
        {"server": []} = explicitly disable all tools for that server.

        This is different from {} - here the server IS in the dict,
        but with an empty list, meaning the user explicitly chose
        to disable all tools from this server.
        """
        tools = [MockTool("t1"), MockTool("t2"), MockTool("t3")]
        result = MCPToolService.filter_tools_by_user_selection(
            tools, "server", {"server": []}
        )
        assert len(result) == 0, "Empty list for server means disable ALL tools"

    def test_server_not_in_dict_means_server_disabled(self):
        """
        {"other_server": [...]} = this server is disabled.

        When a server is NOT present in tool_selections but other servers are,
        it means this server was deactivated by the user.
        """
        tools = [MockTool("t1"), MockTool("t2")]
        result = MCPToolService.filter_tools_by_user_selection(
            tools, "my_server", {"other_server": ["tool1"]}
        )
        assert len(result) == 0, "Server not in dict means server is disabled"

    def test_explicit_selection_filters_to_specified_tools(self):
        """
        {"server": ["tool1", "tool2"]} = only these tools enabled.

        When specific tools are listed, only those tools are returned.
        """
        tools = [MockTool("t1"), MockTool("t2"), MockTool("t3")]
        result = MCPToolService.filter_tools_by_user_selection(
            tools, "server", {"server": ["t1", "t3"]}
        )
        assert len(result) == 2, "Should return only selected tools"
        names = [t.name for t in result]
        assert "t1" in names and "t3" in names
        assert "t2" not in names

    def test_null_value_for_server_means_all_tools(self):
        """
        {"server": None} = all tools enabled for that server.

        This is used when we couldn't authenticate with the server to fetch
        the tool list. Instead of disabling the server entirely (which would
        defeat the purpose of onboarding the MCP), we assume all tools are
        available and let the actual tool call fail if needed.
        """
        tools = [MockTool("t1"), MockTool("t2"), MockTool("t3")]
        result = MCPToolService.filter_tools_by_user_selection(
            tools, "server", {"server": None}
        )
        assert len(result) == len(tools), "None value should return ALL tools"

    def test_null_vs_empty_list_semantics(self):
        """
        Clarify the semantic difference between None and []:

        - {"server": None} = couldn't fetch tools, assume all available
        - {"server": []}   = explicitly disable all tools from this server
        """
        tools = [MockTool("t1"), MockTool("t2")]

        # None = all tools (couldn't authenticate)
        result_none = MCPToolService.filter_tools_by_user_selection(
            tools, "server", {"server": None}
        )

        # [] = explicitly no tools
        result_empty = MCPToolService.filter_tools_by_user_selection(
            tools, "server", {"server": []}
        )

        assert len(result_none) == 2, "None = all tools available"
        assert len(result_empty) == 0, "[] = explicitly disabled"
