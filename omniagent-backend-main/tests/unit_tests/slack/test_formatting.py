"""Unit tests for Slack message formatting utilities."""

import pytest

from app.utils.slack_ui import md_to_slack_mrkdwn, truncate_for_slack


class TestMdToSlackMrkdwn:
    # ------------------------------------------------------------------
    # Bold
    # ------------------------------------------------------------------

    def test_bold_double_asterisk(self):
        assert md_to_slack_mrkdwn("**bold**") == "*bold*"

    def test_bold_double_underscore(self):
        assert md_to_slack_mrkdwn("__bold__") == "*bold*"

    def test_bold_not_converted_to_italic(self):
        """Regression: **bold** must produce *bold*, never _bold_."""
        result = md_to_slack_mrkdwn("**bold text**")
        assert result == "*bold text*"
        assert "_bold text_" not in result

    def test_bold_with_ampersand(self):
        """& inside bold must be escaped but bold markers still converted."""
        result = md_to_slack_mrkdwn("**Food & Mart**")
        assert result == "*Food &amp; Mart*"

    # ------------------------------------------------------------------
    # Italic
    # ------------------------------------------------------------------

    def test_italic_single_asterisk(self):
        assert md_to_slack_mrkdwn("*italic*") == "_italic_"

    def test_italic_single_underscore(self):
        assert md_to_slack_mrkdwn("_italic_") == "_italic_"

    # ------------------------------------------------------------------
    # Headers → bold (core bug-fix regressions)
    # ------------------------------------------------------------------

    def test_header_h1_becomes_bold(self):
        assert md_to_slack_mrkdwn("# Section") == "*Section*"

    def test_header_h2(self):
        assert md_to_slack_mrkdwn("## Sub-section") == "*Sub-section*"

    def test_header_h3(self):
        assert md_to_slack_mrkdwn("### Detail") == "*Detail*"

    def test_header_h6(self):
        assert md_to_slack_mrkdwn("###### Deep heading") == "*Deep heading*"

    def test_header_not_converted_to_italic(self):
        """Regression: # Header must produce *Header*, never _Header_."""
        result = md_to_slack_mrkdwn("# Section Title")
        assert result == "*Section Title*"
        assert "_Section Title_" not in result

    def test_header_h2_not_italic(self):
        """Regression: ## header must produce *bold*, never _italic_."""
        result = md_to_slack_mrkdwn("## Food Service URLs")
        assert result == "*Food Service URLs*"
        assert "_Food Service URLs_" not in result

    def test_header_with_inner_bold_double_asterisk(self):
        """Regression: ## **Heading** must produce *Heading*, not ***Heading***."""
        result = md_to_slack_mrkdwn("## **Food Service URLs**")
        assert result == "*Food Service URLs*"
        assert "***" not in result
        assert "_Food Service URLs_" not in result

    def test_header_h3_with_inner_bold(self):
        """Regression: ### **Food TRX Portal** → *Food TRX Portal*."""
        result = md_to_slack_mrkdwn("### **Food TRX Portal (Food Transactions Portal)**")
        assert result == "*Food TRX Portal (Food Transactions Portal)*"
        assert "***" not in result

    def test_header_with_inner_bold_double_underscore(self):
        assert md_to_slack_mrkdwn("## __Heading__") == "*Heading*"

    def test_header_with_ampersand(self):
        """& inside a header must be entity-escaped."""
        result = md_to_slack_mrkdwn("### Food & Mart Discovery Dashboard")
        assert result == "*Food &amp; Mart Discovery Dashboard*"

    def test_header_with_bold_and_ampersand(self):
        """Regression: ### **Food & Mart** → *Food &amp; Mart* (no triple asterisks)."""
        result = md_to_slack_mrkdwn("### **Food & Mart Discovery Dashboard**")
        assert result == "*Food &amp; Mart Discovery Dashboard*"
        assert "***" not in result

    def test_multiple_headers(self):
        result = md_to_slack_mrkdwn("# First\n## Second")
        assert result == "*First*\n*Second*"

    def test_multiple_mixed_headers_and_bold(self):
        """Full realistic agent output with mixed ## **heading** and - **bold** bullets."""
        text = (
            "## **Food Service URLs**\n"
            "\n"
            "### **Food TRX Portal**\n"
            "- **STG**: https://trx.stg-example.com/\n"
            "- **PRD**: https://trx.example.com/\n"
        )
        result = md_to_slack_mrkdwn(text)
        assert "*Food Service URLs*" in result
        assert "*Food TRX Portal*" in result
        assert "• *STG*:" in result
        assert "• *PRD*:" in result
        # No triple asterisks anywhere
        assert "***" not in result
        # Headings must not be italic
        assert "_Food Service URLs_" not in result
        assert "_Food TRX Portal_" not in result

    # ------------------------------------------------------------------
    # Bullets
    # ------------------------------------------------------------------

    def test_bullet_dash(self):
        assert md_to_slack_mrkdwn("- item") == "• item"

    def test_bullet_asterisk(self):
        assert md_to_slack_mrkdwn("* item") == "• item"

    def test_bullet_plus(self):
        assert md_to_slack_mrkdwn("+ item") == "• item"

    def test_bullet_with_bold_content(self):
        assert md_to_slack_mrkdwn("- **STG**: value") == "• *STG*: value"

    def test_bullet_with_inline_code(self):
        result = md_to_slack_mrkdwn("- **STG**: `https://trx.stg-example.com/`")
        assert result == "• *STG*: `https://trx.stg-example.com/`"

    def test_bold_wrapping_inline_code(self):
        """Regression: **`code`** must produce *`code`*, not *STASHn* (stash restoration order bug)."""
        result = md_to_slack_mrkdwn("**`my_table`**")
        assert result == "*`my_table`*"
        assert "STASH" not in result

    def test_bold_wrapping_inline_code_in_list(self):
        """Regression: list items with **`table`** must restore the inner code spans."""
        text = "1. **`TABLE_A`** - MANDATORY\n2. **`TABLE_B`** - for USD"
        result = md_to_slack_mrkdwn(text)
        assert "`TABLE_A`" in result
        assert "`TABLE_B`" in result
        assert "STASH" not in result

    def test_many_inline_codes_some_bold_wrapped(self):
        """Regression: mix of plain and bold-wrapped inline codes all restore correctly."""
        text = (
            "## Main Tables\n"
            "\n"
            "1. `PLAIN_A` - plain\n"
            "2. **`BOLD_B`** - bold wrapped\n"
            "3. `PLAIN_C` - plain\n"
            "- MUST use **`BOLD_D`**\n"
        )
        result = md_to_slack_mrkdwn(text)
        assert "`PLAIN_A`" in result
        assert "`BOLD_B`" in result
        assert "`PLAIN_C`" in result
        assert "`BOLD_D`" in result
        assert "STASH" not in result

    # ------------------------------------------------------------------
    # Links
    # ------------------------------------------------------------------

    def test_link(self):
        result = md_to_slack_mrkdwn("[Google](https://google.com)")
        assert result == "<https://google.com|Google>"

    def test_link_with_ampersand_in_url(self):
        """& in a URL must not be double-escaped inside the Slack link."""
        result = md_to_slack_mrkdwn("[Search](https://example.com?a=1&b=2)")
        assert result == "<https://example.com?a=1&b=2|Search>"

    def test_image_stripped(self):
        result = md_to_slack_mrkdwn("![alt text](https://example.com/img.png)")
        assert result == ""

    # ------------------------------------------------------------------
    # Inline and fenced code — must be preserved verbatim
    # ------------------------------------------------------------------

    def test_inline_code_preserved(self):
        text = "Use `print()` to output."
        assert md_to_slack_mrkdwn(text) == text

    def test_fenced_code_block_preserved(self):
        code = "```python\nprint('hello')\n```"
        assert md_to_slack_mrkdwn(code) == code

    def test_bold_inside_code_block_not_converted(self):
        code = "```\n**not bold** and *not italic*\n```"
        result = md_to_slack_mrkdwn(code)
        assert "**not bold**" in result
        assert "*not italic*" in result

    def test_inline_code_bold_not_converted(self):
        result = md_to_slack_mrkdwn("Use `**raw**` here.")
        assert "`**raw**`" in result

    # ------------------------------------------------------------------
    # Special character escaping
    # ------------------------------------------------------------------

    def test_ampersand_escaped(self):
        assert md_to_slack_mrkdwn("A & B") == "A &amp; B"

    def test_less_than_escaped(self):
        assert md_to_slack_mrkdwn("a < b") == "a &lt; b"

    def test_greater_than_escaped(self):
        assert md_to_slack_mrkdwn("a > b") == "a &gt; b"

    # ------------------------------------------------------------------
    # Strikethrough
    # ------------------------------------------------------------------

    def test_strikethrough(self):
        assert md_to_slack_mrkdwn("~~deleted~~") == "~deleted~"

    # ------------------------------------------------------------------
    # Mixed / edge cases
    # ------------------------------------------------------------------

    def test_bold_and_italic_together(self):
        result = md_to_slack_mrkdwn("**bold** and *italic*")
        assert result == "*bold* and _italic_"

    def test_mixed_content(self):
        text = "# Results\n**Summary**: *see below*"
        result = md_to_slack_mrkdwn(text)
        assert "*Results*" in result
        assert "*Summary*" in result
        assert "_see below_" in result

    def test_plain_text_unchanged(self):
        text = "Just plain text with no markdown."
        assert md_to_slack_mrkdwn(text) == text

    def test_empty_string(self):
        assert md_to_slack_mrkdwn("") == ""


class TestTruncateForSlack:
    def test_short_text_unchanged(self):
        assert truncate_for_slack("Hello") == "Hello"

    def test_exactly_at_limit_unchanged(self):
        text = "x" * 12000
        assert truncate_for_slack(text) == text

    def test_over_limit_appends_truncation_note(self):
        text = "x" * 13000
        result = truncate_for_slack(text)
        assert "truncated" in result.lower()
        assert "OmniAgent" in result

    def test_total_length_within_limit(self):
        """Output must never exceed the 12000-char markdown block limit."""
        text = "x" * 13000
        assert len(truncate_for_slack(text)) <= 12000

    def test_truncates_at_last_newline(self):
        # Newline well past the halfway point → cut there for a clean break
        text = "a" * 7000 + "\n" + "b" * 7000
        result = truncate_for_slack(text)
        body = result.split("\n\n_(Response truncated")[0]
        assert "b" not in body

    def test_no_useful_newline_truncates_at_character_limit(self):
        # Newline in first quarter (pos 100 < limit//2) → falls back to char limit
        text = "a" * 100 + "\n" + "b" * 13000
        result = truncate_for_slack(text)
        assert "truncated" in result.lower()
        assert result.startswith("a" * 100)

    def test_custom_limit(self):
        text = "x" * 200
        result = truncate_for_slack(text, limit=100)
        assert "truncated" in result.lower()
        body = result.split("\n\n_(Response truncated")[0]
        assert len(body) <= 100


class TestSplitTextIntoSlackMarkdownChunks:
    def test_short_single_chunk(self):
        from app.utils.slack_ui import split_text_into_slack_markdown_chunks

        assert split_text_into_slack_markdown_chunks("hello", max_chars=100) == ["hello"]

    def test_empty(self):
        from app.utils.slack_ui import split_text_into_slack_markdown_chunks

        assert split_text_into_slack_markdown_chunks("") == []

    def test_splits_long_text(self):
        from app.utils.slack_ui import split_text_into_slack_markdown_chunks

        a = "a" * 3000
        b = "b" * 3000
        text = a + "\n\n" + b
        chunks = split_text_into_slack_markdown_chunks(text, max_chars=2500)
        assert len(chunks) >= 2
        assert "".join(chunks) == text


class TestChunkBlocksForSlackMessages:
    def test_single_batch_under_limit(self):
        from app.utils.slack_ui import chunk_blocks_for_slack_messages

        blocks = [{"type": "section", "block_id": str(i)} for i in range(10)]
        batches = chunk_blocks_for_slack_messages(blocks, max_blocks=49)
        assert len(batches) == 1
        assert len(batches[0]) == 10

    def test_multiple_batches(self):
        from app.utils.slack_ui import chunk_blocks_for_slack_messages

        blocks = [{"type": "section", "block_id": str(i)} for i in range(100)]
        batches = chunk_blocks_for_slack_messages(blocks, max_blocks=40)
        assert len(batches) == 3
        assert len(batches[0]) == 40
        assert len(batches[1]) == 40
        assert len(batches[2]) == 20


class TestUpdateToolItemsFromEventDict:
    def test_tool_call_appends_item(self):
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items: list = []
        event = {
            "type": "tool_call",
            "content": {"parts": [{"function_call": {"name": "search", "args": {"q": "revenue"}}}]},
        }
        update_tool_items_from_event_dict(event, items)
        assert items == [{"name": "search", "args": {"q": "revenue"}, "result": None}]

    def test_tool_response_attaches_result(self):
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items = [{"name": "search", "args": {}, "result": None}]
        event = {
            "type": "tool_response",
            "content": {"parts": [{"function_response": {"name": "search", "response": {"result": "42"}}}]},
        }
        update_tool_items_from_event_dict(event, items)
        assert items[0]["result"] == "42"

    def test_tool_response_matches_most_recent_unresolved(self):
        """Two calls to same tool — response attaches to the latest unresolved entry."""
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items = [
            {"name": "search", "args": {}, "result": "first"},
            {"name": "search", "args": {}, "result": None},
        ]
        event = {
            "type": "tool_response",
            "content": {"parts": [{"function_response": {"name": "search", "response": {"result": "second"}}}]},
        }
        update_tool_items_from_event_dict(event, items)
        assert items[0]["result"] == "first"
        assert items[1]["result"] == "second"

    def test_unknown_event_type_ignored(self):
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items: list = []
        update_tool_items_from_event_dict({"type": "token_count"}, items)
        assert items == []

    def test_empty_event_ignored(self):
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items: list = []
        update_tool_items_from_event_dict({}, items)
        assert items == []

    def test_tool_call_missing_parts_ignored(self):
        from app.utils.slack_ui import update_tool_items_from_event_dict

        items: list = []
        update_tool_items_from_event_dict({"type": "tool_call", "content": {"parts": []}}, items)
        assert items == []


class TestBuildSlackMentionResponseBlocks:
    def test_short_body_single_markdown_block(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        blocks = build_slack_mention_response_blocks("Hello world")
        assert len(blocks) == 2
        assert blocks[0]["type"] == "task_card"
        assert blocks[1] == {"type": "markdown", "text": "Hello world"}

    def test_empty_reply_two_blocks_no_crash(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        blocks = build_slack_mention_response_blocks("")
        assert len(blocks) == 2
        assert blocks[0]["type"] == "task_card"
        assert blocks[1] == {"type": "markdown", "text": ""}

    def test_planning_text_in_task_card_details(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        tool_calls = [{"name": "search", "args": {}, "result": None}]
        blocks = build_slack_mention_response_blocks(
            "Answer", tool_calls=tool_calls, planning_text="Step 1: query data"
        )
        task_card = blocks[0]
        assert task_card["type"] == "task_card"
        assert "details" in task_card
        details_text = str(task_card["details"])
        assert "Step 1: query data" in details_text

    def test_over_budget_truncates_to_49_blocks_with_omniagent_link(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        # 49 chunks of 4000 chars each (newline at pos 3999 ensures clean split)
        body = ("x" * 3999 + "\n") * 49
        omniagent_url = "https://omniagent.example.com/insights?load_session=abc123"
        blocks = build_slack_mention_response_blocks(body, omniagent_url=omniagent_url, omniagent_tile_name="Insights Lab")

        assert len(blocks) == 49
        assert blocks[0]["type"] == "task_card"
        footer = blocks[-1]
        assert footer["type"] == "markdown"
        assert "Truncated" in footer["text"]
        assert f"<{omniagent_url}|" in footer["text"]
        assert "Insights Lab" in footer["text"]

    def test_over_budget_no_omniagent_url_footer_has_no_link(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        body = ("x" * 3999 + "\n") * 49
        blocks = build_slack_mention_response_blocks(body, omniagent_url=None)

        assert len(blocks) == 49
        footer = blocks[-1]
        assert footer["type"] == "markdown"
        assert "truncated" in footer["text"].lower()
        assert "<url|" not in footer["text"]
        assert "https://" not in footer["text"]

    def test_exactly_48_chunks_no_truncation(self):
        from app.utils.slack_ui import build_slack_mention_response_blocks

        body = ("x" * 3999 + "\n") * 48
        blocks = build_slack_mention_response_blocks(body, omniagent_url="https://omniagent.example.com/x?load_session=s")

        # 1 task_card + 48 markdown blocks = 49 total, no footer
        assert len(blocks) == 49
        assert all(b.get("type") == "markdown" for b in blocks[1:])
        # No truncation footer — last block should be a content chunk, not a "Truncated" footer
        assert "Truncated" not in blocks[-1]["text"]


class TestBuildWebMirrorResponseBlocks:
    def test_includes_task_card_and_markdown(self):
        from app.utils.slack_ui import build_web_mirror_response_blocks

        blocks = build_web_mirror_response_blocks("Hello")
        assert len(blocks) == 2
        assert blocks[0]["type"] == "task_card"
        assert blocks[1] == {"type": "markdown", "text": "Hello"}

    def test_long_body_multiple_markdown_blocks(self):
        from app.utils.slack_ui import SLACK_MIRROR_MARKDOWN_CHUNK_CHARS, build_web_mirror_response_blocks

        body = "x" * (SLACK_MIRROR_MARKDOWN_CHUNK_CHARS + 500)
        blocks = build_web_mirror_response_blocks(body)
        assert blocks[0]["type"] == "task_card"
        md_blocks = [b for b in blocks if b.get("type") == "markdown"]
        assert len(md_blocks) >= 2
        assert "".join(b["text"] for b in md_blocks) == body

    def test_includes_tool_details_when_tool_calls_provided(self):
        from app.utils.slack_ui import build_web_mirror_response_blocks

        tool_calls = [{"name": "search", "args": {"q": "revenue"}, "result": "42"}]
        blocks = build_web_mirror_response_blocks("Answer", tool_calls)
        task_card = blocks[0]
        assert task_card["type"] == "task_card"
        assert "details" in task_card

    def test_no_details_when_tool_calls_empty(self):
        from app.utils.slack_ui import build_web_mirror_response_blocks

        blocks = build_web_mirror_response_blocks("Answer", [])
        assert "details" not in blocks[0]

    def test_no_details_when_tool_calls_none(self):
        from app.utils.slack_ui import build_web_mirror_response_blocks

        blocks = build_web_mirror_response_blocks("Answer", None)
        assert "details" not in blocks[0]
