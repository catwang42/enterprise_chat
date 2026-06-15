"""
Utility functions for LangGraph agents.

This module contains utility functions for agent creation, including
credential management, user rules retrieval, and instruction loading.
"""

import asyncio
import io
import logging
import os
import traceback
from pathlib import Path
from typing import Any, Optional

import aiofiles
from botocore.exceptions import ClientError

from app.services.agent_service import agent_service
from app.core.config import app_config
from app.storage.connection import get_session
from app.storage.system_prompt_repository import SystemPromptOverrideRepository
from app.storage.user_rules_repository import UserRulesRepository
from app.tools.file_reader_tool import (
    _read_docx_file,
    _read_image_file,
    _read_json_file,
    _read_pdf_file,  # still imported for non-PDF handlers; PDF routed via pdf_extraction_utils
    _read_text_file,
)
from app.utils.csv_utils import extract_csv_metadata

logger = logging.getLogger(__name__)

# Constants
CREDENTIAL_ENV_VARS = [
    "HUBBLE_TOKEN",
    "JARVIS_TOKEN",
    "MIDAS_API_JWT",
    "OPENAI_API_KEY"
]

def _read_pdf_file_for_system_context(file_data) -> str:
    """
    Extract text from a system context PDF using pymupdf + pytesseract OCR.

    Replaces the old PyPDF2-based _read_pdf_file path for system context files.
    All pages are extracted; no character truncation is applied here — callers
    apply the MAX_CONTENT_CHARS limit via read_system_context_file_content.
    """
    from app.utils.pdf_extraction_utils import (
        extract_pdf_pages,
        format_pdf_text,
        get_pdf_page_count,
    )
    total_pages = get_pdf_page_count(file_data.content)
    pages = extract_pdf_pages(file_data.content, use_ocr=True)
    return format_pdf_text(pages, file_data.filename, total_pages=total_pages)


def _read_csv_file_for_system_context(file_data) -> str:
    """
    Render a small inline preview of a system-context CSV file.

    System-context CSVs are trusted reference files configured by the agent
    definition (not user uploads). They are bounded by MAX_CONTENT_CHARS at the
    caller level, so we render a compact schema + 20-row preview directly here
    rather than going through the metadata-card path used for chat uploads.
    """
    import pandas as pd
    metadata = extract_csv_metadata(file_data.content, sample_size=20)

    lines = [
        f"File: {file_data.filename}",
        f"Size: {metadata['size_mb']}MB | Rows: ~{metadata['row_count']:,} | Columns: {metadata['column_count']}",
        "",
        "Columns:",
    ]
    for col in metadata["columns"]:
        dtype = metadata["column_types"].get(col, "unknown")
        lines.append(f"  - {col} ({dtype})")

    if metadata["sample_rows"]:
        lines.extend(["", f"Preview (first {len(metadata['sample_rows'])} rows):"])
        df_sample = pd.DataFrame(metadata["sample_rows"])
        lines.append(df_sample.to_string(index=False))

    return "\n".join(lines)


FILE_TYPE_HANDLERS = {
    "csv": _read_csv_file_for_system_context,
    "json": _read_json_file,
    "text": _read_text_file,
    "image": _read_image_file,
    "pdf": _read_pdf_file_for_system_context,
    "docx": _read_docx_file,
}

DEFAULT_PROMPT_FILENAME = "insights_generation_instructions.md"
MAX_CONTENT_CHARS = 50000   # raised from 10,000 — system context PDFs are often large
EXTENDED_IMAGE_LIMIT = 100000
BINARY_PREVIEW_CHARS = 5000

# File type detection mappings
FILE_TYPE_PATTERNS = {
    "csv": {"content_types": ["text/csv"], "extensions": [".csv"]},
    "json": {
        "content_types": ["application/json", "application/x-ipynb+json"],
        "extensions": [".json", ".ipynb"],
    },
    "text": {
        "content_types": ["text/"],
        "extensions": [
            ".txt", ".md", ".log",
            # Code / query languages
            ".sql", ".py", ".r",
            # Config / markup
            ".yaml", ".yml", ".toml", ".xml",
            # Tabular text
            ".tsv",
        ],
    },
    "image": {"content_types": ["image/"], "extensions": [".png", ".jpg", ".jpeg", ".gif", ".webp"]},
    "pdf": {"content_types": ["application/pdf"], "extensions": [".pdf"]},
    "docx": {
        "content_types": [
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
        ],
        "extensions": [".docx", ".doc"],
    },
}


class DatabaseHelper:
    """Handles database operations and session management."""

    @staticmethod
    def execute_with_session(operation):
        """Execute an operation with proper database session management."""
        session_generator = get_session()
        session = next(session_generator)
        try:
            return operation(session)
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

    @staticmethod
    async def get_user_credentials(username: Optional[str]) -> dict[str, str]:
        """
        Retrieve user-specific credentials from vault.

        Args:
            username: Username to create hashed path for vault lookup

        Returns:
            Dictionary of credential environment variables
        """
        credentials = {}

        if not username:
            logger.warning("No username provided!")

        try:
            found_vars = []
            missing_vars = []

            for env_var in CREDENTIAL_ENV_VARS:
                env_value = os.getenv(env_var)
                if env_value and env_value.strip():
                    credentials[env_var] = env_value
                    found_vars.append(env_var)
                else:
                    missing_vars.append(env_var)

            if found_vars:
                logger.info(f"Retrieved credentials for user {username}: {', '.join(found_vars)}")
            if missing_vars:
                logger.warning(f"Missing credentials for user {username}: {', '.join(missing_vars)}")

        except Exception as e:
            logger.exception(f"Error retrieving credentials from environment variables for user {username}: {e}")
            raise

        return credentials

    @staticmethod
    async def get_user_rules(username: Optional[str]) -> str:
        """
        Retrieve user-specific rules from the database.

        Args:
            username: Username to lookup rules for

        Returns:
            User rules content as string, empty if none found
        """
        if not username:
            logger.warning("⚠️ FALLBACK: No username provided for user rules lookup, returning empty rules")
            return ""

        try:
            def _get_rules(session):
                user_rules_repo = UserRulesRepository(session)
                user_rules = user_rules_repo.get_user_rules(username)

                if user_rules and user_rules.rules_content:
                    logger.info(f"Retrieved user rules for {username}")
                    return user_rules.rules_content.strip()
                logger.info(f"No user rules found for {username}")
                return ""

            return DatabaseHelper.execute_with_session(_get_rules)

        except Exception as e:  # noqa: BLE001
            logger.warning(f"Error retrieving user rules for user {username}: {e}")
            return ""



class ToolsetManager:
    """Manages toolset lifecycle operations."""

    @staticmethod
    def _close_toolset_helper(toolset: Any, is_async: bool = False):
        """Helper to close toolset with appropriate method."""
        if not toolset or not hasattr(toolset, 'close'):
            return

        if is_async and asyncio.iscoroutinefunction(toolset.close):
            return toolset.close()  # Return coroutine for awaiting
        else:
            toolset.close()

    @staticmethod
    async def safe_close_toolset(toolset: Any) -> None:
        """Safely close a toolset, handling any exceptions that may occur."""
        if toolset is None:
            return

        try:
            close_operation = ToolsetManager._close_toolset_helper(toolset, is_async=True)
            if close_operation:
                await close_operation
            logger.debug("✅ Toolset closed successfully")
        except asyncio.CancelledError:
            # 🔍 LOGGING: Track cancellations during background cleanup
            error_msg = [
                "=" * 80,
                "🚨 BACKGROUND CLEANUP CANCELLATION: Toolset close was cancelled",
                "🚨 This could indicate client disconnect during background cleanup",
                "🚨 Stack trace at cancellation:",
                traceback.format_exc(),
                "=" * 80
            ]
            logger.error("\n".join(error_msg))
            raise  # Re-raise to maintain cancellation behavior
        except Exception as e:
            logger.warning("⚠️  Error closing toolset: %s", e)

    @staticmethod
    def safe_close_toolset_sync(toolset: Any) -> None:
        """Safely close a toolset synchronously, handling any exceptions that may occur."""
        if toolset is None:
            return

        try:
            ToolsetManager._close_toolset_helper(toolset, is_async=False)
            logger.debug("✅ Toolset closed successfully (sync)")
        except Exception as e:
            logger.warning("⚠️  Error closing toolset (sync): %s", e)


class FileProcessor:
    """Handles file processing and content analysis operations."""

    class MockFileData:
        """Mock file data object for file reading tools."""
        def __init__(self, content: bytes, filename: str, mime_type: str, file_size: int):
            self.content = content
            self.filename = filename
            self.mime_type = mime_type
            self.file_size = file_size

    @staticmethod
    def determine_file_type(file_info) -> str:
        """Determine file type based on content type and filename."""
        content_type = file_info.content_type
        filename = file_info.filename.lower()

        for file_type, patterns in FILE_TYPE_PATTERNS.items():
            # Check content types (exact match or prefix)
            for ct in patterns["content_types"]:
                if content_type == ct or (ct.endswith("/") and content_type.startswith(ct)):
                    return file_type

            # Check file extensions
            if any(filename.endswith(ext) for ext in patterns["extensions"]):
                return file_type

        return "binary"

    @staticmethod
    def read_file_by_type(mock_file, file_type: str) -> str:
        """Read file content based on file type."""
        handler = FILE_TYPE_HANDLERS.get(file_type)
        if handler:
            return handler(mock_file)

        # Handle binary files
        try:
            decoded_content = mock_file.content.decode('utf-8')
            preview_end = "..." if len(decoded_content) > BINARY_PREVIEW_CHARS else ""
            return f"File: {mock_file.filename}\nSize: {mock_file.file_size} bytes\nContent:\n{decoded_content[:BINARY_PREVIEW_CHARS]}{preview_end}"
        except UnicodeDecodeError:
            return f"File: {mock_file.filename}\nSize: {mock_file.file_size} bytes\nType: {mock_file.mime_type}\nNote: Binary file that cannot be displayed as text."

    @staticmethod
    async def read_system_context_file_content(file_content: bytes, file_info, max_chars: int = MAX_CONTENT_CHARS) -> str:
        """
        Read and analyze system context file content using the same logic as file_reader_tool.

        Args:
            file_content: Raw file content bytes
            file_info: File information with filename, content_type, size_bytes, etc.
            max_chars: Maximum characters to include in the output

        Returns:
            Formatted string with file analysis and content
        """
        try:
            # Create mock file data object
            mock_file = FileProcessor.MockFileData(
                content=file_content,
                filename=file_info.filename,
                mime_type=file_info.content_type,
                file_size=file_info.size_bytes
            )

            # Determine file type and read content
            file_type = FileProcessor.determine_file_type(file_info)
            content = FileProcessor.read_file_by_type(mock_file, file_type)

            # Add specific logging for image processing
            if file_type == "image":
                logger.debug(f"Processed image file: {file_info.filename} ({file_info.content_type}) -> {len(content)} chars")
                if "**Image for AI Vision Analysis:**" in content:
                    logger.info(f"Enhanced visual analysis available for system context image: {file_info.filename}")

            # Apply content length limits
            effective_limit = max_chars
            if file_type == "image" and "data:" in content and "base64" in content:
                effective_limit = max(max_chars, EXTENDED_IMAGE_LIMIT)
                logger.debug(f"Extended character limit to {effective_limit} for image with base64 data")

            if len(content) > effective_limit:
                content = content[:effective_limit] + f"\n... (truncated - showing first {effective_limit:,} characters)"

            return content

        except Exception as e:
            logger.warning(f"Error analyzing system context file {file_info.filename}: {e}")
            return f"File: {file_info.filename}\nSize: {file_info.size_bytes} bytes\nType: {file_info.content_type}\nNote: Could not analyze file content - {str(e)}"


class SystemContextManager:
    """Manages system context file operations."""

    @staticmethod
    async def get_context_files_list(agent_name: str, username: Optional[str]) -> tuple[list, bool]:
        """Get list of context files and determine if agent is user-specific."""
        from app.routes.system_prompts import _list_system_context_files

        # Check if this agent type should be user-specific
        from app.apps.chat.registry import chat_app_registry
        app = chat_app_registry.get_app(agent_name)
        is_user_specific = app.is_user_specific() if app else False
        effective_username = username if is_user_specific else None

        try:
            context_files = await _list_system_context_files(agent_name, effective_username)
            return context_files.files, is_user_specific
        except Exception as e:
            logger.warning(f"Could not list system context files for {agent_name}: {e}")
            return [], is_user_specific

    @staticmethod
    async def download_and_process_file(s3_client, agent_name: str, file_info, username: Optional[str]) -> Optional[str]:
        """Download and process a single context file from S3."""
        from app.routes.system_prompts import _get_system_context_s3_key, _get_bucket_name

        try:
            # Get S3 key for the file
            s3_key = _get_system_context_s3_key(agent_name, file_info.filename, username)

            # Download file content from S3
            response = s3_client.get_object(
                Bucket=_get_bucket_name(),
                Key=s3_key
            )

            # Read and analyze content
            file_content = response['Body'].read()
            analyzed_content = await FileProcessor.read_system_context_file_content(file_content, file_info)

            # Format with metadata
            parts = [f"\n\n## Context File: {file_info.filename}"]
            if file_info.uploaded_by:
                parts.append(f"**Uploaded by:** {file_info.uploaded_by}")
            parts.extend(["", analyzed_content, ""])
            formatted_content = "\n".join(parts)
            logger.debug(f"Successfully analyzed and loaded context file: {file_info.filename}")
            return formatted_content

        except ClientError as e:
            logger.warning(f"Could not download context file {file_info.filename}: {e}")
            return None
        except Exception as e:
            logger.warning(f"Error processing context file {file_info.filename}: {e}")
            return None

    @staticmethod
    async def load_system_context_files(agent_type: str, username: str = None) -> str:
        """
        Load system context files for an agent from S3 storage with enhanced file reading capabilities.

        For insights_generation: loads user-specific files
        For other agents: loads shared admin-based files

        Args:
            agent_type: The agent type to load context files for
            username: Username for user-specific context (only used for insights_generation)

        Returns:
            Formatted string containing all context file contents with analysis, or empty string if none
        """
        try:
            from app.routes.system_prompts import _get_s3_client

            agent_name = agent_type

            # Get list of context files and user-specific flag
            all_files, is_user_specific = await SystemContextManager.get_context_files_list(agent_name, username)
            active_files = [f for f in all_files if f.is_active] if all_files else []

            if not active_files:
                logger.debug(f"No active system context files found for agent {agent_name}")
                return ""

            # Log file discovery
            user_context = f"user-specific for: {username}" if is_user_specific else "shared admin files"
            logger.info(f"Found {len(active_files)} active system context files for agent {agent_name} ({user_context}) (out of {len(all_files)} total)")

            # Process all active files
            s3_client = _get_s3_client()
            effective_username = username if is_user_specific else None
            context_content_parts = []
            for file_info in active_files:
                content = await SystemContextManager.download_and_process_file(s3_client, agent_name, file_info, effective_username)
                if content:
                    context_content_parts.append(content)

            if not context_content_parts:
                logger.warning(f"No readable context files found for agent {agent_name}")
                return ""

            # Combine all context files with header
            header = "\n\nSYSTEM CONTEXT FILES:\nThe following files have been uploaded to provide additional context for this agent. Each file has been analyzed and its content is provided below:"
            footer = "\n\nPlease use the information from these context files to inform your responses and analysis. The files may contain various data types including text documents, CSV data, PDFs, images, and other formats - all have been processed to extract their relevant content."
            full_context = header + "".join(context_content_parts) + footer

            logger.info(f"Successfully loaded and analyzed {len(context_content_parts)} context files for agent {agent_name} ({user_context})")
            return full_context

        except Exception as e:
            logger.error(f"Error loading system context files for agent {agent_type}: {e}")
            return ""



class InstructionBuilder:
    """Static utility class for assembling agent instructions from multiple sources."""

    @staticmethod
    def create_instruction_template(title: str, points: list[str]) -> str:
        """Create a formatted instruction template."""
        return f"\n\n### {title}\n" + "\n".join(f"- {point}" for point in points)

    @staticmethod
    def get_system_context_instructions(agent_type: str) -> str:
        """Get system context instructions with the correct agent name."""
        agent_name = agent_type
        points = [
            "You have access to system context files that have been uploaded specifically for this agent type to provide additional domain knowledge",
            "**IMPORTANT**: These files are automatically loaded and analyzed when you start - their content is already included in your context above",
            f'Only use **refresh_system_context** with the agent name **"{agent_name}"** if you need to check for newly uploaded files or get updated content',
            f'Use **list_system_context_files** with the agent name **"{agent_name}"** to see what context files are available without loading their full content',
            "System context files may contain domain-specific information, documentation, examples, or reference materials relevant to your analysis tasks",
            '**VISUAL CONTENT ANALYSIS**: If any system context files are images (PNG, JPEG, etc.), they include base64 data for vision analysis. When you see "**Image for AI Vision Analysis:**" followed by a data URL, you should analyze the visual content and describe what you see in the image',
            "Always consider information from system context files when providing responses - they represent important contextual knowledge for this agent",
            "If users ask about your capabilities or context, mention any relevant system context files that inform your responses",
            "**OPTIMIZATION**: Since context files are pre-loaded, prioritize using the existing context over calling refresh_system_context unless you suspect new files were uploaded",
            f'**IMPORTANT**: When calling system context tools, always use the agent name **"{agent_name}"** (not aliases like "data_analysis", "adk", "root_cause_analysis", "general", etc.)'
        ]
        return InstructionBuilder.create_instruction_template("System Context Files", points)

    @staticmethod
    def get_visualization_instructions() -> str:
        """Get Python visualization instructions template."""
        return InstructionBuilder.create_instruction_template("Python Visualization Instructions", [
            "**VISUALIZATION TOOL OUTPUT**: When you call python_visualization, the tool will return an S3 URL or path. You MUST include this exact output in your final response. DO NOT just say \"chart created\" - include the actual tool output so the image displays.",
            "If the user requests a chart or graph, call **python_visualization** after fetching the data.",
            "**IMPORTANT**: When using **python_visualization**, you MUST include the exact tool output in your final response. DO NOT summarize or paraphrase the tool output - include it verbatim so the image displays properly.",
            "**VISUALIZATION WORKFLOW**:\n  1. Call the python_visualization tool\n  2. Wait for the tool to return the S3 URL or path\n  3. Include the exact tool output in your response\n  4. Add your analysis and insights AFTER the tool output",
            "**CHART TYPE SELECTION**: Choose the appropriate chart type based on the data:\n  - `bar`/`stacked_bar`: Category comparisons\n  - `line`/`area`/`stacked_area`: Time series and trends\n  - `scatter`/`bubble`: Correlations and relationships\n  - `pie`: Proportions (max 7 slices)\n  - `histogram`/`box`: Distributions\n  - `heatmap`: Matrix patterns\n  - `waterfall`: Sequential cumulative changes\n  - `funnel`: Stage-based conversions\n  - `radar`/`polar`: Multi-variable comparisons\n  - `sankey`: Flow relationships\n  - `choropleth`: Geographic/regional maps\n  - `candlestick`: Financial OHLC data\n  - `indicator`: Dashboard KPIs",
            "**COLOR SCHEME SELECTION**: Use the `color_scheme` parameter to match the context:\n  - `modern` (default): General dashboards\n  - `professional`: Executive/formal presentations\n  - `vibrant`: Marketing/engagement content\n  - `ocean`/`forest`: Environmental data\n  - `pastel`: Healthcare/wellness\n  - `monochrome`: Print/accessibility\n  - Match user's color preferences when specified (e.g., 'blue theme' → `ocean`)"
        ])

    @staticmethod
    def format_user_rules(user_rules: str) -> str:
        """Format user rules section."""
        if not user_rules:
            return ""
        return f"""

ADDITIONAL USER PREFERENCES AND RULES:
{user_rules}

Please follow these user-specific preferences and rules in addition to the standard instructions above."""

    @staticmethod
    def format_mcp_instructions(mcp_instructions: str) -> str:
        """Format MCP instructions section."""
        if not mcp_instructions:
            return ""
        return f"""

MCP INSTRUCTIONS:
{mcp_instructions}

Please follow these MCP-specific instructions in addition to the standard instructions above."""

    @staticmethod
    def format_skills_instructions(skills_instructions: str) -> str:
        """
        Format skills instructions section.
        
        Skills are modular instruction enhancements that can be conditionally loaded.
        This method wraps skill content in a consistent format.
        
        Args:
            skills_instructions: Raw skill instructions from SkillsInstructionService
            
        Returns:
            Formatted skills section with header, or empty string if no skills
        """
        if not skills_instructions:
            return ""
        return f"""

{skills_instructions}

Please apply these skill-specific instructions when they are relevant to the user's query."""

    @staticmethod
    def build_instruction(
        agent_type: str,
        username: Optional[str],
        base_instruction: str,
        system_context: str = "",
        user_rules: str = "",
        mcp_instructions: str = "",
        skills_instructions: str = "",
        include_visualization: bool = True
    ) -> str:
        """
        Build complete agent instruction from components.

        Args:
            agent_type: Agent type for context-specific instructions
            username: Username for logging context
            base_instruction: Base agent instruction (required)
            system_context: System context files content
            user_rules: User-specific rules
            mcp_instructions: MCP instructions
            skills_instructions: Skills instructions (modular enhancements)
            include_visualization: Whether to include visualization instructions

        Returns:
            Complete instruction string
        """
        sections = []
        section_types = []

        # Add base instruction (required)
        if base_instruction:
            sections.append(base_instruction.strip())
            section_types.append("base")

        # Add system context instructions (always)
        system_context_instructions = InstructionBuilder.get_system_context_instructions(agent_type)
        sections.append(system_context_instructions)
        section_types.append("system_context_instructions")

        # Add system context content if available
        if system_context:
            sections.append(system_context)
            section_types.append("system_context_content")
            logger.info(f"Added system context files for agent/user: {agent_type}/{username}")
        else:
            logger.info(f"Added system context instructions for agent: {agent_type} - no content files available")

        # Add user rules if provided
        formatted_user_rules = InstructionBuilder.format_user_rules(user_rules)
        if formatted_user_rules:
            sections.append(formatted_user_rules)
            section_types.append("user_rules")
            logger.info(f"Added user rules for agent/user: {agent_type}/{username}")

        # Add MCP instructions if provided
        formatted_mcp = InstructionBuilder.format_mcp_instructions(mcp_instructions)
        if formatted_mcp:
            sections.append(formatted_mcp)
            section_types.append("mcp_instructions")
            logger.info(f"Added MCP instructions for agent/user: {agent_type}/{username}")

        # Add skills instructions if provided
        formatted_skills = InstructionBuilder.format_skills_instructions(skills_instructions)
        if formatted_skills:
            sections.append(formatted_skills)
            section_types.append("skills_instructions")
            skills_size = len(skills_instructions)
            logger.info("="*80)
            logger.info(f"🎯 SKILLS INJECTED INTO SYSTEM PROMPT")
            logger.info(f"   Agent: {agent_type}")
            logger.info(f"   User: {username}")
            logger.info(f"   Skills content size: {skills_size} characters (~{skills_size//4} tokens)")
            logger.info("="*80)

        # Add visualization instructions if requested
        if include_visualization:
            sections.append(InstructionBuilder.get_visualization_instructions())
            section_types.append("visualization_instructions")

        # Build final instruction
        if not sections:
            logger.warning("No instruction sections to build")
            return ""

        instruction = "".join(sections)
        
        # Enhanced logging for instruction assembly
        logger.info("="*80)
        logger.info(f"📋 FINAL SYSTEM PROMPT ASSEMBLED")
        logger.info(f"   Total size: {len(instruction)} characters (~{len(instruction)//4} tokens)")
        logger.info(f"   Sections included: {section_types}")
        
        # Show breakdown by section
        section_breakdown = []
        if "base" in section_types:
            section_breakdown.append("Base instructions")
        if "skills_instructions" in section_types:
            section_breakdown.append("✨ SKILLS (modular enhancements)")
        if "mcp_instructions" in section_types:
            section_breakdown.append("MCP tools")
        if "visualization_instructions" in section_types:
            section_breakdown.append("Visualization")
        
        logger.info(f"   Composition: {' + '.join(section_breakdown)}")
        logger.info("="*80)
        
        return instruction


class PromptLoader:
    """Handles prompt loading and system prompt override operations."""

    @staticmethod
    async def try_system_prompt_override(agent_name: str, username: Optional[str]) -> Optional[str]:
        """Try to get system prompt override from database."""
        try:
            def _get_override(session):
                repository = SystemPromptOverrideRepository(session)
                override = repository.get_override(agent_name, username)
                return override.content.strip() if override else None

            result = DatabaseHelper.execute_with_session(_get_override)
            if result:
                logger.info(f"Loaded agent instructions from system prompt override for: {agent_name}")
            return result

        except Exception as e:
            logger.warning(f"Could not check for system prompt override for {agent_name}: {e}")
            return None

    @staticmethod
    async def read_prompt_file(file_path: Path) -> str:
        """Read content from a prompt file."""
        async with aiofiles.open(file_path, encoding="utf-8") as f:
            return (await f.read()).strip()

    @staticmethod
    async def load_base_instruction(
        current_file_path: Path,
        agent_type: str,
        username: Optional[str] = None,
        app_type: Optional[str] = None,
    ) -> str:
        """
        Load the base agent instruction, checking for system prompt overrides first,
        then falling back to prompt files with fallback logic.

        Args:
            current_file_path: Path to the current file for resolving prompt file location
            agent_type: Agent name string to determine which instruction template to load
            username: Username for checking user-specific overrides
            app_type: Optional application type ('chat' or 'non_chat') to determine prompt location

        Returns:
            Base instruction content as string
        """
        agent_name = agent_type

        # Determine prompt file paths
        prompt_filename = agent_service.get_prompt_filename(agent_type) or f"{agent_type}_instructions.md"

        # Explicit Context Resolution:
        # If app_type is provided, we only look in that specific directory.
        # Otherwise, we fallback to the "guessing" search path for backward compatibility.
        if app_type:
            prompt_file_path = (
                current_file_path.parent.parent
                / "apps"
                / app_type
                / "prompts"
                / prompt_filename
            )
            default_prompt_path = (
                current_file_path.parent.parent
                / "apps"
                / app_type
                / "prompts"
                / DEFAULT_PROMPT_FILENAME
            )

            # Fallback to legacy path only if the explicit path doesn't exist at all
            if not prompt_file_path.exists():
                logger.warning(
                    "Prompt file not found in explicit %s path: %s. Falling back to legacy.",
                    app_type,
                    prompt_file_path,
                )
                prompt_file_path = current_file_path.parent / "prompts" / prompt_filename
                default_prompt_path = (
                    current_file_path.parent / "prompts" / DEFAULT_PROMPT_FILENAME
                )
        else:
            # Guessing search path logic (legacy/ambiguous mode)
            non_chat_prompt_path = (
                current_file_path.parent.parent / "apps" / "non_chat" / "prompts" / prompt_filename
            )
            chat_prompt_file_path = (
                current_file_path.parent.parent / "apps" / "chat" / "prompts" / prompt_filename
            )
            old_prompt_file_path = current_file_path.parent / "prompts" / prompt_filename

            non_chat_default_path = (
                current_file_path.parent.parent / "apps" / "non_chat" / "prompts" / DEFAULT_PROMPT_FILENAME
            )
            chat_default_prompt_path = (
                current_file_path.parent.parent / "apps" / "chat" / "prompts" / DEFAULT_PROMPT_FILENAME
            )
            old_default_prompt_path = (
                current_file_path.parent / "prompts" / DEFAULT_PROMPT_FILENAME
            )

            if non_chat_prompt_path.exists():
                prompt_file_path = non_chat_prompt_path
                default_prompt_path = (
                    non_chat_default_path
                    if non_chat_default_path.exists()
                    else chat_default_prompt_path
                )
            elif chat_prompt_file_path.exists():
                prompt_file_path = chat_prompt_file_path
                default_prompt_path = chat_default_prompt_path
            else:
                prompt_file_path = old_prompt_file_path
                default_prompt_path = (
                    old_default_prompt_path
                    if old_default_prompt_path.exists()
                    else chat_default_prompt_path
                )

        # Check for system prompt override in database first (applies to all agents)
        override_content = await PromptLoader.try_system_prompt_override(agent_name, username)
        if override_content:
            return override_content

        # Fall back to prompt files
        try:
            content = await PromptLoader.read_prompt_file(prompt_file_path)
            logger.info("Loaded agent instructions from prompt file: %s", prompt_file_path)
            return content

        except FileNotFoundError:
            if prompt_file_path != default_prompt_path:
                logger.warning(
                    "Agent-specific prompt file not found: %s. Falling back to default: %s",
                    prompt_file_path, default_prompt_path
                )
                try:
                    content = await PromptLoader.read_prompt_file(default_prompt_path)
                    logger.info("Loaded default agent instructions from: %s", default_prompt_path)
                    return content
                except FileNotFoundError:
                    pass  # Fall through to DB-agent fallback below

            # Graceful fallback for DB-created agents with no prompt file on disk
            from app.apps.registry import portal_registry
            app = portal_registry.get_app(agent_name)
            if app:
                logger.warning(
                    "No prompt file found for agent '%s'. "
                    "Consider adding a system_prompt_override in the database.",
                    agent_name
                )
                return f"You are {app.get_app_name()}, an AI assistant. Please help the user with their request."

            raise FileNotFoundError(f"No prompt file or database override found for agent: {agent_name}")

        except Exception as e:
            logger.exception("Error reading prompt file %s: %s", prompt_file_path, e)
            raise




async def load_mcp_instructions_section(
    current_file_path: Path,
    enabled_mcp_servers: Optional[list[str]],
    session_id: Optional[str] = None,
    mcp_ranking: Optional[list[dict]] = None,
    tool_selections: Optional[dict[str, list[str]]] = None
) -> str:
    """Load MCP instructions for enabled servers with user tool selections."""
    if not enabled_mcp_servers:
        logger.warning("⚠️ FALLBACK: No enabled MCP servers provided, returning empty instructions")
        return ""

    try:
        from app.agents.mcp_selector import load_available_mcp_instructions
        config_dir_path = current_file_path.parent / "config"
        return await load_available_mcp_instructions(
            config_dir_path, enabled_mcp_servers, session_id, mcp_ranking, tool_selections
        )
    except Exception as e:
        logger.warning(f"Failed to load MCP instructions: {e}")
        return ""


async def load_skills_instructions_section(
    selected_skill_ids: Optional[list[str]],
    username: Optional[str] = None,
    metadata_only: bool = True
) -> str:
    """
    Load skills instructions for selected skills with progressive disclosure support.
    
    This function provides a clean interface for loading skill instructions
    with proper error handling and logging. Supports two modes:
    
    **Progressive Disclosure Mode** (metadata_only=True, default):
    - Loads only skill metadata (~100 tokens per skill)
    - Agent uses load_skill_content tool to fetch full instructions on-demand
    - Follows Anthropic's Agent Skills Level 1 architecture
    - Recommended for production use
    
    **Full Content Mode** (metadata_only=False):
    - Loads complete skill instructions at startup
    - All content available immediately in context
    - Higher token cost but no additional tool calls needed
    - Useful for testing or when full context is required upfront
    
    Args:
        selected_skill_ids: List of skill IDs to load (can be None or empty)
        username: Optional username for logging context
        metadata_only: If True, use progressive disclosure (default: True)
        
    Returns:
        Formatted skills instructions string, or empty string if:
        - No skills selected
        - All skills fail to load
        - Service encounters errors
        
    Design:
        - Fail-safe: Returns empty string on errors (agent continues without skills)
        - Loosely coupled: Uses dependency injection via service
        - Modular: Skills are independent of other instruction components
    """
    if not selected_skill_ids:
        logger.info(f"ℹ️ No skills selected for user: {username or 'anonymous'} - using base prompt only")
        return ""
    
    try:
        from app.agents.services.skills_instruction_service import get_skills_instruction_service
        
        logger.info("")
        logger.info("╔" + "═"*78 + "╗")
        logger.info("║" + " "*25 + "SKILLS LOADING PHASE" + " "*33 + "║")
        logger.info("╚" + "═"*78 + "╝")
        
        service = get_skills_instruction_service()
        skills_instructions = await service.load_skills_instructions(
            skill_ids=selected_skill_ids,
            username=username,
            metadata_only=metadata_only
        )
        
        if skills_instructions:
            logger.info(f"✅ Skills loading completed successfully for user '{username or 'anonymous'}'")
        else:
            logger.warning(f"⚠️ Skills loading failed - agent will use base prompt only")
        
        return skills_instructions
        
    except Exception as e:
        logger.error("="*80)
        logger.error(f"❌ CRITICAL ERROR IN SKILLS LOADING")
        logger.error(f"   User: {username or 'anonymous'}")
        logger.error(f"   Error: {e}")
        logger.error(f"   Fallback: Agent will continue without skills")
        logger.error("="*80, exc_info=True)
        return ""  # Fail-safe: agent continues without skills


async def load_agent_instruction(
    current_file_path: Path,
    username: Optional[str],
    agent_type: str = "insights_generation",
    enabled_mcp_servers: Optional[list[str]] = None,
    session_id: Optional[str] = None,
    mcp_ranking: Optional[list[dict]] = None,
    tool_selections: Optional[dict[str, list[str]]] = None,
    selected_skills: Optional[list[str]] = None,
    app_type: Optional[str] = None,
) -> str:
    """
    Load and build the complete agent instruction from multiple sources.

    This function orchestrates the loading of different instruction components
    and combines them using the InstructionBuilder for clean assembly.

    Args:
        current_file_path: Path to the current file for resolving prompt file location
        username: Username to lookup user-specific rules for
        agent_type: Type of agent to determine which instruction template to load
        enabled_mcp_servers: List of enabled MCP server names for including relevant MCP instructions
        session_id: Session ID for authentication when checking MCP availability
        mcp_ranking: Ranking information for enabled MCPs with id and rank fields
        tool_selections: Optional dictionary mapping server names to selected tool names
        selected_skills: Optional list of skill IDs to load and inject
        app_type: Optional application type ('chat' or 'non_chat') to determine prompt location

    Returns:
        Complete instruction string combining all available instruction sources with filtered tools
    """
    logger.debug(f"Loading agent instruction for {agent_type}, user: {username}")

    # Load base instruction (required)
    try:
        base_instruction = await PromptLoader.load_base_instruction(
            current_file_path, agent_type, username, app_type=app_type
        )
    except Exception as e:
        logger.error(f"Failed to load base instruction: {e}")
        raise  # Base instruction is required, so we re-raise

    # Load system context (optional)
    try:
        system_context = await SystemContextManager.load_system_context_files(agent_type, username)
    except Exception as e:
        logger.warning(f"Failed to load system context for {agent_type}: {e}")
        system_context = ""

    # Load user rules (optional)
    try:
        user_rules = await DatabaseHelper.get_user_rules(username)
    except Exception as e:
        logger.warning(f"Failed to load user rules for {username}: {e}")
        user_rules = ""

    # Load MCP instructions (optional)
    mcp_instructions = await load_mcp_instructions_section(
        current_file_path, enabled_mcp_servers, session_id, mcp_ranking, tool_selections
    )

    # Load skills instructions with progressive disclosure (Level 1: metadata only)
    # Full instructions loaded on-demand via load_skill_content tool (Level 2)
    skills_instructions = await load_skills_instructions_section(
        selected_skills, username, metadata_only=True
    )

    # Build and return the final instruction
    return InstructionBuilder.build_instruction(
        agent_type=agent_type,
        username=username,
        base_instruction=base_instruction,
        system_context=system_context,
        user_rules=user_rules,
        mcp_instructions=mcp_instructions,
        skills_instructions=skills_instructions,
        include_visualization=True
    )


def setup_openai_api_key(credentials: dict[str, str]) -> None:
    """
    Set OpenAI API key in environment if available in credentials.

    Args:
        credentials: Dictionary of user credentials
    """
    if credentials.get("OPENAI_API_KEY"):
        os.environ["OPENAI_API_KEY"] = credentials["OPENAI_API_KEY"]
        logger.info("Set OPENAI_API_KEY environment variable from vault credentials")
    else:
        logger.warning("OPENAI_API_KEY not found in vault credentials")
