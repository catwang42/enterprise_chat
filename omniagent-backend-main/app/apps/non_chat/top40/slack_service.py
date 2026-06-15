"""
Slack Bot API Service for TopX notifications.

This service handles all Slack API interactions for TopX, including:
- Looking up Slack user IDs by email
- Sending channel messages with user mentions
- Formatting initiative lists with missing items

All messages are sent to channels (NOT DMs) for team visibility.
"""

import logging
from typing import Optional, Dict, Any, List
import httpx
from app.core.config import app_config

logger = logging.getLogger(__name__)


class TopXSlackService:
    """
    Slack Bot API service for TopX channel notifications with user mentions.
    All messages posted to channels (NOT DMs).
    """

    def __init__(self):
        """Lazy initialization"""
        self._initialized = False
        self.bot_token = None
        self.api_base_url = "https://slack.com/api"

    def _ensure_initialized(self):
        """Load topx_slack_bot_token from app_config"""
        if self._initialized:
            return

        self.bot_token = app_config.topx_slack_bot_token
        self._initialized = True

        if self.bot_token:
            logger.info("✅ TopX Slack Service initialized")
        else:
            logger.warning("⚠️ TopX Slack Service initialized but no bot token configured")

    async def lookup_slack_user_by_email(self, email: str) -> Optional[str]:
        """
        Lookup Slack user ID by email using users.lookupByEmail API.

        Args:
            email: User's email address

        Returns:
            Slack user ID (e.g., 'U01234ABC') or None if not found
        """
        self._ensure_initialized()

        if not self.bot_token:
            logger.error("❌ Slack bot token not configured")
            return None

        try:
            headers = {
                "Authorization": f"Bearer {self.bot_token}",
            }

            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.api_base_url}/users.lookupByEmail",
                    headers=headers,
                    params={"email": email},
                    timeout=10.0
                )

                response_data = response.json()

                if not response_data.get("ok"):
                    error = response_data.get("error", "unknown_error")
                    logger.warning(f"⚠️ Slack user lookup failed for {email}: {error}")
                    return None

                user_id = response_data.get("user", {}).get("id")
                if user_id:
                    logger.debug(f"✅ Found Slack user ID for {email}: {user_id}")
                return user_id

        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error looking up Slack user {email}: {e}")
            return None
        except Exception as e:
            logger.error(f"❌ Unexpected error looking up Slack user {email}: {e}", exc_info=True)
            return None

    async def send_channel_message(
        self,
        channel: str,
        text: str,
        blocks: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """
        Send message to Slack channel.

        Args:
            channel: Channel name or ID (e.g., '#topx-reminders' or 'C01234567')
            text: Plain text message (fallback for notifications)
            blocks: Optional Block Kit formatted message for rich formatting

        Returns:
            Slack API response with message timestamp
        """
        self._ensure_initialized()

        if not self.bot_token:
            logger.error("❌ Slack bot token not configured")
            return {"ok": False, "error": "no_bot_token"}

        try:
            payload = {
                "channel": channel,
                "text": text,
            }

            if blocks:
                payload["blocks"] = blocks

            headers = {
                "Authorization": f"Bearer {self.bot_token}",
                "Content-Type": "application/json",
            }

            logger.info(f"🔄 Sending Slack message to channel: {channel}")
            logger.debug(f"Message preview: {text[:100]}...")

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.api_base_url}/chat.postMessage",
                    json=payload,
                    headers=headers,
                    timeout=30.0
                )

                response_data = response.json()

                if not response_data.get("ok"):
                    error = response_data.get("error", "unknown_error")
                    logger.error(f"❌ Slack API error: {error}")
                    logger.error(f"Response: {response_data}")
                    return response_data

                message_ts = response_data.get("ts")
                logger.info(f"✅ Slack message sent successfully (ts: {message_ts})")

                return response_data

        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error sending Slack message: {e}")
            return {"ok": False, "error": f"http_error: {str(e)}"}
        except Exception as e:
            logger.error(f"❌ Unexpected error sending Slack message: {e}", exc_info=True)
            return {"ok": False, "error": f"unexpected_error: {str(e)}"}

    def format_initiative_bullet(
        self,
        initiative_name: str,
        slack_user_id: Optional[str],
        pa_email: str,
        missing_items: List[str]
    ) -> str:
        """
        Format single initiative as bullet point with user mention.

        Args:
            initiative_name: Initiative name
            slack_user_id: Slack user ID if found
            pa_email: PA email address
            missing_items: List of missing items

        Returns:
            Formatted bullet string, e.g.:
            "• Project A - <@U12345> (missing: Health Flag, Summary)"
            or "• Project A - john.doe@example.com (missing: Health Flag)" if user not found
        """
        # Format user mention
        if slack_user_id:
            user_mention = f"<@{slack_user_id}>"
        else:
            user_mention = pa_email

        # Format missing items
        missing_str = ", ".join(missing_items)

        return f"• {initiative_name} - {user_mention} (missing: {missing_str})"

    @staticmethod
    def _format_due_date(deadline_day: int) -> str:
        """
        Format the submission deadline as "10th April, 5 pm" using the
        configured day-of-month and the current SGT month/year.

        Args:
            deadline_day: Day-of-month integer from admin config (e.g. 10)

        Returns:
            Formatted string, e.g. "10th April, 5 pm"
        """
        import pytz
        from datetime import datetime
        from calendar import month_name

        sgt = pytz.timezone('Asia/Singapore')
        now_sgt = datetime.now(sgt)

        # Ordinal suffix
        if 11 <= deadline_day <= 13:
            suffix = "th"
        elif deadline_day % 10 == 1:
            suffix = "st"
        elif deadline_day % 10 == 2:
            suffix = "nd"
        elif deadline_day % 10 == 3:
            suffix = "rd"
        else:
            suffix = "th"

        month = month_name[now_sgt.month]
        return f"{deadline_day}{suffix} {month}"

    async def send_reminder_with_initiatives(
        self,
        channel: str,
        template: str,
        cycle_name: str,
        deadline_date: str,
        initiatives: List[Dict[str, Any]],
        days_remaining: int,
        deadline_day: Optional[int] = None,
        triggered_by: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send consolidated reminder message using database template with variable substitution.

        Args:
            channel: Target channel ID (e.g., 'C01234ABCDE')
            template: Message template from topx_notification_config.slack_template_reminder
            cycle_name: Reporting cycle name (e.g., "1H26 Top40 Impact")
            deadline_date: Formatted data period being reminded about (e.g., "February 2026 Data Reminder")
            initiatives: List of dicts with {id, name, pa_email, tf_lead, missing_items}
            days_remaining: Days until deadline
            deadline_day: Day-of-month integer from admin config; used to build {due_date} variable
            triggered_by: Username if manual, None if automated

        Returns:
            Slack API response
        """
        self._ensure_initialized()

        logger.info(f"🔄 Sending consolidated reminder for {len(initiatives)} initiatives to channel {channel}")

        # Lookup Slack user IDs for all PA emails (handle comma-separated)
        user_lookups = {}
        for init in initiatives:
            pa_email_str = init.get("pa_email", "")
            if pa_email_str:
                # Split by comma and strip whitespace
                emails = [e.strip() for e in pa_email_str.split(",")]
                for email in emails:
                    if email and email not in user_lookups:
                        slack_user_id = await self.lookup_slack_user_by_email(email)
                        user_lookups[email] = slack_user_id

        # Build initiative list - numbered format with TF, name, and mentions
        initiative_bullets = []
        for idx, init in enumerate(initiatives, 1):
            pa_email_str = init.get("pa_email", "")
            tf_lead = init.get("tf_lead", "")

            # Format PA mentions: @mentions for all PAs, space-separated if multiple
            if pa_email_str:
                emails = [e.strip() for e in pa_email_str.split(",")]
                mentions = []
                for email in emails:
                    slack_user_id = user_lookups.get(email)
                    if slack_user_id:
                        mentions.append(f"<@{slack_user_id}>")
                    else:
                        mentions.append(f"@{email.split('@')[0]}")  # Use email prefix as fallback
                pa_mention = " ".join(mentions)
            else:
                pa_mention = ""

            # Format: 1. TF - Initiative Name @user1 @user2
            if tf_lead and pa_mention:
                bullet = f"{idx}. *{tf_lead}* - {init['name']} {pa_mention}"
            elif tf_lead:
                bullet = f"{idx}. *{tf_lead}* - {init['name']}"
            elif pa_mention:
                bullet = f"{idx}. {init['name']} {pa_mention}"
            else:
                bullet = f"{idx}. {init['name']}"

            initiative_bullets.append(bullet)

        initiative_list = "\n".join(initiative_bullets)

        # Determine tracker URL based on environment
        from app.core.config import app_config
        environment = app_config.environment.lower() if hasattr(app_config, 'environment') else 'dev'

        if environment in ('prd', 'production'):
            base_url = "https://omniagent.example.com"
        elif environment in ('stg', 'staging'):
            base_url = "https://omniagent.stg-example.com"
        else:  # dev or local
            base_url = "https://omniagent-web.example.dev"

        tracker_url = f"{base_url}/topx-impact-scorecard"
        tracker_link = f"<{tracker_url}|OmniAgent - TopX Impact Scorecard>"

        # Render template with variables
        due_date = self._format_due_date(deadline_day) if deadline_day is not None else ""
        variables = {
            "cycle_name": cycle_name,
            "deadline_date": deadline_date,
            "days_remaining": str(days_remaining),
            "initiative_count": str(len(initiatives)),
            "initiative_list": initiative_list,
            "tracker_link": tracker_link,
            "due_date": due_date,
        }

        # Replace {variable} placeholders in template
        message = template
        for key, value in variables.items():
            message = message.replace(f"{{{key}}}", value)

        return await self.send_channel_message(
            channel=channel,
            text=message,
            blocks=None  # Use simple mrkdwn format; Slack renders * and _ in text field
        )

    async def send_snapshot_notification(
        self,
        channel: str,
        template: str,
        cycle_name: str,
        period: str,
        published_time: str,
        total_initiatives: int,
        completed_count: int,
        completion_rate: str,
        incomplete_count: int,
        view_snapshot_link: str,
    ) -> Dict[str, Any]:
        """
        Send snapshot notification using template with variable substitution.

        Args:
            channel: Target channel ID (e.g., 'C09GG68SAM9')
            template: Message template with {{variable}} placeholders
            cycle_name: Reporting cycle name
            period: Period in YYYY-MM format
            published_time: Formatted timestamp
            total_initiatives: Total count of initiatives
            completed_count: Count of completed initiatives
            completion_rate: Completion percentage (e.g., "84.4")
            incomplete_count: Count of incomplete initiatives
            view_snapshot_link: Slack formatted link to snapshot page

        Returns:
            Slack API response
        """
        self._ensure_initialized()

        logger.info(f"🔄 Sending snapshot notification to channel {channel}")

        # Render template with variables
        variables = {
            "cycleName": cycle_name,
            "period": period,
            "publishedTime": published_time,
            "totalInitiatives": str(total_initiatives),
            "completedCount": str(completed_count),
            "completionRate": completion_rate,
            "incompleteCount": str(incomplete_count),
            "viewSnapshotLink": view_snapshot_link,
        }

        # Replace {{variable}} placeholders
        message = template
        for key, value in variables.items():
            message = message.replace(f"{{{{{key}}}}}", value)

        # Send as plain message (template already includes markdown)
        return await self.send_channel_message(
            channel=channel,
            text=message,
            blocks=None  # Use simple text format for snapshots
        )

    async def send_file_upload(
        self,
        channel: str,
        file_content: bytes,
        filename: str,
        title: str,
        initial_comment: str = "",
    ) -> Dict[str, Any]:
        """
        Upload a file to Slack using the v2 Files API (files.upload deprecated Mar 2025).

        Steps:
          1. POST files.getUploadURLExternal  → {upload_url, file_id}
          2. PUT <upload_url> with raw bytes
          3. POST files.completeUploadExternal to share into channel

        Returns:
            Slack API response dict with ok, file.id, file.permalink
        """
        self._ensure_initialized()

        if not self.bot_token:
            logger.error("❌ Slack bot token not configured")
            return {"ok": False, "error": "no_bot_token"}

        headers_auth = {"Authorization": f"Bearer {self.bot_token}"}

        try:
            async with httpx.AsyncClient() as client:
                # Step 1: Get upload URL
                url_resp = await client.post(
                    f"{self.api_base_url}/files.getUploadURLExternal",
                    headers=headers_auth,
                    json={"filename": filename, "length": len(file_content)},
                    timeout=30.0,
                )
                url_data = url_resp.json()
                if not url_data.get("ok"):
                    error = url_data.get("error", "unknown_error")
                    logger.error(f"❌ files.getUploadURLExternal failed: {error}")
                    return url_data

                upload_url = url_data["upload_url"]
                file_id = url_data["file_id"]
                logger.info(f"✅ Got upload URL for file_id={file_id}")

                # Step 2: PUT raw bytes to upload URL
                put_resp = await client.put(
                    upload_url,
                    content=file_content,
                    headers={"Content-Type": "application/octet-stream"},
                    timeout=120.0,
                )
                if put_resp.status_code not in (200, 201):
                    logger.error(f"❌ File PUT failed: HTTP {put_resp.status_code}")
                    return {"ok": False, "error": f"upload_put_failed: {put_resp.status_code}"}
                logger.info(f"✅ File bytes uploaded (file_id={file_id})")

                # Step 3: Complete upload — share into channel
                complete_payload: Dict[str, Any] = {
                    "files": [{"id": file_id, "title": title}],
                    "channel_id": channel,
                }
                if initial_comment:
                    complete_payload["initial_comment"] = initial_comment

                complete_resp = await client.post(
                    f"{self.api_base_url}/files.completeUploadExternal",
                    headers={**headers_auth, "Content-Type": "application/json"},
                    json=complete_payload,
                    timeout=30.0,
                )
                complete_data = complete_resp.json()
                if not complete_data.get("ok"):
                    error = complete_data.get("error", "unknown_error")
                    logger.error(f"❌ files.completeUploadExternal failed: {error}")
                    return complete_data

                logger.info(f"✅ Newsletter PDF shared to channel {channel} (file_id={file_id})")
                # Attach file_id at top level for caller convenience
                if "file" not in complete_data:
                    complete_data["file"] = {"id": file_id}
                return complete_data

        except httpx.HTTPError as e:
            logger.error(f"❌ HTTP error during file upload: {e}")
            return {"ok": False, "error": f"http_error: {str(e)}"}
        except Exception as e:
            logger.error(f"❌ Unexpected error during file upload: {e}", exc_info=True)
            return {"ok": False, "error": f"unexpected_error: {str(e)}"}

    async def test_connection(self) -> Dict[str, Any]:
        """
        Test Slack connection and permissions.

        Returns:
            Dict with connection status and details
        """
        self._ensure_initialized()

        if not self.bot_token:
            return {"ok": False, "error": "no_bot_token"}

        try:
            headers = {
                "Authorization": f"Bearer {self.bot_token}",
            }

            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.api_base_url}/auth.test",
                    headers=headers,
                    timeout=10.0
                )

                return response.json()

        except Exception as e:
            logger.error(f"❌ Slack connection test failed: {e}")
            return {"ok": False, "error": str(e)}
