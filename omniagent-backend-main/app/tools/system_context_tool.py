"""
System Context Tool for LangGraph Agents

This tool allows agents to dynamically refresh and access their system context files
during conversations, enabling them to use the latest uploaded context content.
"""

import logging
from typing import List, Optional

from langchain_core.tools import tool

from app.agents.agent_utils import SystemContextManager
from app.services.agent_service import agent_service

logger = logging.getLogger(__name__)


@tool
async def refresh_system_context(agent_name: str) -> str:
    """
    Refresh and retrieve the latest system context files for the current agent with enhanced file analysis.

    This tool now provides intelligent content analysis for various file types including:
    - Text files: Full content analysis
    - CSV files: Statistical analysis, data types, and preview
    - PDF files: Text extraction and content summary
    - Image files: Metadata analysis and description
    - JSON files: Structured data parsing
    - Word documents: Content extraction
    - Other files: Intelligent content detection and analysis

    Use this tool when you need to:
    - Check for newly uploaded context files
    - Access analyzed content from existing context files
    - Get detailed insights about uploaded data and documents

    Args:
        agent_name: The name of the agent to refresh context for (e.g., 'finsight', 'insights_generation')

    Returns:
        String containing all available system context files with analyzed content, or a message if no context files exist
    """
    try:
        # Validate agent name
        if not agent_service.exists(agent_name):
            return f"Invalid agent name: {agent_name}. Please use a valid agent name like 'finsight', 'insights_generation', etc."

        # Check if there are any files at all first to avoid unnecessary processing
        from app.routes.system_prompts import _list_system_context_files
        try:
            all_files = await _list_system_context_files(agent_name)
            if not all_files.files:
                return f"No system context files found for agent '{agent_name}'. You can ask users to upload context files through the agent settings if additional context would be helpful."

            active_files = [f for f in all_files.files if f.is_active]
            if not active_files:
                return f"No active system context files for agent '{agent_name}'. There are {len(all_files.files)} files uploaded, but none are currently selected/active. Ask users to enable files through the agent settings if context is needed."
        except:
            # Fall back to loading if listing fails
            pass

        # Load the latest system context files (only active ones)
        # Note: For insights_generation, this should be user-specific, but tools don't have access to username yet
        # TODO: Implement username context passing for tools
        context_content = await SystemContextManager.load_system_context_files(agent_type)

        if context_content:
            logger.info(f"Successfully refreshed system context for agent: {agent_name}")
            return f"📋 **REFRESHED SYSTEM CONTEXT** - Latest active context files loaded with enhanced analysis:\n{context_content}"
        # This should rarely happen since we checked above
        logger.warning(f"No context content loaded for agent {agent_name} despite having files")
        return f"No active system context files could be loaded for agent '{agent_name}'. This may be due to file access issues or all files being inactive."

    except Exception as e:
        error_msg = f"Error refreshing system context for agent {agent_name}: {e}"
        logger.error(error_msg)
        return f"Unable to refresh system context: {error_msg}"


@tool
async def list_system_context_files(agent_name: str) -> str:
    """
    List all system context files available for the current agent without loading their full content.

    Use this tool to:
    - Get a quick overview of available context files
    - Check file metadata (names, sizes, types)
    - Determine if you need to call refresh_system_context for full content

    Args:
        agent_name: The name of the agent to list context files for

    Returns:
        String listing all available context files with metadata, or a message if no files exist
    """
    try:
        # Import S3 functions from system_prompts module
        from app.routes.system_prompts import _list_system_context_files

        # Validate agent name
        if not agent_service.exists(agent_name):
            return f"Invalid agent name: {agent_name}. Please use a valid agent name."

        # List context files
        # Note: For insights_generation, this should be user-specific, but tools don't have access to username yet
        # TODO: Implement username context passing for tools
        context_files = await _list_system_context_files(agent_name)

        if not context_files.files:
            return f"No system context files found for agent '{agent_name}'."

        # Filter to only active (selected) files
        active_files = [file_info for file_info in context_files.files if file_info.is_active]

        if not active_files:
            total_files = len(context_files.files)
            return f"No active system context files for agent '{agent_name}'. There are {total_files} files uploaded, but none are currently selected/active. Ask users to enable files through the agent settings if context is needed."

        # Calculate active files size
        active_size = sum(file_info.size_bytes for file_info in active_files)

        # Format file list (only active files)
        file_list = [f"📁 **Active System Context Files for {agent_name.title()}** ({len(active_files)} active files, {active_size:,} bytes total)\n"]

        for i, file_info in enumerate(active_files, 1):
            file_list.append(f"{i}. **{file_info.filename}**")
            if file_info.uploaded_by:
                file_list.append(f"   - Uploaded by: {file_info.uploaded_by}")
            file_list.append(f"   - Type: {file_info.content_type}")
            file_list.append(f"   - Size: {file_info.size_bytes:,} bytes")
            file_list.append(f"   - Modified: {file_info.last_modified}")

            # Add hint about content type and enhanced reading capabilities
            if file_info.content_type.startswith("text/") or file_info.content_type == "application/json":
                file_list.append("   - 📄 Text content available with full analysis via refresh_system_context")
            elif file_info.content_type == "text/csv" or file_info.filename.lower().endswith(".csv"):
                file_list.append("   - 📊 CSV data with statistics and preview available via refresh_system_context")
            elif file_info.content_type.startswith("image/"):
                file_list.append("   - 🖼️ Image file with metadata analysis available via refresh_system_context")
            elif file_info.content_type == "application/pdf":
                file_list.append("   - 📑 PDF document with text extraction available via refresh_system_context")
            elif file_info.content_type in ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/msword"]:
                file_list.append("   - 📄 Word document available via refresh_system_context")
            else:
                file_list.append("   - 📦 File with intelligent content analysis available via refresh_system_context")
            file_list.append("")

        result = "\n".join(file_list)
        logger.info(f"Listed {len(active_files)} active context files for agent: {agent_name} (out of {len(context_files.files)} total)")
        return result

    except Exception as e:
        error_msg = f"Error listing system context files for agent {agent_name}: {e}"
        logger.error(error_msg)
        return f"Unable to list system context files: {error_msg}"


def create_user_specific_system_context_tools(username: Optional[str], agent_type: str) -> List:
    """
    Create system context tools with appropriate user filtering based on agent type.

    - insights_generation: User-specific files (each user sees only their own uploads)
    - All other agents: Shared admin-based files (all users see the same files)

    Args:
        username: The username for user-specific filtering (only used for insights_generation)
        agent_type: The agent name string to determine if user-specific filtering is needed

    Returns:
        List of system context tools with appropriate user filtering
    """
    # Check if this agent type should be user-specific
    is_user_specific = agent_service.is_user_specific(agent_type)

    # Only use username for user-specific agents (insights_generation)
    effective_username = username if is_user_specific else None
    @tool
    async def refresh_system_context_with_user(agent_name: str) -> str:
        """
        Refresh and retrieve the latest system context files for the current agent with enhanced file analysis and user context.

        This tool now provides intelligent content analysis for various file types including:
        - Text files: Full content analysis
        - CSV files: Statistical analysis, data types, and preview
        - PDF files: Text extraction and content summary
        - Image files: Metadata analysis and description
        - JSON files: Structured data parsing
        - Word documents: Content extraction
        - Other files: Intelligent content detection and analysis

        Use this tool when you need to:
        - Check for newly uploaded context files
        - Access analyzed content from existing context files
        - Get detailed insights about uploaded data and documents

        Args:
            agent_name: The name of the agent to refresh context for (e.g., 'finsight', 'insights_generation')

        Returns:
            String containing all available system context files with analyzed content, or a message if no context files exist
        """
        try:
            # Validate agent name
            if not agent_service.exists(agent_name):
                return f"Invalid agent name: {agent_name}. Please use a valid agent name like 'finsight', 'insights_generation', etc."

            # Load the latest system context files (only active ones) with appropriate user context
            context_content = await SystemContextManager.load_system_context_files(agent_name, effective_username)

            if context_content:
                if is_user_specific:
                    logger.info(f"Successfully refreshed system context for agent: {agent_name} (user-specific for: {username})")
                else:
                    logger.info(f"Successfully refreshed system context for agent: {agent_name} (shared admin files)")
                return f"Successfully refreshed system context. Here are the latest ACTIVE context files:\n{context_content}"
            # Check if there are any files at all vs just none active
            from app.routes.system_prompts import _list_system_context_files
            try:
                all_files = await _list_system_context_files(agent_name, effective_username)
                if all_files.files:
                    return f"No active system context files for agent '{agent_name}'. There are {len(all_files.files)} files uploaded, but none are currently selected/active. Ask users to enable files through the agent settings if context is needed."
                return f"No system context files found for agent '{agent_name}'. You can ask users to upload context files through the agent settings if additional context would be helpful."
            except:
                return f"No system context files found for agent '{agent_name}'. You can ask users to upload context files through the agent settings if additional context would be helpful."

        except Exception as e:
            error_msg = f"Error refreshing system context for agent {agent_name}: {e}"
            logger.error(error_msg)
            return f"Unable to refresh system context: {error_msg}"

    @tool
    async def list_system_context_files_with_user(agent_name: str) -> str:
        """
        List all system context files available for the current agent without loading their full content with user context.

        Use this tool to:
        - Get a quick overview of available context files
        - Check file metadata (names, sizes, types, uploaders)
        - Determine if you need to call refresh_system_context for full content

        Args:
            agent_name: The name of the agent to list context files for

        Returns:
            String listing all available context files with metadata, or a message if no files exist
        """
        try:
            # Import S3 functions from system_prompts module
            from app.routes.system_prompts import _list_system_context_files

            # Validate agent name
            if not agent_service.exists(agent_name):
                return f"Invalid agent name: {agent_name}. Please use a valid agent name."

            # List context files with appropriate user context
            context_files = await _list_system_context_files(agent_name, effective_username)

            if not context_files.files:
                return f"No system context files found for agent '{agent_name}'."

            # Separate active and inactive files
            active_files = [file_info for file_info in context_files.files if file_info.is_active]
            inactive_files = [file_info for file_info in context_files.files if not file_info.is_active]

            file_list = []

            # Always show the summary first
            total_files = len(context_files.files)
            active_count = len(active_files)
            inactive_count = len(inactive_files)

            file_list.append(f"📁 **System Context Files for {agent_name.title()}** ({total_files} total: {active_count} active, {inactive_count} inactive)")
            file_list.append("")

            if active_files:
                # Calculate active files size
                active_size = sum(file_info.size_bytes for file_info in active_files)
                file_list.append(f"🟢 **Active Files** ({active_count} files, {active_size:,} bytes total):")

                for i, file_info in enumerate(active_files, 1):
                    file_list.append(f"   {i}. **{file_info.filename}**")
                    if file_info.uploaded_by:
                        file_list.append(f"      - Uploaded by: {file_info.uploaded_by}")
                    file_list.append(f"      - Type: {file_info.content_type}")
                    file_list.append(f"      - Size: {file_info.size_bytes:,} bytes")
                    file_list.append(f"      - Modified: {file_info.last_modified}")

                    # Add hint about content type and enhanced reading capabilities
                    if file_info.content_type.startswith("text/") or file_info.content_type == "application/json":
                        file_list.append("      - 📄 Text content available with full analysis via refresh_system_context")
                    elif file_info.content_type == "text/csv" or file_info.filename.lower().endswith(".csv"):
                        file_list.append("      - 📊 CSV data with statistics and preview available via refresh_system_context")
                    elif file_info.content_type.startswith("image/"):
                        file_list.append("      - 🖼️ Image file with metadata analysis available via refresh_system_context")
                    elif file_info.content_type == "application/pdf":
                        file_list.append("      - 📑 PDF document with text extraction available via refresh_system_context")
                    elif file_info.content_type in ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/msword"]:
                        file_list.append("      - 📄 Word document available via refresh_system_context")
                    else:
                        file_list.append("      - 📦 File with intelligent content analysis available via refresh_system_context")
                    file_list.append("")
            else:
                file_list.append("🟢 **Active Files**: None")
                file_list.append("")

            if inactive_files:
                # Calculate inactive files size
                inactive_size = sum(file_info.size_bytes for file_info in inactive_files)
                file_list.append(f"🔴 **Inactive Files** ({inactive_count} files, {inactive_size:,} bytes total):")

                for i, file_info in enumerate(inactive_files, 1):
                    file_list.append(f"   {i}. **{file_info.filename}**")
                    if file_info.uploaded_by:
                        file_list.append(f"      - Uploaded by: {file_info.uploaded_by}")
                    file_list.append(f"      - Type: {file_info.content_type}")
                    file_list.append(f"      - Size: {file_info.size_bytes:,} bytes")
                    file_list.append(f"      - Modified: {file_info.last_modified}")
                    file_list.append("      - Status: Can be activated through settings")
                    file_list.append("")
            else:
                file_list.append("🔴 **Inactive Files**: None")
                file_list.append("")

            if not active_files and not inactive_files:
                return f"📁 **System Context Files for {agent_name.title()}**\n\nNo system context files found for agent '{agent_name}'."

            if not active_files:
                file_list.append("💡 **Note**: No files are currently active. Enable files through the agent settings to load them as context.")

            result = "\n".join(file_list)
            if is_user_specific:
                logger.info(f"Listed {active_count} active and {inactive_count} inactive context files for agent: {agent_name} (user-specific for: {username}) (total: {total_files})")
            else:
                logger.info(f"Listed {active_count} active and {inactive_count} inactive context files for agent: {agent_name} (shared admin files) (total: {total_files})")
            return result

        except Exception as e:
            error_msg = f"Error listing system context files for agent {agent_name}: {e}"
            logger.error(error_msg)
            return f"Unable to list system context files: {error_msg}"

    # Set proper names for the tools
    refresh_system_context_with_user.name = "refresh_system_context"
    list_system_context_files_with_user.name = "list_system_context_files"

    return [refresh_system_context_with_user, list_system_context_files_with_user]
