from __future__ import annotations

import copy
import json
import logging
from typing import Any

from langchain_core.prompts import ChatPromptTemplate

from app.apps.non_chat.comms_compass.config import InsightsSynthesisAgentConfig

logger = logging.getLogger(__name__)


class InsightsSynthesisAgent:
    def __init__(self, country: str, vertical: str, product_offering: str):
        self.country = country
        self.vertical = vertical
        self.product_offering = product_offering

    def synthesize_and_validate(
        self,
        quadrants: dict[str, Any],
        comms_metrics: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        logger.info("⚡ [Marketing AI - Energon] [InsightsSynthesisAgent] starting: country=%s vertical=%s product=%s", self.country, self.vertical, self.product_offering)
        self._llm_usage_log: list[dict[str, int]] = []
        extracted_insights = self._extract_quadrant_insights(quadrants)
        contradictions = self._detect_contradictions(extracted_insights)
        logger.info("⚡ [Marketing AI - Energon] [InsightsSynthesisAgent] contradictions detected=%d", len(contradictions))
        resolved_insights = self._resolve_contradictions(
            extracted_insights, contradictions, quadrants, comms_metrics
        )
        validated_quadrants = self._merge_resolved_insights_back(quadrants, resolved_insights)
        start_stop_continue = self._generate_start_stop_continue(
            resolved_insights, validated_quadrants, comms_metrics
        )
        logger.info(
            "⚡ [Marketing AI - Energon] [InsightsSynthesisAgent] complete: start=%d continue=%d stop=%d",
            len(start_stop_continue.get("start", [])),
            len(start_stop_continue.get("continue", [])),
            len(start_stop_continue.get("stop", [])),
        )
        total_usage = {
            "input_tokens": sum(u.get("input_tokens", 0) for u in self._llm_usage_log),
            "output_tokens": sum(u.get("output_tokens", 0) for u in self._llm_usage_log),
            "total_tokens": sum(u.get("total_tokens", 0) for u in self._llm_usage_log),
        }
        return {
            "validated_quadrants": validated_quadrants,
            "start_stop_continue": start_stop_continue,
            "contradictions_detected": contradictions,
            "resolution_summary": self._generate_resolution_summary(
                contradictions, resolved_insights
            ),
            "llm_usage": total_usage,
        }

    def _extract_quadrant_insights(self, quadrants: dict[str, Any]) -> dict[str, Any]:
        extracted = {}
        for key, q_key in [
            ("amplify", "Amplify"),
            ("continue", "Continue"),
            ("boost", "Boost"),
            ("deprioritise", "Deprioritise"),
        ]:
            q = quadrants.get(q_key, {})
            insights = q.get("insights", {})
            if key == "amplify":
                extracted[key] = {
                    "success_patterns": insights.get("success_patterns", []),
                    "scale_up_opportunities": insights.get("scale_up_opportunities", []),
                    "count": q.get("count", 0),
                }
            elif key == "continue":
                extracted[key] = {
                    "success_patterns": insights.get("success_patterns", []),
                    "winning_formulas": q.get("winning_formulas", []),
                    "count": q.get("count", 0),
                }
            elif key == "boost":
                extracted[key] = {
                    "suggested_combinations": insights.get("suggested_combinations", []),
                    "count": q.get("count", 0),
                }
            else:
                extracted[key] = {
                    "anti_patterns": insights.get("anti_patterns", []),
                    "count": q.get("count", 0),
                }
        return extracted

    def _detect_contradictions(self, extracted: dict[str, Any]) -> list[dict]:
        contradictions = []
        amplify_patterns = extracted.get("amplify", {}).get("success_patterns", [])
        continue_patterns = extracted.get("continue", {}).get("success_patterns", [])
        deprioritise_patterns = extracted.get("deprioritise", {}).get("anti_patterns", [])

        for amp_pattern in amplify_patterns:
            for dep_pattern in deprioritise_patterns:
                validation = self._llm_validate_conflict(
                    amp_pattern, dep_pattern, "Amplify"
                )
                if validation.get("is_conflict", False):
                    contradictions.append({
                        "type": "Amplify vs Deprioritise",
                        "success_pattern": amp_pattern,
                        "anti_pattern": dep_pattern,
                        "success_quadrant": "Amplify",
                        "description": f"Amplify recommends '{amp_pattern.get('pattern', '')}' but Deprioritise warns against '{dep_pattern.get('pattern', '')}'",
                    })

        for cont_pattern in continue_patterns:
            for dep_pattern in deprioritise_patterns:
                validation = self._llm_validate_conflict(
                    cont_pattern, dep_pattern, "Continue"
                )
                if validation.get("is_conflict", False):
                    contradictions.append({
                        "type": "Continue vs Deprioritise",
                        "success_pattern": cont_pattern,
                        "anti_pattern": dep_pattern,
                        "success_quadrant": "Continue",
                        "description": f"Continue recommends '{cont_pattern.get('pattern', '')}' but Deprioritise warns against '{dep_pattern.get('pattern', '')}'",
                    })
        return contradictions

    def _llm_validate_conflict(
        self,
        success_pattern: dict,
        anti_pattern: dict,
        success_quadrant: str,
    ) -> dict:
        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                'You are an expert marketing analyst. Determine if a SUCCESS PATTERN and an ANTI-PATTERN are truly conflicting (same concept, opposite recommendation) or different contexts.\n'
                'Return ONLY valid JSON: {{"is_conflict": true/false, "reason": "...", "confidence": "high/medium/low"}}',
            ),
            (
                "human",
                """SUCCESS ({success_quadrant}): "{success_pattern_name}" - {success_what_works}
ANTI (Deprioritise): "{anti_pattern_name}" - {anti_why_fails}
Are these TRULY CONFLICTING?""",
            ),
        ])
        try:
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                get_comms_compass_llm,
            )

            llm = get_comms_compass_llm(
                model=InsightsSynthesisAgentConfig.CONTRADICTION_MODEL,
                temperature=InsightsSynthesisAgentConfig.CONTRADICTION_TEMPERATURE,
                max_tokens=InsightsSynthesisAgentConfig.CONTRADICTION_MAX_TOKENS,
                timeout=InsightsSynthesisAgentConfig.CONTRADICTION_TIMEOUT,
            )
            chain = prompt | llm
            response = chain.invoke({
                "success_quadrant": success_quadrant,
                "success_pattern_name": success_pattern.get("pattern", ""),
                "success_what_works": success_pattern.get("what_works", ""),
                "anti_pattern_name": anti_pattern.get("pattern", ""),
                "anti_why_fails": anti_pattern.get("why_it_doesnt_work", ""),
            })
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_text,
                extract_llm_usage,
            )
            if hasattr(self, "_llm_usage_log"):
                self._llm_usage_log.append(extract_llm_usage(response, model=InsightsSynthesisAgentConfig.CONTRADICTION_MODEL))
            return json.loads(extract_llm_text(response))
        except Exception:
            return {"is_conflict": True, "confidence": "low", "reason": ""}

    def _resolve_contradictions(
        self,
        extracted: dict,
        contradictions: list,
        original_quadrants: dict,
        comms_metrics: dict | None,
    ) -> dict:
        if not contradictions:
            return extracted
        resolved = json.loads(json.dumps(extracted))
        for c in contradictions:
            success_quadrant = c.get("success_quadrant", "")
            success_pattern = c.get("success_pattern", {})
            anti_pattern = c.get("anti_pattern", {})
            resolution = self._determine_resolution(
                success_pattern, anti_pattern, success_quadrant, original_quadrants
            )
            if resolution.get("action") == "remove_success_pattern":
                quadrant_key = success_quadrant.lower()
                quadrant_data = resolved.get(quadrant_key, {})
                patterns_list = quadrant_data.get("success_patterns", [])
                pattern_name = success_pattern.get("pattern", "")
                quadrant_data["success_patterns"] = [
                    p for p in patterns_list if p.get("pattern", "") != pattern_name
                ]
        return resolved

    def _determine_resolution(
        self,
        success_pattern: dict,
        anti_pattern: dict,
        success_quadrant: str,
        original_quadrants: dict,
    ) -> dict:
        success_count = original_quadrants.get(success_quadrant, {}).get("count", 0)
        dep_count = original_quadrants.get("Deprioritise", {}).get("count", 0)
        if success_quadrant == "Continue":
            return {"action": "keep_both", "reason": "Continue patterns are proven performers"}
        if success_count >= dep_count * 2:
            return {"action": "keep_both", "reason": "Success has more evidence"}
        if success_quadrant == "Amplify" and success_count >= dep_count:
            return {"action": "keep_both", "reason": "Amplify has equal or more evidence"}
        if dep_count >= success_count * 2:
            return {"action": "remove_success_pattern", "reason": "Deprioritise has more evidence"}
        return {"action": "keep_both", "reason": "Insufficient evidence to remove"}

    def _merge_resolved_insights_back(
        self, original: dict, resolved: dict
    ) -> dict:
        # deepcopy preserves winning_formulas[].variants, Boost suggested_combinations[].variants,
        # and avoids json round-trip issues (NaN/non-serializable types dropping nested data).
        validated = copy.deepcopy(original)
        for q_key, r_key in [("Amplify", "amplify"), ("Continue", "continue")]:
            if q_key in validated and "insights" in validated[q_key]:
                validated[q_key]["insights"]["success_patterns"] = (
                    resolved.get(r_key, {}).get("success_patterns", [])
                )
        return validated

    def _generate_start_stop_continue(
        self,
        resolved: dict,
        quadrants: dict,
        comms_metrics: dict | None,
    ) -> dict[str, list[str]]:
        start_items = []
        continue_items = []
        stop_items = []

        amplify = resolved.get("amplify", {})
        for p in amplify.get("success_patterns", []):
            how = p.get("how_to_replicate", "").strip()
            if how:
                start_items.append(how)
        for opp in amplify.get("scale_up_opportunities", [])[:3]:
            title = opp.get("push_title", "")
            orate = opp.get("open_rate", 0)
            if title:
                start_items.append(
                    f"Increase send volume for high-performing content: "
                    f"'{title[:50]}{'...' if len(title) > 50 else ''}' ({orate:.1%} open rate)"
                )

        # START: Explore targeting user personas (from Amplify high-performers) - matches Content Buddy
        amplify_quadrant = quadrants.get("Amplify", {})
        amplify_templates = amplify_quadrant.get("templates", [])
        if amplify_templates:
            start_items.append(
                "Explore targeting specific user personas based on high-performing Amplify content patterns"
            )

        continue_quad = resolved.get("continue", {})
        for p in continue_quad.get("success_patterns", []):
            how = p.get("how_to_replicate", "").strip()
            if how:
                continue_items.append(how)

        deprioritise = resolved.get("deprioritise", {})
        for ap in deprioritise.get("anti_patterns", []):
            how = ap.get("how_to_avoid", "").strip()
            if how:
                stop_items.append(how)

        return self._llm_refine_scs(start_items, continue_items, stop_items)

    def _llm_refine_scs(
        self,
        start_items: list[str],
        continue_items: list[str],
        stop_items: list[str],
    ) -> dict[str, list[str]]:
        has_start = bool(start_items)
        has_continue = bool(continue_items)
        has_stop = bool(stop_items)
        start_str = chr(10).join(f"- {x}" for x in start_items) if has_start else "(empty - generate recommendations)"
        continue_str = chr(10).join(f"- {x}" for x in continue_items) if has_continue else "(empty - generate recommendations)"
        stop_str = chr(10).join(f"- {x}" for x in stop_items) if has_stop else "(empty - generate recommendations)"
        context = (
            f"Country: {self.country}\n"
            f"Vertical: {self.vertical}\n"
            f"Product: {self.product_offering}\n\n"
            f"DRAFT:\n"
            f"START: {start_str}\n"
            f"CONTINUE: {continue_str}\n"
            f"STOP: {stop_str}\n\n"
            'Refine for clarity and limit to top 5 per category. If any category is empty, '
            'generate 2-3 contextual AI recommendations for that category based on the country, '
            'vertical, and product (e.g. for Start: scale opportunities; for Continue: maintain '
            'what works; for Stop: discontinue low-impact tactics). '
            'Return ONLY valid JSON: { "start": [...], "continue": [...], "stop": [...] }'
        )
        try:
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_text,
                get_comms_compass_llm,
            )

            llm = get_comms_compass_llm(
                model=InsightsSynthesisAgentConfig.NARRATIVE_MODEL,
                temperature=InsightsSynthesisAgentConfig.NARRATIVE_TEMPERATURE,
                max_tokens=InsightsSynthesisAgentConfig.NARRATIVE_MAX_TOKENS,
                timeout=InsightsSynthesisAgentConfig.NARRATIVE_TIMEOUT,
            )
            prompt = ChatPromptTemplate.from_messages([
                (
                    "system",
                    "You are a marketing expert. Refine Start/Continue/Stop recommendations for clarity. When a category has no draft items, generate contextual recommendations. Return JSON only.",
                ),
                ("human", "{context}"),
            ])
            chain = prompt | llm
            response = chain.invoke({"context": context})
            from app.apps.non_chat.comms_compass.content_generation.llm_client import (
                extract_llm_usage,
            )
            if hasattr(self, "_llm_usage_log"):
                self._llm_usage_log.append(extract_llm_usage(response, model=InsightsSynthesisAgentConfig.NARRATIVE_MODEL))
            content = extract_llm_text(response)
            refined = json.loads(content)
            return {
                "start": refined.get("start", start_items[:5]),
                "continue": refined.get("continue", continue_items[:5]),
                "stop": refined.get("stop", stop_items[:5]),
            }
        except Exception:
            return {
                "start": start_items[:5],
                "continue": continue_items[:5],
                "stop": stop_items[:5],
            }

    def _generate_resolution_summary(
        self, contradictions: list, resolved: dict
    ) -> str:
        if not contradictions:
            return "No contradictions detected."
        return f"Resolved {len(contradictions)} contradiction(s)."
