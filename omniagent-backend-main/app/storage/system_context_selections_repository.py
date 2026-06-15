"""
Repository for managing system context file selections.

This module handles database operations for tracking which system context files
are active/selected for each agent.
"""

import logging
from typing import Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class SystemContextSelectionsRepository:
    """Repository for managing system context file selections."""

    def __init__(self, session: Session):
        self.session = session

    def get_file_selections(self, agent_name: str) -> Dict[str, bool]:
        """
        Get all file selections for an agent.
        
        Args:
            agent_name: The agent name to get selections for
            
        Returns:
            Dictionary mapping filename to is_active status
        """
        try:
            result = self.session.execute(
                text("""
                    SELECT filename, is_active
                    FROM system_context_file_selections
                    WHERE agent_name = :agent_name
                """),
                {"agent_name": agent_name}
            )

            return {row.filename: row.is_active for row in result}

        except SQLAlchemyError as e:
            logger.error(f"Error getting file selections for agent {agent_name}: {e}")
            return {}

    def set_file_selection(self, agent_name: str, filename: str, is_active: bool, updated_by: Optional[str] = None) -> bool:
        """
        Set the selection status for a specific file.
        
        Args:
            agent_name: The agent name
            filename: The filename
            is_active: Whether the file should be active
            updated_by: Username of who made the change
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Use UPSERT (INSERT ... ON CONFLICT) to handle both insert and update
            self.session.execute(
                text("""
                    INSERT INTO system_context_file_selections (agent_name, filename, is_active, updated_by)
                    VALUES (:agent_name, :filename, :is_active, :updated_by)
                    ON CONFLICT (agent_name, filename)
                    DO UPDATE SET
                        is_active = EXCLUDED.is_active,
                        updated_by = EXCLUDED.updated_by,
                        updated_at = CURRENT_TIMESTAMP
                """),
                {
                    "agent_name": agent_name,
                    "filename": filename,
                    "is_active": is_active,
                    "updated_by": updated_by
                }
            )
            self.session.commit()
            logger.info(f"Set file selection for {agent_name}/{filename} to {is_active}")
            return True

        except SQLAlchemyError as e:
            logger.error(f"Error setting file selection for {agent_name}/{filename}: {e}")
            self.session.rollback()
            return False

    def set_multiple_selections(self, agent_name: str, selections: Dict[str, bool], updated_by: Optional[str] = None) -> bool:
        """
        Set multiple file selections in a single transaction.
        
        Args:
            agent_name: The agent name
            selections: Dictionary mapping filename to is_active status
            updated_by: Username of who made the changes
            
        Returns:
            True if successful, False otherwise
        """
        try:
            for filename, is_active in selections.items():
                self.session.execute(
                    text("""
                        INSERT INTO system_context_file_selections (agent_name, filename, is_active, updated_by)
                        VALUES (:agent_name, :filename, :is_active, :updated_by)
                        ON CONFLICT (agent_name, filename)
                        DO UPDATE SET
                            is_active = EXCLUDED.is_active,
                            updated_by = EXCLUDED.updated_by,
                            updated_at = CURRENT_TIMESTAMP
                    """),
                    {
                        "agent_name": agent_name,
                        "filename": filename,
                        "is_active": is_active,
                        "updated_by": updated_by
                    }
                )

            self.session.commit()
            logger.info(f"Set {len(selections)} file selections for agent {agent_name}")
            return True

        except SQLAlchemyError as e:
            logger.error(f"Error setting multiple file selections for {agent_name}: {e}")
            self.session.rollback()
            return False

    def get_active_files(self, agent_name: str) -> List[str]:
        """
        Get list of active (selected) filenames for an agent.
        
        Args:
            agent_name: The agent name
            
        Returns:
            List of active filenames
        """
        try:
            result = self.session.execute(
                text("""
                    SELECT filename
                    FROM system_context_file_selections
                    WHERE agent_name = :agent_name AND is_active = true
                """),
                {"agent_name": agent_name}
            )

            return [row.filename for row in result]

        except SQLAlchemyError as e:
            logger.error(f"Error getting active files for agent {agent_name}: {e}")
            return []

    def initialize_file_selections(self, agent_name: str, filenames: List[str], updated_by: Optional[str] = None) -> bool:
        """
        Initialize selections for new files (defaults to active).
        Only creates records for files that don't already have selections.
        
        Args:
            agent_name: The agent name
            filenames: List of filenames to initialize
            updated_by: Username of who uploaded the files
            
        Returns:
            True if successful, False otherwise
        """
        try:
            for filename in filenames:
                # Only insert if not exists (no update on conflict)
                self.session.execute(
                    text("""
                        INSERT INTO system_context_file_selections (agent_name, filename, is_active, updated_by)
                        VALUES (:agent_name, :filename, true, :updated_by)
                        ON CONFLICT (agent_name, filename) DO NOTHING
                    """),
                    {
                        "agent_name": agent_name,
                        "filename": filename,
                        "updated_by": updated_by
                    }
                )

            self.session.commit()
            logger.info(f"Initialized selections for {len(filenames)} files for agent {agent_name}")
            return True

        except SQLAlchemyError as e:
            logger.error(f"Error initializing file selections for {agent_name}: {e}")
            self.session.rollback()
            return False

    def remove_file_selection(self, agent_name: str, filename: str) -> bool:
        """
        Remove a file selection record (used when file is deleted).
        
        Args:
            agent_name: The agent name
            filename: The filename to remove
            
        Returns:
            True if successful, False otherwise
        """
        try:
            self.session.execute(
                text("""
                    DELETE FROM system_context_file_selections
                    WHERE agent_name = :agent_name AND filename = :filename
                """),
                {"agent_name": agent_name, "filename": filename}
            )

            self.session.commit()
            logger.info(f"Removed file selection for {agent_name}/{filename}")
            return True

        except SQLAlchemyError as e:
            logger.error(f"Error removing file selection for {agent_name}/{filename}: {e}")
            self.session.rollback()
            return False
