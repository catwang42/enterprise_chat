"""
Utilities for integrating user file creation into chat responses.
Handles detection of exportable data and automatic file generation with shareable links.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.user_file_service import UserFileService

logger = logging.getLogger(__name__)


def detect_exportable_data_in_text(text: str) -> List[Dict[str, Any]]:
    """
    Detect structured data in chat response that can be exported as CSV.

    Args:
        text: Chat response text

    Returns:
        List of exportable data structures with metadata
    """
    exportable_data = []

    # Pattern 1: Look for JSON-like structures that could be tabular data
    # Use string operations to find code blocks
    text_lower = text.lower()
    if '```json' in text_lower and '```' in text:
        # Find all JSON code blocks
        parts = text.split('```')
        for i in range(len(parts)):
            if i % 2 == 1:  # Odd indices are code block contents
                part_stripped = parts[i].strip()
                # Check if it starts with json marker
                if part_stripped.lower().startswith('json'):
                    json_content = part_stripped[4:].strip()  # Remove 'json' prefix
                    try:
                        data = json.loads(json_content)
                        if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
                            exportable_data.append({
                                "type": "json_table",
                                "data": data,
                                "suggested_filename": "data_export",
                                "context": "JSON table found in response"
                            })
                    except json.JSONDecodeError:
                        continue

    # Pattern 2: Look for table-like markdown structures
    table_pattern = r'(\|[^\n]*\|[^\n]*\n\|[-:| ]+\|[^\n]*\n(?:\|[^\n]*\|[^\n]*\n)*)'
    table_matches = re.findall(table_pattern, text, re.MULTILINE)

    if table_matches:
        # Convert markdown table to structured data
        for table_text in table_matches:
            try:
                # Ensure we have the full table text
                full_table = table_text if isinstance(table_text, str) else table_text
                structured_data = _parse_markdown_table(full_table)
                if structured_data and len(structured_data) > 0:
                    exportable_data.append({
                        "type": "markdown_table",
                        "data": structured_data,
                        "suggested_filename": "table_export",
                        "context": "Markdown table found in response"
                    })
            except Exception as e:
                logger.warning(f"Failed to parse markdown table: {e}")
                continue

    # Pattern 3: Look for key-value data that could be structured
    metrics_pattern = r'(\w+):\s*([0-9,]+(?:\.[0-9]+)?(?:%)?)'
    metrics_matches = re.findall(metrics_pattern, text)

    if len(metrics_matches) >= 3:  # At least 3 metrics to be worth exporting
        metrics_data = [{"metric": metric, "value": value} for metric, value in metrics_matches]
        exportable_data.append({
            "type": "metrics",
            "data": metrics_data,
            "suggested_filename": "metrics_export",
            "context": "Key metrics found in response"
        })

    return exportable_data


def _parse_markdown_table(table_text: str) -> Optional[List[Dict[str, Any]]]:
    """Parse markdown table into structured data."""
    lines = table_text.strip().split('\n')
    if len(lines) < 3:
        return None

    # Extract headers
    header_line = lines[0].strip()
    headers = [col.strip() for col in header_line.split('|')[1:-1]]  # Remove first/last empty parts

    # Extract data rows (skip separator line)
    data_rows = []
    for line in lines[2:]:  # Skip header and separator
        if '|' in line:
            row_data = [col.strip() for col in line.split('|')[1:-1]]
            if len(row_data) == len(headers):
                row_dict = dict(zip(headers, row_data))
                data_rows.append(row_dict)

    return data_rows if data_rows else None


def detect_reportable_content(text: str) -> Optional[Dict[str, Any]]:
    """
    Detect content that would make a good markdown report.

    Args:
        text: Chat response text

    Returns:
        Report metadata if content is suitable for markdown export
    """
    # Look for analysis patterns
    analysis_keywords = [
        "analysis", "report", "summary", "findings", "insights",
        "recommendations", "conclusion", "overview", "breakdown"
    ]

    # Check if text contains analysis-like content
    text_lower = text.lower()
    keyword_count = sum(1 for keyword in analysis_keywords if keyword in text_lower)

    # Look for structured content indicators using simple line-by-line checks
    lines = text.split('\n')
    has_headers = any(line.strip().startswith(('#', '##', '###')) for line in lines)
    has_bullet_points = any(line.strip() and line.lstrip()[0] in '-*+' and len(line.lstrip()) > 1 for line in lines)
    has_numbered_list = any(line.strip() and line.lstrip()[0].isdigit() and '. ' in line for line in lines)

    # Determine if content is worth exporting as markdown
    content_length = len(text.strip())

    if (keyword_count >= 2 or has_headers) and content_length > 500:
        return {
            "type": "analysis_report",
            "suggested_filename": "analysis_report",
            "context": f"Analysis content detected ({keyword_count} keywords, {content_length} chars)",
            "has_structure": has_headers or has_bullet_points or has_numbered_list
        }

    return None


def detect_export_opportunities_in_response(
    text: str,
    agent_context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Detect export opportunities in chat response content without creating files.
    Returns metadata about what can be exported for user to decide.

    Args:
        text: Chat response text
        agent_context: Optional context about the agent/query

    Returns:
        Dict with export opportunities and metadata
    """
    opportunities = {
        "csv_exports": [],
        "markdown_export": None,
        "has_opportunities": False
    }

    try:
        # Detect exportable data for CSV
        exportable_data = detect_exportable_data_in_text(text)

        for export_item in exportable_data:
            opportunities["csv_exports"].append({
                "type": export_item["type"],
                "data_preview": export_item["data"][:3] if len(export_item["data"]) > 3 else export_item["data"],  # Preview only
                "full_data": export_item["data"],  # Keep full data for export
                "suggested_filename": export_item["suggested_filename"],
                "context": export_item["context"],
                "row_count": len(export_item["data"])
            })

        # Detect reportable content for Markdown
        report_info = detect_reportable_content(text)

        if report_info:
            opportunities["markdown_export"] = {
                "suggested_filename": report_info["suggested_filename"],
                "context": report_info["context"],
                "content_length": len(text),
                "has_structure": report_info.get("has_structure", False)
            }

        opportunities["has_opportunities"] = len(opportunities["csv_exports"]) > 0 or opportunities["markdown_export"] is not None

    except Exception as e:
        logger.error(f"Error detecting export opportunities: {e}")

    return opportunities


def add_export_options_to_response(text: str, opportunities: Dict[str, Any]) -> str:
    """
    Add export options to the chat response instead of automatic file creation.

    Args:
        text: Original chat response text
        opportunities: Dict with export opportunities from detect_export_opportunities_in_response

    Returns:
        Enhanced text with export options
    """
    if not opportunities.get("has_opportunities"):
        return text

    # Build export options section
    export_section = "\n\n---\n\n## 📤 Export Options\n\n"
    export_section += "This response contains data that can be exported:\n\n"

    # Add CSV export options
    csv_exports = opportunities.get("csv_exports", [])
    for i, csv_option in enumerate(csv_exports):
        icon = "📊"
        row_count = csv_option.get("row_count", 0)
        export_section += f"**{icon} CSV Export #{i+1}**: {row_count} rows of {csv_option['type']} data\n"
        export_section += f"  ↳ *{csv_option['context']}*\n"
        export_section += f"  🔗 [Export as CSV](javascript:void(0)) | Preview: {len(csv_option['data_preview'])} sample rows\n\n"

    # Add Markdown export option
    markdown_export = opportunities.get("markdown_export")
    if markdown_export:
        icon = "📝"
        content_length = markdown_export.get("content_length", 0)
        chars_display = f"{content_length:,} characters"
        export_section += f"**{icon} Markdown Report**: Full analysis report ({chars_display})\n"
        export_section += f"  ↳ *{markdown_export['context']}*\n"
        export_section += f"  🔗 [Export as Markdown](javascript:void(0))\n\n"

    export_section += "*Click the export links above to create shareable files on-demand.*"

    return text + export_section


def should_show_export_options(text: str, agent_name: Optional[str] = None) -> bool:
    """
    Determine if a response should show export options.

    Args:
        text: Chat response text
        agent_name: Name of the agent that generated the response

    Returns:
        True if export options should be shown
    """
    # Skip export options for certain agents or short responses
    if not text or len(text.strip()) < 200:
        return False

    # Skip for conversational responses
    conversational_patterns = [
        "how can i help", "what would you like", "please provide",
        "i need more information", "could you clarify"
    ]

    text_lower = text.lower()
    if any(pattern in text_lower for pattern in conversational_patterns):
        return False

    # Show export options for data-rich responses
    exportable_indicators = detect_exportable_data_in_text(text)
    reportable_content = detect_reportable_content(text)

    return len(exportable_indicators) > 0 or reportable_content is not None


def process_chat_response_with_export_options(
    text: str,
    agent_name: Optional[str] = None,
    query: Optional[str] = None,
    show_export_options: bool = True
) -> str:
    """
    Process chat response and add export options (not automatic files).

    Args:
        text: Original chat response text
        agent_name: Name of the agent that generated the response
        query: Original user query
        show_export_options: Whether to show export options

    Returns:
        Enhanced response text with export options
    """
    try:
        # Check if export options should be shown
        if not show_export_options or not should_show_export_options(text, agent_name):
            return text

        # Detect export opportunities (don't create files yet)
        agent_context = {
            "agent_name": agent_name,
            "query": query
        }

        opportunities = detect_export_opportunities_in_response(text, agent_context)

        # Add export options to response
        if opportunities.get("has_opportunities"):
            logger.info(f"Found export opportunities: {len(opportunities['csv_exports'])} CSV, "
                       f"{'1' if opportunities['markdown_export'] else '0'} Markdown")
            return add_export_options_to_response(text, opportunities)

        return text

    except Exception as e:
        logger.error(f"Error processing chat response with export options: {e}")
        # Return original text if processing fails
        return text


async def create_export_from_detected_data(
    export_data: Dict[str, Any],
    username: str,
    export_type: str,
    full_text: Optional[str] = None,
    agent_context: Optional[Dict[str, Any]] = None
) -> Dict[str, str]:
    """
    Create export file from previously detected data when user explicitly requests it.

    Args:
        export_data: The detected export data (from opportunities)
        username: Username of the requester
        export_type: Type of export ('csv' or 'markdown')
        full_text: Full response text (for markdown exports)
        agent_context: Optional context about the agent/query

    Returns:
        Dict with file information and URLs
    """
    try:
        if export_type == "csv":
            # Create CSV from detected structured data
            source_context = {
                "agent": agent_context.get("agent_name") if agent_context else "unknown",
                "query": agent_context.get("query") if agent_context else None,
                "export_type": export_data["type"],
                "user_requested": True
            }

            result = await UserFileService.create_csv_file(
                data=export_data["full_data"],
                username=username,
                filename=export_data["suggested_filename"],
                source_context=source_context
            )

            return result

        elif export_type == "markdown" and full_text:
            # Create Markdown from full response text
            source_context = {
                "agent": agent_context.get("agent_name") if agent_context else "unknown",
                "query": agent_context.get("query") if agent_context else None,
                "export_type": "analysis_report",
                "user_requested": True
            }

            result = await UserFileService.create_markdown_file(
                content=full_text,
                username=username,
                filename=export_data["suggested_filename"],
                source_context=source_context
            )

            return result

        else:
            raise ValueError(f"Unsupported export type: {export_type}")

    except Exception as e:
        logger.error(f"Failed to create {export_type} export: {e}")
        raise
