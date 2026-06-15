import re

_SLACK_SECTION_TEXT_LIMIT = 12000

_TRUNCATION_SUFFIX = "\n\n_(Response truncated. Full answer available on the OmniAgent Insights Lab portal.)_"


def md_to_slack_mrkdwn(text: str) -> str:
    """Convert standard Markdown to Slack mrkdwn format.

    Handles:
    - Bold: **text** / __text__ -> *text*
    - Italic: *text* / _text_ -> _text_  (only single asterisk/underscore)
    - Strikethrough: ~~text~~ -> ~text~
    - Links: [label](url) -> <url|label>
    - Images: ![alt](url) -> stripped (text-only mode)
    - ATX headers: # / ## / ### ... -> *text* (bold)
    - Fenced code blocks: preserved as-is (Slack supports triple backticks)
    - Inline code: preserved as-is
    - Unordered list bullets: - / * / + -> •
    - Special chars: &, <, > escaped for Slack outside of code spans
    """
    stash: list[str] = []

    def _stash(m: re.Match) -> str:
        stash.append(m.group(0))
        return f"\x00STASH{len(stash) - 1}\x00"

    # Stash fenced code blocks first, then inline code spans
    text = re.sub(r"```[\s\S]*?```", _stash, text)
    text = re.sub(r"`[^`\n]+`", _stash, text)

    # Escape Slack control characters in plain text portions
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")

    # Strip image markdown (no images in text-only mode)
    text = re.sub(r"!\[.*?\]\(.*?\)", "", text)

    # Convert markdown links [label](url) -> <url|label>
    # The URL portion must use literal characters, so unescape any entities
    # that the HTML-escape step above may have introduced into the URL.
    def _link_sub(m: re.Match) -> str:
        label = m.group(1)
        url = m.group(2).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        return f"<{url}|{label}>"

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_sub, text)

    # Convert strikethrough ~~text~~ -> ~text~
    text = re.sub(r"~~(.+?)~~", r"~\1~", text)

    # Convert ATX headers (# to ######) to bold text.
    # Strip any inner **bold** / __bold__ markers so that "## **Heading**" does
    # not produce nested asterisks. Stash the result so the italic regex below
    # cannot re-match the wrapping * as italic.
    def _header_sub(m: re.Match) -> str:
        inner = m.group(1)
        inner = re.sub(r"\*\*([^\n]+?)\*\*", r"\1", inner)
        inner = re.sub(r"__([^\n]+?)__", r"\1", inner)
        result = f"*{inner}*"
        stash.append(result)
        return f"\x00STASH{len(stash) - 1}\x00"

    text = re.sub(r"^#{1,6}\s+(.+)$", _header_sub, text, flags=re.MULTILINE)

    # Convert bold **text** or __text__ -> *text* and stash immediately so the
    # italic regex below cannot re-match the resulting single-asterisk span.
    def _bold_sub(m: re.Match) -> str:
        result = f"*{m.group(1)}*"
        stash.append(result)
        return f"\x00STASH{len(stash) - 1}\x00"

    text = re.sub(r"\*\*([^\n]+?)\*\*", _bold_sub, text)
    text = re.sub(r"__([^\n]+?)__", _bold_sub, text)

    # Convert italic *text* or _text_ -> _text_
    # Bold spans are already stashed, so only genuine single-asterisk italics remain.
    text = re.sub(r"(?<!\*)\*(?!\*)([^\n]+?)(?<!\*)\*(?!\*)", r"_\1_", text)

    # Convert unordered list bullets (-, *, +) to bullet character
    text = re.sub(r"^[ \t]*[-*+][ \t]+", "• ", text, flags=re.MULTILINE)

    # Restore stashed items in reverse order so outer entries (higher indices,
    # created later by _bold_sub/_header_sub) are expanded first, revealing any
    # inner stash markers they contain before those lower indices are processed.
    for i in range(len(stash) - 1, -1, -1):
        text = text.replace(f"\x00STASH{i}\x00", stash[i])

    return text.strip()


def truncate_for_slack(text: str, limit: int = _SLACK_SECTION_TEXT_LIMIT) -> str:
    """Truncate text to fit within Slack's markdown block text limit (12000 chars).

    If truncation is needed, cuts at the last newline before the limit
    (reserving room for the suffix) and appends a note directing the user
    to the OmniAgent portal for the full response.
    """
    if len(text) <= limit:
        return text

    content_limit = limit - len(_TRUNCATION_SUFFIX)
    truncated = text[:content_limit]
    last_newline = truncated.rfind("\n")
    if last_newline > content_limit // 2:
        truncated = truncated[:last_newline]

    return truncated + _TRUNCATION_SUFFIX


_TASK_CARD_THINKING = {
    "type": "task_card",
    "task_id": "ap_response_1",
    "title": "Thinking",
    "status": "in_progress",
}

_TASK_CARD_COMPLETE = {
    "type": "task_card",
    "task_id": "ap_response_1",
    "title": "Completed",
    "status": "complete",
}


def extract_tool_calls(events: list) -> list[dict]:
    """Parse event list into a list of {"name": str, "args": dict} dicts.

    Accepts either StreamEvent objects (non-streaming path) or plain dicts
    (streaming path where tool calls are already extracted).
    """
    if events and isinstance(events[0], dict):
        return events  # Already extracted by the streaming path

    tools = []
    for event in events:
        if event.type == "tool_call":
            parts = event.raw_event.get("content", {}).get("parts", [])
            if parts:
                fc = parts[0].get("function_call", {})
                tools.append({"name": fc.get("name", "unknown"), "args": fc.get("args", {})})
    return tools


def update_tool_items_from_event_dict(event: dict, tool_items: list[dict]) -> None:
    """Append a tool_call entry or attach a result to an existing entry.

    Operates on a parsed event dict (same shape as ADK NDJSON lines and
    StreamEvent.raw_event). Mutates tool_items in place.
    """
    event_type = event.get("type")
    if event_type == "tool_call":
        parts = event.get("content", {}).get("parts", [])
        if parts and "function_call" in parts[0]:
            fc = parts[0]["function_call"]
            tool_items.append({"name": fc.get("name", "unknown"), "args": fc.get("args", {}), "result": None})
    elif event_type == "tool_response":
        parts = event.get("content", {}).get("parts", [])
        if parts and "function_response" in parts[0]:
            fr = parts[0]["function_response"]
            name = fr.get("name", "")
            result = str(fr.get("response", {}).get("result", "")).strip()
            for item in reversed(tool_items):
                if item.get("name") == name and item.get("result") is None:
                    item["result"] = result
                    break


def build_thinking_blocks() -> list[dict]:
    """Block Kit blocks for the in-progress thinking placeholder."""
    return [_TASK_CARD_THINKING]


def _tool_section(tc: dict) -> dict:
    """Build a rich_text_section for one tool item (name + args + optional result)."""
    name = tc.get("name", "unknown")
    args = tc.get("args") or {}
    result = tc.get("result")

    elements: list[dict] = [{"type": "text", "text": name, "style": {"bold": True}}]

    # Show the first non-empty arg value as the call argument
    arg_display = ""
    for v in args.values():
        s = str(v).strip()
        if s:
            arg_display = f'("{s[:50]}{"..." if len(s) > 50 else ""}")'
            break
    if arg_display:
        elements.append({"type": "text", "text": arg_display})

    # Show a truncated result if available
    if result:
        snippet = result[:120] + ("..." if len(result) > 120 else "")
        elements.append({"type": "text", "text": f" → {snippet}"})

    return {"type": "rich_text_section", "elements": elements}


_PLANNING_TEXT_LIMIT = 2000


def _tool_list_output(tool_calls: list[dict], planning_text: str = "") -> dict:
    """Build a rich_text output block listing all tool calls, optionally preceded by planning text."""
    elements: list[dict] = []
    if planning_text:
        # Truncate to avoid blowing the task-card block payload limit.
        safe_planning = planning_text[:_PLANNING_TEXT_LIMIT]
        elements.append({
            "type": "rich_text_section",
            "elements": [{"type": "text", "text": safe_planning}],
        })
    if tool_calls:
        elements.append({
            "type": "rich_text_list",
            "style": "bullet",
            "elements": [_tool_section(tc) for tc in tool_calls],
        })
    return {"type": "rich_text", "elements": elements}


def build_progress_blocks(tool_calls: list[dict], planning_text: str = "") -> list[dict]:
    """Task card showing in-progress state with tool names accumulated so far.

    Tool calls are placed in ``output`` so the card content is visible
    (expanded) while the agent is still working.
    """
    task_card = {**_TASK_CARD_THINKING, "output": _tool_list_output(tool_calls, planning_text)}
    return [task_card]


# Slack allows at most 50 top-level blocks per ``chat.postMessage``; a single
# large ``markdown`` block can also fail validation when rendered. Split body
# across smaller markdown blocks and across multiple messages when needed.
SLACK_MAX_TOP_LEVEL_BLOCKS_PER_MESSAGE = 49
SLACK_MIRROR_MARKDOWN_CHUNK_CHARS = 4000

# 1 slot reserved for the task card; remaining 48 are for markdown blocks.
# When truncating: 47 content + 1 footer = 48 — the footer fits within the budget, not in addition to it.
_SLACK_MENTION_MAX_MARKDOWN_BLOCKS = SLACK_MAX_TOP_LEVEL_BLOCKS_PER_MESSAGE - 1  # = 48
_SLACK_MENTION_TRUNCATED_CONTENT_BLOCKS = _SLACK_MENTION_MAX_MARKDOWN_BLOCKS - 1  # = 47


def split_text_into_slack_markdown_chunks(
    text: str,
    max_chars: int = SLACK_MIRROR_MARKDOWN_CHUNK_CHARS,
) -> list[str]:
    """Split markdown for multiple Slack ``markdown`` blocks, preferring paragraph/newline breaks."""
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            window = text[start:end]
            cut: int | None = None
            for sep in ("\n\n", "\n", " "):
                br = window.rfind(sep)
                if br >= max_chars // 2:
                    cut = br + len(sep)
                    break
            if cut is not None:
                end = start + cut
        chunks.append(text[start:end])
        start = end
    return chunks


def build_web_mirror_response_blocks(
    reply_text: str, tool_calls: list[dict] | None = None
) -> list[dict]:
    """Task card plus one or more ``markdown`` blocks for web → Slack mirroring.

    Long answers are split so each ``chat.postMessage`` stays within Slack's
    block count and avoids ``invalid_blocks`` from oversized markdown payloads.
    Pass ``tool_calls`` to populate the collapsible details section on the Plan
    block; omit or pass ``None`` / ``[]`` to suppress it (bare Completed badge).
    """
    pieces = split_text_into_slack_markdown_chunks(reply_text)
    if not pieces:
        pieces = [""]
    task_card = (
        {**_TASK_CARD_COMPLETE, "details": _tool_list_output(tool_calls)}
        if tool_calls
        else _TASK_CARD_COMPLETE
    )
    blocks: list[dict] = [task_card]
    blocks.extend({"type": "markdown", "text": p} for p in pieces)
    return blocks


def build_slack_mention_response_blocks(
    reply_text: str,
    tool_calls: list[dict] | None = None,
    planning_text: str = "",
    *,
    omniagent_url: str | None = None,
    omniagent_tile_name: str = "",
) -> list[dict]:
    """Block Kit blocks for a completed app-mention response.

    Splits reply_text into 4000-char chunks. If chunk count fits within the
    block budget (≤ 48), emits task_card + all chunks. If over budget (> 48),
    keeps 47 content chunks and appends a truncation footer block with a OmniAgent
    link when available.
    1 task + 47 content + 1 footer = 49 ≤ SLACK_MAX_TOP_LEVEL_BLOCKS_PER_MESSAGE.
    """
    pieces = split_text_into_slack_markdown_chunks(reply_text)
    if not pieces:
        pieces = [""]

    if tool_calls:
        task_card = {**_TASK_CARD_COMPLETE, "details": _tool_list_output(tool_calls, planning_text)}
    else:
        task_card = _TASK_CARD_COMPLETE

    blocks: list[dict] = [task_card]

    if len(pieces) <= _SLACK_MENTION_MAX_MARKDOWN_BLOCKS:
        blocks.extend({"type": "markdown", "text": p} for p in pieces)
    else:
        # 1 task + _SLACK_MENTION_TRUNCATED_CONTENT_BLOCKS content + 1 footer = 49 ≤ SLACK_MAX_TOP_LEVEL_BLOCKS_PER_MESSAGE
        for p in pieces[:_SLACK_MENTION_TRUNCATED_CONTENT_BLOCKS]:
            blocks.append({"type": "markdown", "text": p})
        if omniagent_url:
            footer_text = f"_(Truncated.)_ <{omniagent_url}|View full answer on OmniAgent - {omniagent_tile_name}>"
        else:
            footer_text = _TRUNCATION_SUFFIX.strip()
        blocks.append({"type": "markdown", "text": footer_text})

    return blocks


def chunk_blocks_for_slack_messages(
    blocks: list[dict],
    max_blocks: int = SLACK_MAX_TOP_LEVEL_BLOCKS_PER_MESSAGE,
) -> list[list[dict]]:
    """Partition *blocks* into batches with at most *max_blocks* items each."""
    if not blocks:
        return []
    return [blocks[i : i + max_blocks] for i in range(0, len(blocks), max_blocks)]


def build_home_view(recent_queries: list[str] | None = None) -> dict:
    """Build the App Home tab Block Kit view."""
    blocks: list[dict] = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": ":wave: *Welcome to Analytics Portal Bot!*\nI'm here to help you query data and generate insights from EnterpriseData, Hubble, and Midas — 24/7.",
            },
        },
        {"type": "divider"},
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*How to use me*\n• Mention me in any channel: `@AnalyticsBot your question`\n• I'll query the right data sources and reply in the thread\n• Each thread maintains its own conversation context",
            },
        },
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": ":mag: Recent Queries", "emoji": True},
                    "action_id": "home_refresh",
                    "style": "primary",
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": ":bulb: Example Prompts", "emoji": True},
                    "action_id": "home_examples",
                },
            ],
        },
        {"type": "divider"},
    ]

    if recent_queries:
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": "*Your recent queries*"},
            }
        )
        for query in recent_queries[:5]:
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f":speech_balloon: {query}"},
                }
            )
    else:
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": ":sparkles: *You don't have any recent queries yet.*\nMention me in a channel to get started!",
                },
            }
        )

    return {"type": "home", "blocks": blocks}


def build_examples_view() -> dict:
    """Build the App Home tab view showing example prompts."""
    blocks: list[dict] = [
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": "*:bulb: Example Prompts*\nTry asking me one of these:"},
        },
        {"type": "divider"},
    ]
    examples = [
        ("EnterpriseData", "What were the top 10 cities by GMV last week?"),
        ("Hubble", "Show me the funnel drop-off rates for ServiceFood checkout yesterday"),
        ("Midas", "What is the P99 latency for the order service over the past 7 days?"),
        ("General", "Compare PremiumRide and ServiceBike completed orders month over month"),
        ("General", "Which merchant category had the highest refund rate last quarter?"),
    ]
    for source, prompt in examples:
        blocks.append(
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*[{source}]* _{prompt}_"},
            }
        )

    blocks += [
        {"type": "divider"},
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": ":arrow_left: Back to Home", "emoji": True},
                    "action_id": "home_refresh",
                }
            ],
        },
    ]
    return {"type": "home", "blocks": blocks}
