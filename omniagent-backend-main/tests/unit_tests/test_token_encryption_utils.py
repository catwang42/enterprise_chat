"""Unit tests for token_encryption_utils.cross_store_to_slack_session."""

from unittest.mock import MagicMock, call, patch

import pytest

from app.utils.token_encryption_utils import cross_store_to_slack_session


class TestCrossStoreToSlackSession:
    """
    cross_store_to_slack_session should:
    1. Look up username from the current session
    2. Look up slack_user_id from username_slack:{username} reverse mapping
    3. Look up the Slack-linked session from slack:{slack_user_id}
    4. Store the token in the Slack session if it differs from the current one
    """

    def _mock_manager(self, username):
        store = MagicMock()
        store.get_session_token.return_value = username
        manager = MagicMock()
        manager.session_store = store
        return manager

    def test_cross_stores_to_different_slack_session(self):
        manager = self._mock_manager("alice")
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username", return_value="U99") as mock_uid,
            patch("app.routes.slack_auth.get_oidc_session_for_slack_user", return_value="slack-session-xyz") as mock_sess,
            patch("app.utils.token_encryption_utils.store_encrypted_token") as mock_store,
        ):
            cross_store_to_slack_session("browser-session", "glean_access_token", "tok123")

        mock_uid.assert_called_once_with("alice")
        mock_sess.assert_called_once_with("U99")
        mock_store.assert_called_once_with("slack-session-xyz", "glean_access_token", "tok123")

    def test_skips_when_slack_session_equals_current_session(self):
        manager = self._mock_manager("alice")
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username", return_value="U99"),
            patch("app.routes.slack_auth.get_oidc_session_for_slack_user", return_value="same-session"),
            patch("app.utils.token_encryption_utils.store_encrypted_token") as mock_store,
        ):
            cross_store_to_slack_session("same-session", "glean_access_token", "tok123")

        mock_store.assert_not_called()

    def test_skips_when_no_username_in_session(self):
        manager = self._mock_manager(None)
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username") as mock_uid,
            patch("app.utils.token_encryption_utils.store_encrypted_token") as mock_store,
        ):
            cross_store_to_slack_session("browser-session", "glean_access_token", "tok123")

        mock_uid.assert_not_called()
        mock_store.assert_not_called()

    def test_skips_when_no_slack_link_for_user(self):
        manager = self._mock_manager("alice")
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username", return_value=None),
            patch("app.routes.slack_auth.get_oidc_session_for_slack_user") as mock_sess,
            patch("app.utils.token_encryption_utils.store_encrypted_token") as mock_store,
        ):
            cross_store_to_slack_session("browser-session", "glean_access_token", "tok123")

        mock_sess.assert_not_called()
        mock_store.assert_not_called()

    def test_skips_when_slack_session_is_none(self):
        manager = self._mock_manager("alice")
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username", return_value="U99"),
            patch("app.routes.slack_auth.get_oidc_session_for_slack_user", return_value=None),
            patch("app.utils.token_encryption_utils.store_encrypted_token") as mock_store,
        ):
            cross_store_to_slack_session("browser-session", "glean_access_token", "tok123")

        mock_store.assert_not_called()

    def test_tolerates_exception_without_raising(self):
        manager = self._mock_manager("alice")
        with (
            patch("app.routes.oidc.oidc_auth_manager", manager),
            patch("app.routes.slack_auth.get_slack_user_id_for_username", side_effect=RuntimeError("Redis down")),
        ):
            # Must not raise
            cross_store_to_slack_session("browser-session", "glean_access_token", "tok123")
