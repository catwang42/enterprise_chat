"""
Funnelytics AI Insights Generation

This module handles AI-powered insights generation for funnel analysis results,
integrating with EnterpriseGPT API following Analytics Portal patterns.
"""

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

class FunnelyticsAIInsights:
    """AI insights generation service for Funnelytics."""

    @staticmethod
    def get_enterprisegpt_client():
        """
        Get EnterpriseGPT client using Analytics Portal's unified API approach.

        This follows the exact same pattern as Analytics Portal's get_llm() function
        using the EnterpriseGPT Unified API endpoint.
        """
        try:
            # Import here to avoid circular imports and follow Analytics Portal patterns
            from langchain_openai import ChatOpenAI

            from app.core.config import app_config

            # Use Analytics Portal's EnterpriseGPT configuration
            api_key = app_config.enterprisegpt_api_key
            base_url = app_config.enterprisegpt_endpoint

            # Debug logging only when configuration is missing (not for successful cases)
            if not api_key:
                logger.warning(f"EnterpriseGPT API key not configured for Funnelytics - check ENTERPRISEGPT_API_KEY in config. Current value: {'***masked***' if api_key else 'None/Empty'}")
                return None
            if not base_url:
                logger.warning(f"EnterpriseGPT endpoint not configured for Funnelytics - check ENTERPRISEGPT_ENDPOINT in config. Current value: {base_url}")
                return None

            # Use EnterpriseGPT Unified API endpoint (same as Analytics Portal agents)
            unified_base_url = base_url + "/unified/v1/"

            client = ChatOpenAI(
                model="azure/gpt-4o",  # Same model as original Funnelytics, but in unified format
                api_key=api_key,
                base_url=unified_base_url,
                temperature=0.3,  # Same as original Funnelytics
                max_tokens=2000,  # Increased from 400 to allow for comprehensive insights
                timeout=120
            )

            logger.info("EnterpriseGPT client initialized successfully for Funnelytics")
            return client

        except Exception as e:
            logger.error(f"Failed to initialize EnterpriseGPT client for Funnelytics: {e}")
            return None

    @staticmethod
    def transform_results_to_text(results: List[Dict[str, Any]], max_rows: int = 50) -> str:
        """Transform query results to text format for AI analysis."""
        try:
            if not results:
                return "No data available for analysis."

            # Limit results for AI processing
            limited_results = results[:max_rows]

            # Create a structured text representation
            text_parts = []
            text_parts.append(f"Funnel Analysis Results ({len(limited_results)} rows shown):")
            text_parts.append("=" * 50)

            # Add headers
            if limited_results:
                headers = list(limited_results[0].keys())
                text_parts.append(" | ".join(headers))
                text_parts.append("-" * 50)

                # Add data rows
                for row in limited_results:
                    row_values = [str(row.get(header, "N/A")) for header in headers]
                    text_parts.append(" | ".join(row_values))

            return "\n".join(text_parts)

        except Exception as e:
            logger.error(f"Error transforming results to text: {e}")
            return "Error processing results for AI analysis."

    @staticmethod
    def create_funnel_steps_description(funnel_steps: List[Dict[str, Any]]) -> str:
        """Create a description of funnel steps for AI context."""
        try:
            if not funnel_steps:
                return "No funnel steps defined."

            steps_description = []
            for i, step in enumerate(funnel_steps):
                step_desc = f"Step {i+1}: {step.get('sourceStateName', 'Unknown')} ({step.get('sourceEventName', 'Unknown')}) → {step.get('targetStateName', 'Unknown')} ({step.get('targetEventName', 'Unknown')})"
                step_desc += f" - Source Scope: {step.get('sourceScope', 'Unknown')}, Target Scope: {step.get('targetScope', 'Unknown')}"
                steps_description.append(step_desc)

            return "\n".join(steps_description)

        except Exception as e:
            logger.error(f"Error creating funnel steps description: {e}")
            return "Error processing funnel steps."

    @staticmethod
    def _build_analysis_context(
        query_results: List[Dict[str, Any]],
        funnel_steps: List[Dict[str, Any]],
        filters: Optional[Dict[str, Any]] = None,
        max_rows: int = 30
    ) -> str:
        """
        Build a concise context block for chat-style interactions.

        This keeps payloads small while still grounding the model on the
        published funnel data.
        """
        results_text = FunnelyticsAIInsights.transform_results_to_text(query_results, max_rows=max_rows)
        steps_description = FunnelyticsAIInsights.create_funnel_steps_description(funnel_steps)
        filters_json = json.dumps(filters or {}, indent=2)

        context_lines = [
            "Shared Funnel Context:",
            steps_description,
            "",
            "Filters Applied:",
            filters_json,
            "",
            "Data Sample:",
            results_text
        ]

        return "\n".join(context_lines)

    @staticmethod
    async def generate_ai_insights(
        query_results: List[Dict[str, Any]],
        funnel_steps: List[Dict[str, Any]],
        analysis_prompt: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate AI-powered insights using EnterpriseGPT.

        This function replicates the logic from original Funnelytics
        but adapted for Analytics Portal's architecture.
        """
        try:
            logger.info(f"Starting AI insights generation with {len(query_results) if isinstance(query_results, list) else type(query_results)} results, {len(funnel_steps)} steps, prompt: {bool(analysis_prompt)}")

            client = FunnelyticsAIInsights.get_enterprisegpt_client()
            if not client:
                logger.warning("EnterpriseGPT client not available - falling back to basic insights")
                return FunnelyticsAIInsights._generate_fallback_insights(query_results, funnel_steps, analysis_prompt)

            # Transform results to text for AI processing
            results_text = FunnelyticsAIInsights.transform_results_to_text(query_results)
            steps_description = FunnelyticsAIInsights.create_funnel_steps_description(funnel_steps)

            # Determine user type based on scopes (similar to original logic)
            user_type = "general"
            if funnel_steps:
                first_scope = funnel_steps[0].get("sourceScope", "").lower()
                if "grab" in first_scope:
                    user_type = "grab_user"
                elif "chope" in first_scope:
                    user_type = "chope_user"
                elif "moveit" in first_scope:
                    user_type = "moveit_user"

            # Create AI prompt (adapted from original Funnelytics)
            system_prompt = f"""You are a data analyst specializing in funnel analysis for {user_type.replace('_', ' ').title()}s.

Use ONLY the numeric values provided in the data. When discussing conversion:
- Treat each row as ground truth; do not invent or smooth values.
- If a conversion rate column exists, reuse it verbatim.
- If you must calculate a rate, compute it as target_count/source_count using the row's values and show the arithmetic (e.g., 704 / 2492 = 28.3%). Do not mix partitions.
- If the denominator is 0 or missing, state that the rate cannot be computed.

Focus on:
1) Where conversion drops between steps (per the given counts),
2) Partition deltas (only from provided data),
3) One or two actionable recommendations.

Be concise, data-driven, and practical. Never guess or re-average across rows."""

            user_prompt = f"""
Funnel Steps Analyzed:
{steps_description}

Query Results:
{results_text}

Filters Applied:
{json.dumps(filters or {}, indent=2)}

{f"Additional Analysis Request: {analysis_prompt}" if analysis_prompt else ""}

Please provide a comprehensive analysis of this funnel data, highlighting key insights and recommendations.
"""

            # Call EnterpriseGPT API using LangChain ChatOpenAI (same as Analytics Portal)
            from langchain_core.messages import HumanMessage, SystemMessage

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]

            logger.info("Calling EnterpriseGPT API for AI insights generation")
            response = await client.ainvoke(messages)

            # LangChain ChatOpenAI returns the content directly
            ai_insights = response.content
            logger.info(f"EnterpriseGPT API returned {len(ai_insights) if ai_insights else 0} characters of insights")

            # Return raw markdown content - the frontend will handle rendering with marked.js
            # Add a footer note about AI generation for transparency
            formatted_insights = f"""{ai_insights}

---
*Generated by EnterpriseGPT • {len(query_results)} data points analyzed*"""

            return formatted_insights

        except Exception as e:
            logger.error(f"Error generating AI insights: {e}")
            return FunnelyticsAIInsights._generate_fallback_insights(query_results, funnel_steps, analysis_prompt)

    @staticmethod
    async def chat_with_analysis(
        conversation: List[Dict[str, str]],
        query_results: List[Dict[str, Any]],
        funnel_steps: List[Dict[str, Any]],
        filters: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Chat-oriented interface that keeps lightweight memory by passing the
        conversation history alongside a compact funnel context.
        """
        try:
            # Keep the most recent turns to control prompt size
            trimmed_history = conversation[-10:] if conversation else []
            logger.info(f"Chat history length for Funnelytics AI: {len(trimmed_history)}")

            client = FunnelyticsAIInsights.get_enterprisegpt_client()
            if not client:
                logger.warning("EnterpriseGPT client unavailable for chat - using fallback response")
                # Use the latest user question to tailor the fallback
                last_user_message = next(
                    (msg["content"] for msg in reversed(trimmed_history) if msg.get("role") == "user"),
                    None
                )
                return FunnelyticsAIInsights._generate_fallback_insights(
                    query_results,
                    funnel_steps,
                    last_user_message
                )

            # Build static context for this analysis
            context_block = FunnelyticsAIInsights._build_analysis_context(
                query_results=query_results,
                funnel_steps=funnel_steps,
                filters=filters,
                max_rows=30,
            )

            system_prompt = (
                "You are a product analytics copilot for a published funnel. "
                "Be concise: default to one short sentence, or at most 2 bullets. "
                "When the user asks for a best/worst item, answer directly with the item and the rate including the percentage "
                "(e.g., 'Best: PH — 7.57% (27/357) at Step 1'). "
                "Use only the provided funnel context and chat history. "
                "When you cite a conversion rate, either reuse the rate provided in the data or show the exact calculation as target_count/source_count plus the percentage. "
                "Do not invent percentages or mix partitions. If a required value is missing, say so plainly."
            )

            # Import here to avoid hard dependency at module load
            from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

            messages = [SystemMessage(content=system_prompt), HumanMessage(content=context_block)]

            for turn in trimmed_history:
                role = turn.get("role")
                content = turn.get("content", "")
                if not content:
                    continue
                if role == "assistant":
                    messages.append(AIMessage(content=content))
                else:
                    messages.append(HumanMessage(content=content))

            logger.info("Calling EnterpriseGPT chat endpoint for Funnelytics shared chat")
            response = await client.ainvoke(messages)
            return response.content or "No response generated."

        except Exception as e:
            logger.error(f"Error during chat_with_analysis: {e}", exc_info=True)
            last_question = next(
                (msg["content"] for msg in reversed(conversation or []) if msg.get("role") == "user"),
                None
            )
            return FunnelyticsAIInsights._generate_fallback_insights(
                query_results,
                funnel_steps,
                last_question
            )

    @staticmethod
    def _generate_fallback_insights(
        query_results: List[Dict[str, Any]],
        funnel_steps: List[Dict[str, Any]],
        analysis_prompt: Optional[str] = None
    ) -> str:
        """Generate fallback insights when AI is not available."""
        try:
            row_count = len(query_results) if query_results else 0
            steps_count = len(funnel_steps) if funnel_steps else 0

            # Basic statistical analysis in markdown format
            insights_parts = []
            insights_parts.append("## Statistical Analysis")
            insights_parts.append("")

            insights_parts.append(f"**Data Overview**: Analyzed {row_count:,} data points across {steps_count} funnel steps.")
            insights_parts.append("")

            if query_results and len(query_results) > 0:
                # Try to extract some basic insights
                first_row = query_results[0]

                # Look for conversion metrics
                if "conversion_rate" in first_row:
                    rates = [row.get("conversion_rate", 0) for row in query_results if isinstance(row.get("conversion_rate"), (int, float))]
                    if rates:
                        avg_rate = sum(rates) / len(rates)
                        max_rate = max(rates)
                        min_rate = min(rates)
                        insights_parts.append(f"**Conversion Analysis**: Average rate {avg_rate:.1f}%, ranging from {min_rate:.1f}% to {max_rate:.1f}%.")
                        insights_parts.append("")

                # Look for user counts
                if "unique_users" in first_row or "total_users" in first_row:
                    user_field = "unique_users" if "unique_users" in first_row else "total_users"
                    users = [row.get(user_field, 0) for row in query_results if isinstance(row.get(user_field), (int, float))]
                    if users:
                        total_users = sum(users)
                        insights_parts.append(f"**User Volume**: {total_users:,} total users across all segments.")
                        insights_parts.append("")

            if analysis_prompt:
                insights_parts.append(f"**Custom Analysis Request**: {analysis_prompt}")
                insights_parts.append("")
                insights_parts.append("*Note: AI-powered analysis of your custom request will be available when EnterpriseGPT integration is configured.*")
                insights_parts.append("")

            insights_parts.append("**Recommendations**:")
            insights_parts.append("")
            insights_parts.append("- Review the data table above for detailed breakdown by dimensions")
            insights_parts.append("- Focus on segments with highest drop-off rates for optimization")
            insights_parts.append("- Consider A/B testing for underperforming funnel steps")
            insights_parts.append("")

            insights_parts.append("> **Enhanced AI Insights**: Configure EnterpriseGPT integration in Analytics Portal settings to enable AI-powered funnel analysis and recommendations.")

            return "\n".join(insights_parts)

        except Exception as e:
            logger.error(f"Error generating fallback insights: {e}")
            return """## Insights Unavailable

⚠️ **Error**: Unable to generate analysis at this time. Please review the query results above.

If this problem persists, please check your EnterpriseGPT configuration or contact support."""

    # --- Heat map specific AI insights ---
    @staticmethod
    async def generate_heatmap_insights(
        query_results: List[Dict[str, Any]],
        context: Dict[str, Any]
    ) -> str:
        """
        Generate concise AI insights for heat-map (event traffic) results.

        Context should include keys such as:
          - state_name
          - state_key
          - app_type
          - partition_field
          - date_range (dict with start/end)
          - filters (country_code, city_names, ost_type, etc.)
        """
        try:
          # Keep the output short and focused
            client = FunnelyticsAIInsights.get_enterprisegpt_client()
            if not client:
                return FunnelyticsAIInsights._generate_heatmap_fallback(query_results, context)

            results_text = FunnelyticsAIInsights.transform_results_to_text(query_results, max_rows=50)

            state_name = context.get("state_name", "Unknown")
            state_key = context.get("state_key", "Unknown")
            app_type = context.get("app_type", "Unknown")
            partition_field = context.get("partition_field", "overall")
            date_range = context.get("date_range", {})
            filters = context.get("filters", {})

            system_prompt = (
                "You are a concise product analytics assistant. "
                "Given event traffic data for a specific screen state, provide a brief summary. Tell me what is the top 3 events for the overall partition. Then highlight if there are any differences in the top 3 for any of the other partitions."
            )

            user_prompt = f"""
State: {state_name} ({state_key})
App Type: {app_type}
Partition Field: {partition_field}
Date Range: {date_range.get('start')} to {date_range.get('end')}
Filters: {json.dumps(filters, indent=2)}

Event Traffic Results (top rows shown):
{results_text}

Please return:
- Top 3 events overall by volume (name + count)
- Note if the top 3 differ across partitions; mention the differing partitions and their top event
- Keep it very short (3-5 bullet points). Avoid repetition.
"""

            from langchain_core.messages import HumanMessage, SystemMessage

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]

            response = await client.ainvoke(messages)
            insights = response.content

            return insights or "No insights available."

        except Exception as e:
            logger.error(f"Error generating heatmap insights: {e}")
            return FunnelyticsAIInsights._generate_heatmap_fallback(query_results, context)

    @staticmethod
    def _generate_heatmap_fallback(
        query_results: List[Dict[str, Any]],
        context: Dict[str, Any]
    ) -> str:
        """Very concise fallback for heat map insights."""
        try:
            # Top 3 overall by event_count
            top = sorted(query_results, key=lambda r: r.get("event_count", 0), reverse=True)[:3]
            lines = []
            lines.append("• Top events: " + ", ".join(f"{r.get('event_name', 'Unknown')} ({r.get('event_count', 0)})" for r in top) if top else "• No events")

            # Partition differences
            partitions = {}
            for row in query_results:
                p = row.get("partition_value", "Overall")
                partitions.setdefault(p, []).append(row)
            differing = []
            overall_names = [r.get("event_name") for r in top]
            for p, rows in partitions.items():
                top_p = sorted(rows, key=lambda r: r.get("event_count", 0), reverse=True)[:3]
                names_p = [r.get("event_name") for r in top_p]
                if any((names_p[idx] if idx < len(names_p) else None) != (overall_names[idx] if idx < len(overall_names) else None) for idx in range(3)):
                    differing.append(p)
            if differing:
                lines.append("• Partitions differ: " + ", ".join(differing))
            else:
                lines.append("• Partitions align with overall top events")

            return "\n".join(lines)
        except Exception as e:
            logger.error(f"Error in heatmap fallback insights: {e}")
            return "No insights available."
