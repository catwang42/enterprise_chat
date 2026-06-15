from __future__ import annotations

import json
import re
from pathlib import Path


def _get_approved_emoji_set(resources_dir: Path) -> set[str]:
    try:
        emoji_file = resources_dir / "internal" / "approved_emojis.json"
        if not emoji_file.exists():
            return set()
        with open(emoji_file, encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("emojis", []))
    except Exception:
        return set()


def _replace_unapproved_emojis(text: str, approved_emojis: set[str]) -> str:
    if not text or not approved_emojis:
        return text
    fallback_emojis = ["☺️", "💚", "🔥", "🎉", "🎊"]
    fallback_index = 0
    emoji_pattern = re.compile(
        "["
        "\U0001F600-\U0001F64F"
        "\U0001F300-\U0001F5FF"
        "\U0001F680-\U0001F6FF"
        "\U0001F1E0-\U0001F1FF"
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "\U0001F900-\U0001F9FF"
        "\U0001FA00-\U0001FAFF"
        "\U00002600-\U000026FF"
        "\U00002700-\U000027BF"
        "]",
        flags=re.UNICODE,
    )

    def replace_emoji(match):
        nonlocal fallback_index
        emoji = match.group(0)
        normalized = emoji.replace("\ufe0f", "").replace("\ufe00", "")
        if emoji in approved_emojis or normalized in approved_emojis:
            return emoji
        replacement = fallback_emojis[fallback_index % len(fallback_emojis)]
        fallback_index += 1
        return replacement

    return emoji_pattern.sub(replace_emoji, text)


def clean_push_content(text: str, resources_dir: Path | None = None) -> str:
    if not text:
        return text
    text = text.replace("\\'", "'")
    text = text.replace('"', "").replace("[", "").replace("]", "")
    text = text.replace("```", "")
    text = text.replace("\\n", " ").replace("\\t", " ")

    if resources_dir:
        approved_emojis = _get_approved_emoji_set(resources_dir)
        if approved_emojis:
            text = _replace_unapproved_emojis(text, approved_emojis)

    text = text.strip()
    if text:
        text = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
    return text
