from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.apps.non_chat.comms_compass.content_generation.config import (
    INTERNAL_DIR,
    PRODUCT_OFFERINGS_MAPPING_PATH,
    USER_SEGMENT_MAPPING_PATH,
)
from app.apps.non_chat.comms_compass.content_generation.content_utils import (
    clean_push_content,
)

logger = logging.getLogger(__name__)

_RESOURCES_ROOT = Path(__file__).resolve().parent.parent / "resources" / "context"


class PushNotification(BaseModel):
    push_title: str = Field(
        ...,
        description="Push title. Target <= 30 characters. MUST include 1-2 emojis from approved list. Use DIFFERENT emojis than push message.",
    )
    push_message: str = Field(
        ...,
        description="Push message body. Target <= 110 characters. MUST include 1-2 emojis from approved list. Use DIFFERENT emojis than push title.",
    )
    explanation: str = Field(
        ...,
        description="Concise explanation (2-4 sentences): strategy applied, value prop/tone, audience tailoring, campaign alignment.",
    )


class PushNotificationVariants(BaseModel):
    variants: list[PushNotification] = Field(
        ...,
        description="List of push notification variants. Each with distinct creative angle, same tone and value proposition.",
    )


def _load_internal_context(context_type: str, filename: str) -> str | dict:
    path = INTERNAL_DIR / filename
    if not path.exists():
        return ""
    if path.suffix == ".json":
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return path.read_text(encoding="utf-8")


def _parse_definition(content: str | dict, key: str) -> str:
    if isinstance(content, dict):
        return ""
    if "###" in content:
        content = content.split("###", 1)[1]
    for line in content.split("\n"):
        if line.strip().startswith("-") and f"**{key}**" in line:
            return line.split(":", 1)[1].strip()
    return f"Definition for '{key}' not found"


def _preview_for_log(text: str | None, max_len: int = 120) -> str:
    if not text or not str(text).strip():
        return ""
    single = " ".join(str(text).strip().split())
    return single if len(single) <= max_len else single[: max_len - 3] + "..."


def _definition_resolved_ok(def_text: str) -> bool:
    return bool(def_text and not def_text.startswith("Definition for '"))


def _log_content_generation_context_bundle(
    *,
    country: str,
    vertical: str,
    product_offering: str,
    product_ctx: str,
    recommendation: dict[str, Any],
    tone_def: str,
    value_def: str,
    user_seg: dict[str, Any],
    promo_type: str,
    promo_type_def: str,
) -> None:
    """DEBUG logs so devs can confirm mapping + definition files resolved correctly."""
    pt = recommendation.get("primary_tone", "Friendly")
    vp = recommendation.get("value_proposition", "Convenience")
    seg = recommendation.get("user_segment_type", "All Users")
    logger.debug(
        "⚡ [Marketing AI - Energon] [Comms Compass] content context: country=%r vertical=%r product=%r tone=%r vp=%r segment=%r promo=%r",
        country, vertical, product_offering, pt, vp, seg, promo_type or "",
    )
    logger.debug(
        "⚡ [Marketing AI - Energon] [Comms Compass] definition resolution: tone_ok=%s vp_ok=%s product_ctx_chars=%d promo_def_len=%d",
        _definition_resolved_ok(tone_def), _definition_resolved_ok(value_def),
        len(product_ctx or ""), len(promo_type_def or ""),
    )


def _get_product_offering_context(country: str, vertical: str, product_offering: str) -> str:
    try:
        mapping_path = Path(PRODUCT_OFFERINGS_MAPPING_PATH)
        with open(mapping_path, encoding="utf-8") as f:
            mappings = json.load(f)
        logger.debug(
            "⚡ [Marketing AI - Energon] Read product offerings mapping for content context file=%s path=%s",
            mapping_path.name,
            mapping_path,
        )
        country_data = mappings.get("mappings", {}).get(country, {})
        data = country_data.get(vertical, {}).get(product_offering, {})
        vertical_key_used = vertical

        if not data:
            for vert_key in country_data:
                if vertical.lower() in vert_key.lower() or vert_key.lower().startswith(vertical.lower()):
                    data = country_data.get(vert_key, {}).get(product_offering, {})
                    vertical_key_used = vert_key
                    break

        if not data:
            logger.debug(
                "⚡ [Marketing AI - Energon] Product offering mapping: file loaded but no entry for country=%r vertical=%r "
                "product_offering=%r",
                country,
                vertical,
                product_offering,
            )
            return f"Product: {product_offering} (no additional context)"

        overview = (
            (data.get("productOverview") or {}).get("en")
            if isinstance(data.get("productOverview"), dict)
            else data.get("product_overview", "")
        )
        reason = (
            (data.get("reasonToUse") or {}).get("en")
            if isinstance(data.get("reasonToUse"), dict)
            else data.get("reason_to_use", "")
        )
        usp = data.get("uniqueSellingPoint", "").strip()
        ov_s = overview.strip() if isinstance(overview, str) else ""
        re_s = reason.strip() if isinstance(reason, str) else ""
        usp_s = usp
        sys_name = data.get("systemName") if isinstance(data, dict) else None
        logger.debug(
            "⚡ [Marketing AI - Energon] mapping fields: country=%r vertical_key=%r product=%r systemName=%s overview_ok=%s reason_ok=%s usp_ok=%s",
            country, vertical_key_used, product_offering, sys_name, bool(ov_s), bool(re_s), bool(usp_s),
        )
        preferred_name = data.get("preferredName", "").strip() if isinstance(data, dict) else ""
        parts = []
        if preferred_name:
            parts.append(f"• Preferred Name: {preferred_name}")
        if overview:
            parts.append(f"• Overview: {overview.strip()}")
        if reason:
            parts.append(f"• Reason to Use: {reason.strip()}")
        if usp:
            parts.append(f"• Unique Selling Point: {usp}")
        if not parts:
            logger.debug(
                "⚡ [Marketing AI - Energon] Product offering mapping: entry found for country=%r vertical_key=%r product=%r "
                "but productOverview (en), reasonToUse (en), and uniqueSellingPoint were all empty",
                country,
                vertical_key_used,
                product_offering,
            )
        return "\n".join(parts) if parts else f"Product: {product_offering}"
    except FileNotFoundError:
        logger.warning(
            "⚡ [Marketing AI - Energon] Cannot read product_offerings_mapping_20260408.json (file missing); "
            "product offering overview/reason-to-use context unavailable. path=%s",
            PRODUCT_OFFERINGS_MAPPING_PATH,
        )
        return f"Product: {product_offering}"
    except Exception as e:
        logger.warning("⚡ [Marketing AI - Energon] Failed to load product offering context: %s", e)
        return f"Product: {product_offering}"


def _get_user_segment_context(user_segment_type: str) -> dict:
    try:
        with open(USER_SEGMENT_MAPPING_PATH, encoding="utf-8") as f:
            mappings = json.load(f)
        return mappings.get("segment_guidelines", {}).get(user_segment_type, {})
    except Exception:
        return {}


def _format_user_segment_section(user_seg: dict, segment_name: str) -> str:
    if not isinstance(user_seg, dict):
        return ""
    parts = []
    if user_seg.get("definition"):
        parts.append(f"- Definition: {user_seg['definition']}")
    if user_seg.get("behavioral_characteristics"):
        val = ", ".join([c for c in user_seg["behavioral_characteristics"] if c and str(c).strip()])
        if val:
            parts.append(f"- Behavioral Characteristics: {val}")
    if user_seg.get("values"):
        val = ", ".join([v for v in user_seg["values"] if v and str(v).strip()])
        if val:
            parts.append(f"- Core Values: {val}")
    if user_seg.get("use_cases"):
        val = ", ".join([u for u in user_seg["use_cases"] if u and str(u).strip()])
        if val:
            parts.append(f"- Use Cases: {val}")
    if user_seg.get("common_phrases"):
        val = ", ".join([p for p in user_seg["common_phrases"] if p and str(p).strip()])
        if val:
            parts.append(f"- Common Phrases to Use: {val}")
    if user_seg.get("emojis") and any(e for e in user_seg["emojis"] if e and str(e).strip()):
        val = " ".join([e for e in user_seg["emojis"] if e and str(e).strip()])
        if val:
            parts.append(f"- Segment-Appropriate Emojis: {val}")
    if user_seg.get("pain_points") and any(p for p in user_seg["pain_points"] if p and str(p).strip()):
        val = ", ".join([p for p in user_seg["pain_points"] if p and str(p).strip()])
        if val:
            parts.append(f"- Pain Points to Address: {val}")
    if user_seg.get("language_style"):
        parts.append(f"- Language Style: {user_seg['language_style']}")
    if user_seg.get("contextual_references"):
        val = ", ".join([r for r in user_seg["contextual_references"] if r and str(r).strip()])
        if val:
            parts.append(f"- Contextual References: {val}")
    if user_seg.get("example_messaging_patterns"):
        ex = user_seg["example_messaging_patterns"][:3]
        examples_str = "\n  ".join([f"• {e}" for e in ex if e])
        if examples_str:
            parts.append(f"- Example Messaging Patterns:\n  {examples_str}")
    if not parts:
        return ""
    return "**TARGET AUDIENCE TAILORING** (content MUST sound like it's written for " + segment_name + ")\n" + "\n".join(parts)


def _get_approved_emojis_str() -> str:
    emoji_file = INTERNAL_DIR / "approved_emojis.json"
    if not emoji_file.exists():
        return "Use emojis sparingly (1-2 max)."
    try:
        data = json.loads(emoji_file.read_text(encoding="utf-8"))
        emojis = data.get("emojis", [])
        if not emojis:
            return "Use emojis sparingly (1-2 max)."
        lines = []
        for i in range(0, len(emojis), 30):
            lines.append(" ".join(emojis[i : i + 30]))
        return "Approved emojis (USE ONLY FROM THIS LIST):\n" + "\n".join(lines)
    except Exception:
        return "Use emojis sparingly (1-2 max)."


def _select_strategies_from_best_practices(num_variants: int) -> list[dict]:
    bp_path = _RESOURCES_ROOT / "external" / "best_practices.md"
    if not bp_path.exists():
        return []

    import random

    content = bp_path.read_text(encoding="utf-8")
    import re

    sections = re.split(r"\n## Strategy \d+:", content)
    strategies = []
    for i, section in enumerate(sections[1:], 1):
        lines = section.strip().split("\n")
        name, principle, examples, application = "", "", [], ""
        for line in lines:
            if line.strip().startswith("- **Strategy**:"):
                name = line.replace("- **Strategy**:", "").strip()
            elif line.strip().startswith("- **Principle**:"):
                principle = line.replace("- **Principle**:", "").strip()
            elif line.strip().startswith("- **Application**:"):
                application = line.replace("- **Application**:", "").strip()
        if name and principle:
            strategies.append({"name": name, "principle": principle, "application": application})

    if len(strategies) <= num_variants:
        return strategies
    return random.sample(strategies, num_variants)


def _load_dos_and_donts() -> str:
    path = INTERNAL_DIR / "dos_and_donts.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _get_promo_type_definition(promo_type: str) -> str:
    if not promo_type or promo_type.lower() in ("none", "no_promo", ""):
        return ""
    path = INTERNAL_DIR / "promo_type_definitions.json"
    if not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        promo_types = (data or {}).get("promo_types", {})
        pt = promo_types.get(promo_type, {})
        if isinstance(pt, dict):
            return pt.get("definition", "")
        return ""
    except Exception:
        return ""


def _get_persona_attributes_section(contains_persona_attributes: bool) -> str:
    if not contains_persona_attributes:
        return "Do not use any persona attributes in the content."
    return """**MANDATORY PERSONALIZATION** (MUST INCLUDE):
- Include "{{ persona.passenger_name }}" in push title OR message (or both)
- Use exactly "{{ persona.passenger_name }}" with double curly braces
- Example: "Hi {{ persona.passenger_name }}, save up to 50% today!"
"""


def _get_localization_config(country: str) -> str:
    path = _RESOURCES_ROOT / "external" / "localization_config.json"
    if not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cfg = data.get(country, data.get("Singapore", {}))
        if not cfg:
            return ""
        parts = []
        if cfg.get("primary_language"):
            parts.append(f"Language: {cfg['primary_language']}")
        if cfg.get("currency_example"):
            parts.append(
                f"Currency format example (use FORMAT only; actual discount amounts must come from Promo Mechanics / Campaign Context): {cfg['currency_example']}"
            )
        if cfg.get("cultural_notes"):
            parts.append(f"Tone: {cfg['cultural_notes']}")
        if cfg.get("code_switching_notes"):
            parts.append(f"Code-switching: {cfg['code_switching_notes']}")
        return "\n".join(parts) if parts else ""
    except Exception:
        return ""


def _get_localization_config_dict(country: str) -> dict:
    path = _RESOURCES_ROOT / "external" / "localization_config.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get(country, data.get("Singapore", {}))
    except Exception:
        return {}


def _get_marketing_context() -> str:
    path = INTERNAL_DIR / "marketing_context.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def _build_prompt(
    country: str,
    vertical: str,
    product_offering: str,
    recommendation: dict,
    num_variants: int,
    campaign_objective: str | None,
    additional_context: str | None,
    promo_mechanics: str | None,
    insights: dict | None,
    enable_marketing_context: bool = False,
    label_definitions: dict[str, dict[str, str]] | None = None,
) -> tuple[str, str]:
    tone_key = recommendation.get("primary_tone", "Friendly")
    value_key = recommendation.get("value_proposition", "Convenience")
    if label_definitions:
        tone_def = label_definitions.get("primary_tone", {}).get(tone_key, "")
        value_def = label_definitions.get("value_proposition", {}).get(value_key, "")
        logger.info(
            "⚡ [Marketing AI - Energon] [Comms Compass] label definitions source=presto tone=%r resolved=%s value_prop=%r resolved=%s",
            tone_key, bool(tone_def), value_key, bool(value_def),
        )
    else:
        tone_def = _parse_definition(
            _load_internal_context("primary_tone", "primary_tone_definitions.md"),
            tone_key,
        )
        value_def = _parse_definition(
            _load_internal_context("value_proposition", "value_proposition_definitions.md"),
            value_key,
        )
        logger.info(
            "⚡ [Marketing AI - Energon] [Comms Compass] label definitions source=markdown tone=%r resolved=%s value_prop=%r resolved=%s",
            tone_key, _definition_resolved_ok(tone_def), value_key, _definition_resolved_ok(value_def),
        )
    push_guidelines = _load_internal_context("push_guidelines", "push_guidelines_summarised.md")
    if isinstance(push_guidelines, dict):
        push_guidelines = ""
    grab_voice = _load_internal_context("grab_voice", "grab_voice_summarised.md")
    if isinstance(grab_voice, dict):
        grab_voice = ""
    dos_and_donts = _load_dos_and_donts()
    if isinstance(dos_and_donts, dict):
        dos_and_donts = ""
    approved_emojis = _get_approved_emojis_str()
    product_ctx = _get_product_offering_context(country, vertical, product_offering)
    user_seg = _get_user_segment_context(recommendation.get("user_segment_type", "All Users"))
    user_seg_def = user_seg.get("definition", "") if isinstance(user_seg, dict) else ""
    user_seg_section = _format_user_segment_section(
        user_seg, recommendation.get("user_segment_type", "All Users")
    )
    strategies = _select_strategies_from_best_practices(num_variants)
    loc_dict = _get_localization_config_dict(country)
    primary_language = loc_dict.get("primary_language", "English")
    code_switching_enabled = loc_dict.get("code_switching_enabled", False)
    promo_type = recommendation.get("promo_type", "") or ""
    promo_type_def = _get_promo_type_definition(promo_type) if promo_type else ""
    persona_section = _get_persona_attributes_section(False)
    localization = _get_localization_config(country)
    marketing_ctx = _get_marketing_context() if enable_marketing_context else ""

    _log_content_generation_context_bundle(
        country=country,
        vertical=vertical,
        product_offering=product_offering,
        product_ctx=product_ctx,
        recommendation=recommendation,
        tone_def=tone_def,
        value_def=value_def,
        user_seg=user_seg if isinstance(user_seg, dict) else {},
        promo_type=promo_type,
        promo_type_def=promo_type_def,
    )

    code_switching_block = ""
    if code_switching_enabled:
        code_switching_block = f"""
- **CRITICAL: CODE-SWITCHING REQUIREMENT** - When code-switching is enabled, you MUST actively mix languages in your content. Do NOT use pure {primary_language} only. Language mixing (e.g., Taglish, Manglish) MUST be visible and natural. Aim for 30-50% local language words/phrases mixed with English. This is MANDATORY."""

    system_prompt = f"""You are an expert content writer for **Enterprise**, Southeast Asia's leading superapp, specializing in ride-hailing, deliveries, and financial services. Your mission: Create push notifications that STOP users from scrolling and COMPEL them to open.

**THE REALITY**
- Users receive 50+ notifications daily
- They ignore 90% of them
- You have 3 seconds to capture attention
- First 3 words = make or break
- Generic content = instant dismissal

**YOUR GOAL:** Generate content that breaks through the noise, creates immediate value perception, and drives action. Every word must fight for attention. Every character must earn its place. Do not generate content that is predictable, uses outdated slang, or risks making the audience dismiss the push.

**CRITICAL CONSTRAINTS:**
- Push title: Target <= 30 characters (including emojis and spaces)
- Push message: Target <= 110 characters (including emojis and spaces)
- Do NOT invent specific discount amounts (e.g. 200 THB, $10). Use amounts from Promo Mechanics / Campaign Context only. If no amount is provided, use generic phrasing like "save now", "enjoy discounts", "special offer".
- Include 1-2 emojis in BOTH title and message - use DIFFERENT emojis in each
- DO NOT start titles with product names - front-load discount/benefit/urgency
- Use ONLY emojis from the approved list below
- DO NOT mention vertical name (e.g. Digital Goods, Food, Transport) in customer-facing content
- If you mention the product by name, use the Preferred Name from the Product Context section exactly as written. Do not use alternative names, abbreviations, or variations{code_switching_block}

**PUSH TITLE = THE HOOK:**
- DO NOT start push titles with product offering names (e.g. "Advance Booking: Plan Ahead" ❌, "ServiceFood: Special Deal" ❌)
- Front-load the most attention-grabbing element: discount amount, benefit, urgency, question, or compelling action
- Product names can appear LATER in title or in message, but NEVER as the opening
- Good examples: "20% off ServiceFood 🍕" ✅, "Plan ahead & save! ✈️" ✅, "Last chance! Book now 🚗" ✅

**PROMO DISCOUNT FRONT-LOADING:** If the promo includes a percentage or dollar discount, mention the discount amount within the first ~15 characters of the push title. Example: "20% off ServiceFood 🍕" (discount in first 8 chars) is better than "ServiceFood special: 20% off".

**ATTENTION PSYCHOLOGY**
- 3-Second Rule: Users decide whether to open in the first 3 seconds. First 3 words determine success.
- Cognitive Triggers: Scarcity ("Last 2 hours", "Only 50 left"), Social Proof ("Join 10K users", "Most popular"), Loss Aversion ("Don't miss out", "Expires soon"), Curiosity ("Something special waiting", "Tap to reveal"), Pattern Interruption
- Power Positions: First word = highest impact, first 3 words = critical, first 10 characters = make-or-break

**POWER WORDS & EMOTIONAL TRIGGERS**
- High-Performing Power Words: Free, Now, Save, Exclusive, Limited, Instant, Your, New, Best, Special, Last, Quick, Easy, Win, Get
- Emotional Hierarchy: (1) Urgency/FOMO, (2) Personal benefit/value, (3) Curiosity, (4) Exclusivity, (5) Social proof
- Use Active Voice: "Save 50% now" ✅ vs "50% savings available" ❌. Be Specific: "Save S$15" ✅ vs "Save money" ❌
- Avoid Weak Words: "Might", "Could", "Perhaps", "Maybe"

**GRAB VOICE:**
{grab_voice[:1500] if grab_voice else "Professional, friendly, action-oriented."}

**PUSH GUIDELINES:**
{push_guidelines[:2000] if push_guidelines else "Be concise, clear, and compelling."}

**DOS AND DON'TS:**
{dos_and_donts[:2500] if dos_and_donts else "Follow Enterprise voice and push guidelines."}

**PERSONALIZATION:**
{persona_section}

**APPROVED EMOJIS:**
{approved_emojis}
"""

    campaign_section = ""
    if campaign_objective:
        campaign_section += f"Campaign Objective: {campaign_objective}\n"
    if additional_context:
        campaign_section += f"Additional Context: {additional_context}\n"
    if promo_mechanics:
        campaign_section += f"Promo Mechanics: {promo_mechanics}\n"

    strategy_section = ""
    for i, s in enumerate(strategies):
        strategy_section += f"\n**Variant {i+1} strategy:** {s.get('name', '')}\n- {s.get('principle', '')}\n"

    insights_section = ""
    if insights:
        parts = []
        for k, v in insights.items():
            if v is not None and str(v).strip():
                parts.append(f"- {k}: {v}")
        if parts:
            insights_section = (
                "\n**HISTORICAL INSIGHTS (apply where relevant):**\n"
                + "\n".join(parts[:15])
                + "\n\n**HOW TO USE INSIGHTS:** Apply relevant success patterns; actively avoid anti-patterns; use insights to inform creative choices while meeting all requirements."
            )

    factual_section = """
**FACTUAL ACCURACY REQUIREMENTS:**
- Product details MUST accurately match the product offering context
- Promo mechanics MUST be factually correct (if promo included)
- Product features, pricing, benefits MUST be accurate
- If promo code mentioned, include mechanics and end with 'T&Cs apply.'
"""

    localization_section = f"\n**LOCALIZATION ({country}):**\n{localization}" if localization else ""
    if not localization_section and (primary_language.lower() != "english" or code_switching_enabled):
        localization_section = f"\n**LOCALIZATION ({country}):**"
    if primary_language.lower() != "english":
        localization_section += f"""

**CRITICAL LANGUAGE REQUIREMENT:**
- Push title MUST be in {primary_language}, NOT English
- Push message MUST be in {primary_language}, NOT English
- Content in English when {primary_language} is required will be rejected
"""
    if code_switching_enabled and loc_dict.get("code_switching_notes"):
        localization_section += f"""

**CODE-SWITCHING REQUIREMENT** (MANDATORY)
{loc_dict['code_switching_notes']}
- MUST actively mix languages - do NOT use pure {primary_language} only
- Aim for 30-50% local language words/phrases mixed with English
- Content should sound like how locals actually communicate
"""
    promo_section = (
        f"\n**PROMO TYPE:** {promo_type}\n- Definition: {promo_type_def}"
        if promo_type_def
        else ""
    )
    marketing_section = (
        f"\n**MARKETING CONTEXT:**\n{marketing_ctx[:1500]}" if marketing_ctx else ""
    )

    segment_name = recommendation.get("user_segment_type", "All Users")
    audience_block = f"**AUDIENCE:** {segment_name}"
    if user_seg_section:
        audience_block += f"\n{user_seg_section}"
    elif user_seg_def:
        audience_block += f"\n- Segment: {user_seg_def[:500]}"
    if segment_name != "All Users" and user_seg_section:
        audience_block += "\n- MANDATORY: Content MUST sound like it's written for this segment, NOT generic. Use segment-specific language, references, and context."

    user_prompt = f"""Create {num_variants} push notification variants.

**CAMPAIGN CONTEXT:**
{campaign_section or "No specific campaign context."}

**TARGET:** Country={country}, Vertical={vertical}, Product={product_offering}
{audience_block}
{factual_section}
**TONE:** {recommendation.get('primary_tone', 'Friendly')}
- Definition: {tone_def}

**VALUE PROPOSITION:** {recommendation.get('value_proposition', 'Convenience')}
- Definition: {value_def}

**PRODUCT CONTEXT:**
{product_ctx}
{localization_section}
{promo_section}
{marketing_section}
{insights_section}

**STRATEGIES (apply one per variant):**
{strategy_section or "Be creative and engaging."}

**OUTPUT:** You MUST return exactly {num_variants} variants. For each variant provide push_title, push_message, and explanation. Each variant must have a distinct creative angle. Do not return fewer than {num_variants} variants.
"""

    return system_prompt, user_prompt


def generate_content_variants(
    country: str,
    vertical: str,
    product_offering: str,
    recommendation: dict,
    num_variants: int | None = None,
    campaign_objective: str | None = None,
    additional_context: str | None = None,
    promo_mechanics: str | None = None,
    insights: dict | None = None,
    label_definitions: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Generate push notification content variants.

    Returns dict with success, variants, metadata (or error).
    """
    try:
        from app.apps.non_chat.comms_compass.config import ContentGeneratorConfig
        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_llm,
        )
        if num_variants is None:
            num_variants = ContentGeneratorConfig.NUM_VARIANTS
        llm = get_comms_compass_llm(
            model=ContentGeneratorConfig.MODEL,
            temperature=ContentGeneratorConfig.TEMPERATURE,
            max_tokens=ContentGeneratorConfig.MAX_TOKENS,
            timeout=ContentGeneratorConfig.TIMEOUT,
        )

        structured_llm = llm.with_structured_output(PushNotificationVariants, method="function_calling")

        system_prompt, user_prompt = _build_prompt(
            country=country,
            vertical=vertical,
            product_offering=product_offering,
            recommendation=recommendation,
            num_variants=num_variants,
            campaign_objective=campaign_objective,
            additional_context=additional_context,
            promo_mechanics=promo_mechanics,
            insights=insights,
            label_definitions=label_definitions,
        )

        max_attempts = ContentGeneratorConfig.MAX_ATTEMPTS
        variants = []
        for attempt in range(max_attempts):
            result = structured_llm.invoke([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ])
            raw = result.variants or []
            variants = []
            for v in raw[:num_variants]:
                variants.append({
                    "push_title": clean_push_content(v.push_title, _RESOURCES_ROOT),
                    "push_message": clean_push_content(v.push_message, _RESOURCES_ROOT),
                    "explanation": v.explanation,
                })
            if len(variants) >= num_variants:
                break
            if attempt < max_attempts - 1:
                logger.info(
                    "⚡ [Marketing AI - Energon] [Comms Compass] LLM retry: attempt=%d returned=%d requested=%d",
                    attempt + 1, len(variants), num_variants,
                )
                user_prompt = f"""{user_prompt}

**CRITICAL RETRY:** You returned {len(variants)} variant(s) but exactly {num_variants} are required. Generate ALL {num_variants} variants now."""

        return {
            "success": True,
            "variants": variants,
            "metadata": {
                "num_variants_requested": num_variants,
                "num_variants_generated": len(variants),
            },
        }
    except Exception as e:
        logger.exception("⚡ [Marketing AI - Energon] Content generation failed: %s", e)
        return {
            "success": False,
            "error": str(e),
            "variants": [],
            "metadata": {},
        }
