from __future__ import annotations

import re


def sanitize_content_for_examples(text: str) -> str:
    if not text:
        return text

    text = re.sub(r"\\u[0-9a-fA-F]{3,4}", "", text)
    text = re.sub(r"\s+[0-9a-fA-F]{3,4}\s+", " ", text)
    text = re.sub(r"\b[0-9a-fA-F]{3,4}\b(?=\s|$)", "", text)
    text = re.sub(r"\s+", " ", text)
    text = "".join(char for char in text if char.isprintable() or char in ["\n", "\t"])

    return text.strip()
