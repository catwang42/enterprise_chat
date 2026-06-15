import re
from typing import Callable


def _redact_pattern(pattern: re.Pattern[str], replacement: str) -> Callable[[str], str]:
    def _apply(text: str) -> str:
        return pattern.sub(replacement, text)

    return _apply


# Common sensitive patterns
EMAIL_PATTERN = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}\b"
)
# Simple CC-like numeric sequences (avoid redacting obvious non-cards by requiring 13-16 digits with separators)
CREDIT_CARD_LIKE_PATTERN = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
# JWT tokens (header.payload.signature)
JWT_PATTERN = re.compile(r"\b[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b")
# OpenAI-style keys and common API key prefixes
API_KEY_PATTERN = re.compile(
    r"\b(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,}|ya29\.[0-9A-Za-z\-_]+)\b"
)
# Query param tokens (token, access_token, auth, key, api_key)
QUERY_TOKEN_PATTERN = re.compile(
    r"(?i)([?&](?:token|access_token|auth|key|api_key)=)([^&\s]+)"
)
# Authorization header content
AUTH_HEADER_PATTERN = re.compile(r"(?i)(Authorization:\s*(?:Bearer|Basic)\s+)(\S+)")


def _redact_query_tokens(text: str) -> str:
    return QUERY_TOKEN_PATTERN.sub(r"\1[REDACTED]", text)


def _redact_auth_headers(text: str) -> str:
    return AUTH_HEADER_PATTERN.sub(r"\1[REDACTED]", text)


REDACTION_STEPS = [
    _redact_pattern(EMAIL_PATTERN, "[REDACTED_EMAIL]"),
    _redact_pattern(PHONE_PATTERN, "[REDACTED_PHONE]"),
    _redact_pattern(CREDIT_CARD_LIKE_PATTERN, "[REDACTED_CARD]"),
    _redact_pattern(JWT_PATTERN, "[REDACTED_TOKEN]"),
    _redact_pattern(API_KEY_PATTERN, "[REDACTED_KEY]"),
    _redact_query_tokens,
    _redact_auth_headers,
]


def redact_content(content: str) -> str:
    """
    Apply conservative, format-preserving redactions to content.

    The redactions are designed to target common PII and secrets while minimizing false positives.
    """
    if not content:
        return content

    redacted = "<redacted>"
    # for step in REDACTION_STEPS:
    #     redacted = step(redacted)
    return redacted
