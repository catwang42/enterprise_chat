"""
User Skills Selection Repository

This repository handles CRUD operations for user skill selections in the database.

Supports two modes:
1. User-specific configs (Insights Lab): Each user has their own preferences
2. Global/Admin configs (RCA, etc.): One config applies to all users
"""

import logging
from typing import List, Optional, Dict, Tuple
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.storage.models import UserSkillSelection

logger = logging.getLogger(__name__)


class UserSkillsRepository:
    """Repository for managing user skill selections with user-specific and global modes."""

    @staticmethod
    def get_user_skills(
        db: Session, username: str, agent_name: str
    ) -> List[str]:
        """
        Get user's selected skill IDs for a specific agent.
        
        Logic:
        1. First check for user-specific config (is_global=false, username matches)
        2. If not found, fallback to global config (is_global=true) for this agent
        3. Return empty list if neither found

        Args:
            db: Database session
            username: Username
            agent_name: Agent name

        Returns:
            List of selected skill IDs, or empty list if no selections found
        """
        try:
            # First, try to get user-specific config
            user_selection = (
                db.query(UserSkillSelection)
                .filter(
                    UserSkillSelection.username == username,
                    UserSkillSelection.agent_name == agent_name,
                    UserSkillSelection.is_global == False,
                )
                .first()
            )

            if user_selection:
                logger.debug(
                    f"Found {len(user_selection.skill_ids)} USER-SPECIFIC skills for user '{username}' "
                    f"and agent '{agent_name}'"
                )
                return user_selection.skill_ids or []
            
            # Fallback to global config if no user-specific config found
            global_selection = (
                db.query(UserSkillSelection)
                .filter(
                    UserSkillSelection.agent_name == agent_name,
                    UserSkillSelection.is_global == True,
                )
                .first()
            )
            
            if global_selection:
                logger.debug(
                    f"Found {len(global_selection.skill_ids)} GLOBAL skills for agent '{agent_name}' "
                    f"(applies to user '{username}')"
                )
                return global_selection.skill_ids or []
            
            logger.debug(
                f"No skills found (user-specific or global) for user '{username}' and agent '{agent_name}'"
            )
            return []

        except Exception as e:
            logger.error(f"Error fetching user skills: {e}", exc_info=True)
            return []

    @staticmethod
    def get_user_skills_with_lock_info(
        db: Session, username: str, agent_name: str
    ) -> Dict:
        """
        Get user's selected skill IDs with lock information for a specific agent.

        Logic:
        1. First check for user-specific config (is_global=false, username matches)
        2. If not found, fallback to global config (is_global=true) for this agent
        3. Return empty dict if neither found

        Args:
            db: Database session
            username: Username
            agent_name: Agent name

        Returns:
            Dict with keys:
            - skill_ids: List[str] - Selected skill IDs
            - is_locked: bool - Whether config is locked
            - locked_by: Optional[str] - Who locked it
            - locked_at: Optional[datetime] - When it was locked
            - is_global: bool - Whether this is a global config
            - config_source: str - "user_specific", "global", or "none"
        """
        try:
            # First, try user-specific config
            user_selection = (
                db.query(UserSkillSelection)
                .filter(
                    UserSkillSelection.username == username,
                    UserSkillSelection.agent_name == agent_name,
                    UserSkillSelection.is_global == False,
                )
                .first()
            )

            if user_selection:
                logger.debug(
                    f"Found {len(user_selection.skill_ids)} USER-SPECIFIC skills for user '{username}' "
                    f"and agent '{agent_name}' (locked={user_selection.is_locked})"
                )
                return {
                    "skill_ids": user_selection.skill_ids or [],
                    "is_locked": user_selection.is_locked or False,
                    "locked_by": user_selection.locked_by,
                    "locked_at": user_selection.locked_at,
                    "is_global": False,
                    "config_source": "user_specific"
                }

            # Fallback to global config
            global_selection = (
                db.query(UserSkillSelection)
                .filter(
                    UserSkillSelection.agent_name == agent_name,
                    UserSkillSelection.is_global == True,
                )
                .first()
            )

            if global_selection:
                logger.debug(
                    f"Found {len(global_selection.skill_ids)} GLOBAL skills for agent '{agent_name}' "
                    f"(applies to user '{username}', locked={global_selection.is_locked})"
                )
                return {
                    "skill_ids": global_selection.skill_ids or [],
                    "is_locked": global_selection.is_locked or False,
                    "locked_by": global_selection.locked_by,
                    "locked_at": global_selection.locked_at,
                    "is_global": True,
                    "config_source": "global"
                }

            logger.debug(
                f"No skills found (user-specific or global) for user '{username}' and agent '{agent_name}'"
            )
            return {
                "skill_ids": [],
                "is_locked": False,
                "locked_by": None,
                "locked_at": None,
                "is_global": False,
                "config_source": "none"
            }

        except Exception as e:
            logger.error(f"Error fetching user skills with lock info: {e}", exc_info=True)
            return {
                "skill_ids": [],
                "is_locked": False,
                "locked_by": None,
                "locked_at": None,
                "is_global": False,
                "config_source": "error"
            }

    @staticmethod
    def save_user_skills(
        db: Session,
        username: str,
        agent_name: str,
        skill_ids: List[str],
        is_global: bool = False,
        created_by: Optional[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Save skill selection for a specific agent.

        Supports both user-specific and global configurations:
        - is_global=False: User-specific config (default for Insights Lab)
        - is_global=True: Global config (admin-controlled, applies to all users)

        CHECKS LOCK STATUS before allowing updates.

        Args:
            db: Database session
            username: Username (required for user-specific, can be admin username for global)
            agent_name: Agent name
            skill_ids: List of selected skill IDs
            is_global: If True, creates/updates global config for all users
            created_by: Admin username for global configs (audit trail)

        Returns:
            Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            # Build query based on config type
            if is_global:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == True,
                    )
                    .first()
                )
            else:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.username == username,
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == False,
                    )
                    .first()
                )

            # CHECK LOCK STATUS
            if selection and selection.is_locked:
                config_type = "GLOBAL" if is_global else "USER-SPECIFIC"
                error_msg = (
                    f"Cannot save {config_type} skills for agent '{agent_name}': "
                    f"Configuration is locked by '{selection.locked_by}'"
                )
                logger.warning(error_msg)
                return False, error_msg

            if selection:
                # Update existing record
                selection.skill_ids = skill_ids
                config_type = "GLOBAL" if is_global else "USER-SPECIFIC"
                logger.info(
                    f"Updated {len(skill_ids)} {config_type} skills for agent '{agent_name}'"
                    + (f" (user: '{username}')" if not is_global else f" (by admin: '{created_by or username}')")
                )
            else:
                # Create new record
                config_type = "GLOBAL" if is_global else "USER-SPECIFIC"
                logger.info(
                    f"📝 Creating NEW {config_type} record: username={username if not is_global else None}, "
                    f"agent_name={agent_name}, skill_ids={skill_ids}, is_global={is_global}"
                )

                selection = UserSkillSelection(
                    username=username if not is_global else None,
                    agent_name=agent_name,
                    skill_ids=skill_ids,
                    is_global=is_global,
                    created_by=created_by or username,
                )
                db.add(selection)
                logger.info(
                    f"Created {config_type} skill selection with {len(skill_ids)} skills for agent '{agent_name}'"
                    + (f" (user: '{username}')" if not is_global else f" (by admin: '{created_by or username}')")
                )

            db.commit()
            return True, None

        except IntegrityError as e:
            logger.error(f"Integrity error saving user skills: {e}")
            db.rollback()
            return False, str(e)
        except Exception as e:
            logger.error(f"Error saving user skills: {e}", exc_info=True)
            db.rollback()
            return False, str(e)

    @staticmethod
    def lock_user_skills(
        db: Session,
        username: str,
        agent_name: str,
        locked_by: str,
        is_global: bool = False
    ) -> bool:
        """
        Lock skill configuration for a specific agent.

        For user-specific configs: User locks their own configuration
        For global configs: Admin locks the global configuration

        Args:
            db: Database session
            username: Username (for user-specific) or None (for global)
            agent_name: Agent name
            locked_by: Username performing the lock operation
            is_global: Whether this is a global config

        Returns:
            True if successful, False otherwise
        """
        try:
            # Build query based on config type
            if is_global:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == True,
                    )
                    .first()
                )
            else:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.username == username,
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == False,
                    )
                    .first()
                )

            if not selection:
                logger.warning(f"No skill selection found to lock for agent '{agent_name}'")
                return False

            # Lock the configuration
            selection.is_locked = True
            selection.locked_by = locked_by
            selection.locked_at = datetime.utcnow()

            db.commit()

            config_type = "GLOBAL" if is_global else "USER-SPECIFIC"
            logger.info(
                f"Locked {config_type} skills for agent '{agent_name}' by '{locked_by}'"
            )
            return True

        except Exception as e:
            logger.error(f"Error locking user skills: {e}", exc_info=True)
            db.rollback()
            return False

    @staticmethod
    def unlock_user_skills(
        db: Session,
        username: str,
        agent_name: str,
        is_global: bool = False
    ) -> bool:
        """
        Unlock skill configuration for a specific agent.

        Args:
            db: Database session
            username: Username (for user-specific) or None (for global)
            agent_name: Agent name
            is_global: Whether this is a global config

        Returns:
            True if successful, False otherwise
        """
        try:
            # Build query based on config type
            if is_global:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == True,
                    )
                    .first()
                )
            else:
                selection = (
                    db.query(UserSkillSelection)
                    .filter(
                        UserSkillSelection.username == username,
                        UserSkillSelection.agent_name == agent_name,
                        UserSkillSelection.is_global == False,
                    )
                    .first()
                )

            if not selection:
                logger.warning(f"No skill selection found to unlock for agent '{agent_name}'")
                return False

            # Unlock the configuration
            selection.is_locked = False
            selection.locked_by = None
            selection.locked_at = None

            db.commit()

            config_type = "GLOBAL" if is_global else "USER-SPECIFIC"
            logger.info(
                f"Unlocked {config_type} skills for agent '{agent_name}'"
            )
            return True

        except Exception as e:
            logger.error(f"Error unlocking user skills: {e}", exc_info=True)
            db.rollback()
            return False

    @staticmethod
    def delete_user_skill(
        db: Session, username: str, agent_name: str, skill_id: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Remove a specific skill from user's selection.

        CHECKS LOCK STATUS before allowing deletion.

        Args:
            db: Database session
            username: Username
            agent_name: Agent name
            skill_id: Skill ID to remove

        Returns:
            Tuple of (success: bool, error_message: Optional[str])
        """
        try:
            selection = (
                db.query(UserSkillSelection)
                .filter(
                    UserSkillSelection.username == username,
                    UserSkillSelection.agent_name == agent_name,
                )
                .first()
            )

            if not selection:
                error_msg = f"No skill selection found for user '{username}' and agent '{agent_name}'"
                logger.warning(error_msg)
                return False, error_msg

            # CHECK LOCK STATUS
            if selection.is_locked:
                error_msg = (
                    f"Cannot delete skill from agent '{agent_name}': "
                    f"Configuration is locked by '{selection.locked_by}'"
                )
                logger.warning(error_msg)
                return False, error_msg

            if skill_id in selection.skill_ids:
                # Remove the skill ID from the array
                selection.skill_ids = [
                    sid for sid in selection.skill_ids if sid != skill_id
                ]
                db.commit()
                logger.info(
                    f"Removed skill '{skill_id}' for user '{username}' "
                    f"and agent '{agent_name}'"
                )
                return True, None
            else:
                error_msg = f"Skill '{skill_id}' not found in selection"
                logger.warning(
                    f"{error_msg} for user '{username}' and agent '{agent_name}'"
                )
                return False, error_msg

        except Exception as e:
            logger.error(f"Error removing user skill: {e}", exc_info=True)
            db.rollback()
            return False, str(e)

    @staticmethod
    def delete_all_user_skills(
        db: Session, username: str, agent_name: str
    ) -> bool:
        """
        Delete all skills for a specific user and agent.

        Args:
            db: Database session
            username: Username
            agent_name: Agent name

        Returns:
            True if successful, False otherwise
        """
        try:
            db.query(UserSkillSelection).filter(
                UserSkillSelection.username == username,
                UserSkillSelection.agent_name == agent_name,
            ).delete()
            db.commit()
            logger.info(
                f"Deleted all skills for user '{username}' and agent '{agent_name}'"
            )
            return True

        except Exception as e:
            logger.error(f"Error deleting all user skills: {e}", exc_info=True)
            db.rollback()
            return False

    @staticmethod
    def get_all_user_skills_across_agents(
        db: Session, username: str
    ) -> List[dict]:
        """
        Get all skill selections for a user across all agents.

        Args:
            db: Database session
            username: Username

        Returns:
            List of dictionaries with agent_name and skill_ids
        """
        try:
            selections = (
                db.query(UserSkillSelection)
                .filter(UserSkillSelection.username == username)
                .all()
            )

            return [
                {
                    "agent_name": sel.agent_name,
                    "skill_ids": sel.skill_ids or [],
                    "created_at": sel.created_at.isoformat() if sel.created_at else None,
                    "updated_at": sel.updated_at.isoformat() if sel.updated_at else None,
                }
                for sel in selections
            ]

        except Exception as e:
            logger.error(
                f"Error fetching all user skills across agents: {e}", exc_info=True
            )
            return []
