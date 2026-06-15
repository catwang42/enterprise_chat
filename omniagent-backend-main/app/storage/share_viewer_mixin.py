"""Mixin for common share viewer operations."""
import logging
from typing import List, Optional

from app.storage.share_view_events_repository import ShareViewEventsRepository

logger = logging.getLogger(__name__)


class ShareViewerMixin:
    """Mixin providing common viewer tracking methods for share repositories."""

    def _get_share_type(self) -> str:
        """Return the share type. Must be implemented by subclass."""
        raise NotImplementedError("Subclass must implement _get_share_type()")

    def record_viewer(
        self,
        share_token: str,
        viewer_user_id: str,
        tile_id: Optional[str] = None,
        increment_counter: bool = True
    ) -> bool:
        """
        Record a view event and optionally increment the access counter.

        Args:
            share_token: Share token being viewed
            viewer_user_id: User ID of the viewer
            tile_id: The tile/app identifier
            increment_counter: Whether to increment the access_count (default True)

        Returns:
            True if recorded successfully, False otherwise
        """
        try:
            view_events_repo = ShareViewEventsRepository(self.session)
            view_events_repo.record_view_event(
                share_token=share_token,
                share_type=self._get_share_type(),
                viewer_user_id=viewer_user_id,
                tile_id=tile_id
            )
            
            if increment_counter:
                self.increment_access_count(share_token)
            return True

        except Exception as e:
            logger.error(f"Error recording viewer for share {share_token}: {e}")
            return False

    def get_viewers(self, share_token: str, limit: Optional[int] = None) -> List[dict]:
        """
        Get list of viewers for a share.

        Args:
            share_token: Share token to get viewers for
            limit: Optional limit on number of viewers

        Returns:
            List of viewer information dicts
        """
        try:
            view_events_repo = ShareViewEventsRepository(self.session)
            return view_events_repo.get_viewers_for_share(share_token, limit)
        except Exception as e:
            logger.error(f"Error getting viewers for share {share_token}: {e}")
            return []

    def get_viewer_summary(self, share_token: str, display_limit: int = 3, include_prefix: bool = True) -> str:
        """
        Get a formatted viewer summary string.

        Args:
            share_token: Share token to get summary for
            display_limit: Number of names to show before "and X others"
            include_prefix: Whether to include "Viewed by" prefix (default True)

        Returns:
            Formatted string like "alice, bob, charlie and 5 others"
            or "Not yet viewed" if no viewers
        """
        try:
            view_events_repo = ShareViewEventsRepository(self.session)
            total_viewers = view_events_repo.get_unique_viewer_count(share_token)

            if total_viewers == 0:
                return "Not yet viewed"

            recent_viewers = view_events_repo.get_recent_viewers(share_token, limit=display_limit)

            # Format the names
            if total_viewers <= display_limit:
                if len(recent_viewers) == 1:
                    names_str = recent_viewers[0]
                elif len(recent_viewers) == 2:
                    names_str = f"{recent_viewers[0]} and {recent_viewers[1]}"
                else:
                    names = ", ".join(recent_viewers[:-1])
                    names_str = f"{names} and {recent_viewers[-1]}"
            else:
                others_count = total_viewers - len(recent_viewers)
                names = ", ".join(recent_viewers)
                names_str = f"{names} and {others_count} other{'s' if others_count > 1 else ''}"

            # Add prefix if requested
            return f"Viewed by {names_str}" if include_prefix else names_str

        except Exception as e:
            logger.error(f"Error getting viewer summary for share {share_token}: {e}")
            return "Unable to load viewer information"

