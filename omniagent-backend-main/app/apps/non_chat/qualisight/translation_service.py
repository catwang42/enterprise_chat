"""
QualiSight translation service.

Translates free-text feedback into English using EnterpriseGPT with graceful fallback.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from llm_kit.langchain.model import ChatEnterpriseGPT

from app.core.config import app_config, logger


class QualiSightTranslationService:
    """LLM-backed translation utility with safe fallbacks."""

    def __init__(self) -> None:
        self._enabled = bool(app_config.enterprisegpt_api_key)
        self._single_chain = None
        self._batch_chain = None

        if not self._enabled:
            logger.warning("QualiSight translation disabled: missing ENTERPRISEGPT API key")
            return

        try:
            llm = ChatEnterpriseGPT.with_unified_api(
                enterprisegpt_env=app_config.environment,
                api_key=app_config.enterprisegpt_api_key,
                model_name="openai/gpt-5.4-mini",
            )
            single_prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        "You are an expert translator. Translate the provided text into fluent English. "
                        "IMPORTANT: The text may contain multiple parts with prefixes like [FORM🎫], [MEX_CHAT🏪], [SUPPORT_CHAT💭], etc. "
                        "You MUST translate ALL parts completely and preserve ALL prefixes exactly as they appear. "
                        "If text is already English or unclear, return unchanged. "
                        "Output only the translated text with all original prefixes preserved.",
                    ),
                    ("user", "Translate this text to English: {text}"),
                ]
            )
            batch_prompt = ChatPromptTemplate.from_messages(
                [
                    (
                        "system",
                        "You are an expert translator. You will receive numbered texts. "
                        "IMPORTANT: Each text may contain multiple parts with prefixes like [FORM🎫], [MEX_CHAT🏪], [SUPPORT_CHAT💭], etc. "
                        "You MUST translate ALL parts completely and preserve ALL prefixes exactly as they appear. "
                        "Translate each text into fluent English and reply in the exact numbered format: "
                        "1. ...\\n2. ...\\n3. ...",
                    ),
                    ("user", "Translate these texts to English:\\n{texts}"),
                ]
            )
            self._single_chain = single_prompt | llm
            self._batch_chain = batch_prompt | llm
        except Exception as exc:  # noqa: BLE001
            logger.warning("QualiSight translation service init failed: %s", exc)
            self._enabled = False

    def _looks_like_english(self, text: str) -> bool:
        if not text.strip():
            return True
        lower = text.lower().strip()

        # Any non-ASCII char is a strong signal the text may not be fully English.
        # This catches mixed-script content across many languages (not only CJK/Thai).
        if any(ord(char) > 127 for char in lower):
            return False

        tokens = re.findall(r"[a-z]+(?:'[a-z]+)?", lower)
        if not tokens:
            return False

        # Common English function words; ratio is more robust than raw count
        # for long/mixed chat payloads.
        english_words = {
            "a",
            "an",
            "and",
            "are",
            "as",
            "at",
            "be",
            "but",
            "by",
            "do",
            "for",
            "from",
            "had",
            "has",
            "have",
            "he",
            "her",
            "his",
            "i",
            "if",
            "in",
            "is",
            "it",
            "its",
            "me",
            "my",
            "not",
            "of",
            "on",
            "or",
            "our",
            "she",
            "so",
            "that",
            "the",
            "their",
            "them",
            "they",
            "this",
            "to",
            "was",
            "we",
            "were",
            "what",
            "when",
            "where",
            "which",
            "who",
            "why",
            "will",
            "with",
            "you",
            "your",
        }
        matches = sum(1 for token in tokens if token in english_words)
        match_ratio = matches / len(tokens)

        # Require both enough evidence and a decent ratio to classify as English.
        return matches >= 3 and match_ratio >= 0.45

    def _extract_text(self, response: Any) -> str:
        if hasattr(response, "content"):
            return str(response.content).strip()
        return str(response).strip()

    def _parse_batch_response(self, content: str, expected: int) -> list[str]:
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        parsed: list[str] = []
        for line in lines:
            match = re.match(r"^\d+\.\s*(.*)$", line)
            if match:
                parsed.append(match.group(1).strip())
        if len(parsed) == expected:
            return parsed
        return []

    def translate_single(self, text: str) -> str:
        if not text:
            return text
        if self._looks_like_english(text):
            return text
        if not self._enabled or self._single_chain is None:
            return text
        try:
            response = self._single_chain.invoke({"text": text})
            translated = self._extract_text(response)
            return translated or text
        except Exception as exc:  # noqa: BLE001
            logger.warning("Single translation failed; using original text: %s", exc)
            return text

    def _translate_chunk(self, texts: list[str], original_indices: list[int], results: list[str]) -> None:
        """Translate a single chunk of texts and write results in-place."""
        numbered = "\n".join([f"{i + 1}. {text}" for i, text in enumerate(texts)])
        try:
            response = self._batch_chain.invoke({"texts": numbered})
            parsed = self._parse_batch_response(self._extract_text(response), len(texts))
            if not parsed:
                raise ValueError("Unable to parse numbered translation response")
            for pos, original_index in enumerate(original_indices):
                results[original_index] = parsed[pos] or texts[pos]
        except Exception as exc:  # noqa: BLE001
            logger.warning("Chunk translation failed; using per-item fallback for chunk: %s", exc)
            for pos, original_index in enumerate(original_indices):
                results[original_index] = self.translate_single(texts[pos])

    def translate_batch(self, messages: list[str], chunk_size: int = 20) -> list[str]:
        if not messages:
            return []

        if not self._enabled or self._batch_chain is None:
            return [self.translate_single(message) for message in messages]

        normalized = [message or "" for message in messages]
        to_translate_idx = [i for i, message in enumerate(normalized) if message and not self._looks_like_english(message)]
        results = normalized[:]
        if not to_translate_idx:
            return results

        for chunk_start in range(0, len(to_translate_idx), chunk_size):
            chunk_indices = to_translate_idx[chunk_start : chunk_start + chunk_size]
            chunk_texts = [normalized[i] for i in chunk_indices]
            self._translate_chunk(chunk_texts, chunk_indices, results)

        return results


qualisight_translation_service = QualiSightTranslationService()
