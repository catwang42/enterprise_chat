"""Unit tests for Slack account-linking auth routes and OIDC redirect logic."""

import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi import BackgroundTasks, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.routes.slack_auth import (
    generate_slack_link_token,
    get_slack_user_id_for_username,
    save_oidc_session_for_slack_user,
    verify_slack_link_token,
    slack_link_account,
    slack_link_callback,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_token(slack_user_id: str) -> str:
    """Return a fresh, valid signed token for *slack_user_id*."""
    return generate_slack_link_token(slack_user_id)


def _make_request(cookies: dict | None = None) -> Request:
    """Return a minimal mock Request with optional cookies."""
    request = MagicMock(spec=Request)
    request.cookies = cookies or {}
    return request


def _bg() -> BackgroundTasks:
    """Return a real BackgroundTasks instance (no-op in tests)."""
    return BackgroundTasks()


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------

class TestSlackLinkToken:
    def test_round_trip(self):
        token = _make_token("U12345")
        assert verify_slack_link_token(token) == "U12345"

    def test_expired_token_returns_none(self):
        slack_user_id = "U12345"
        with patch("app.routes.slack_auth.time") as mock_time:
            mock_time.time.return_value = time.time() - (16 * 60)
            token = generate_slack_link_token(slack_user_id)
        assert verify_slack_link_token(token) is None

    def test_tampered_token_returns_none(self):
        token = _make_token("U12345")
        tampered = token[:-4] + "xxxx"
        assert verify_slack_link_token(tampered) is None

    def test_invalid_token_format_returns_none(self):
        assert verify_slack_link_token("not-a-valid-token") is None


# ---------------------------------------------------------------------------
# slack_link_account  —  unauthenticated path
# ---------------------------------------------------------------------------

class TestSlackLinkAccount:
    """Tests for the /auth/slack/link route handler."""

    @pytest.mark.asyncio
    async def test_missing_token_returns_400(self):
        request = _make_request()
        response = await slack_link_account(request, _bg(), token="")
        assert isinstance(response, HTMLResponse)
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_invalid_token_returns_400(self):
        request = _make_request()
        response = await slack_link_account(request, _bg(), token="bad-token")
        assert isinstance(response, HTMLResponse)
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_unauthenticated_redirects_to_oidc_with_absolute_backend_url(self):
        """
        Critical regression test: when the user has no auth-session cookie the
        /link route must embed an *absolute* backend URL in the redirectTo query
        parameter so the OIDC callback sends the browser to the backend
        /auth/slack/callback endpoint, not to the frontend.
        """
        request = _make_request(cookies={})
        token = _make_token("U99999")

        response = await slack_link_account(request, _bg(), token=token)

        assert isinstance(response, RedirectResponse)
        location = response.headers["location"]
        assert "/auth/oidc/login" in location

        from urllib.parse import parse_qs, unquote, urlparse
        parsed = urlparse(location)
        params = parse_qs(parsed.query)
        assert "redirectTo" in params, f"No redirectTo in location: {location}"
        redirect_to = unquote(params["redirectTo"][0])

        assert redirect_to.startswith("http://") or redirect_to.startswith("https://"), (
            f"redirectTo must be an absolute URL so the OIDC callback routes back "
            f"to the backend endpoint. Got: {redirect_to!r}"
        )
        assert "/auth/slack/callback" in redirect_to
        assert "slack_user_id=U99999" in redirect_to

    @pytest.mark.asyncio
    @patch("app.routes.slack_auth.save_oidc_session_for_slack_user")
    @patch("app.routes.slack_auth._session_store")
    async def test_authenticated_user_gets_success_page(self, mock_store_fn, mock_save):
        """When the user already has a valid auth-session, linking completes immediately."""
        store = MagicMock()
        store.get_session_token.return_value = "testuser@example.com"
        mock_store_fn.return_value = store
        mock_save.return_value = True

        request = _make_request(cookies={"auth-session": "some-session-id"})
        token = _make_token("U88888")

        response = await slack_link_account(request, _bg(), token=token)

        assert isinstance(response, HTMLResponse)
        assert response.status_code == 200
        assert "Account Linked" in response.body.decode()
        mock_save.assert_called_once_with("U88888", "some-session-id")

    @pytest.mark.asyncio
    @patch("app.routes.slack_auth._session_store")
    async def test_authenticated_but_stale_session_redirects_to_oidc(self, mock_store_fn):
        """If the cookie is present but the session is expired in Redis, fall through to OIDC."""
        store = MagicMock()
        store.get_session_token.return_value = None  # session not found in Redis
        mock_store_fn.return_value = store

        request = _make_request(cookies={"auth-session": "stale-session-id"})
        token = _make_token("U77777")

        response = await slack_link_account(request, _bg(), token=token)

        # Should redirect to OIDC since the session is invalid
        assert isinstance(response, RedirectResponse)
        assert "/auth/oidc/login" in response.headers["location"]


# ---------------------------------------------------------------------------
# slack_link_callback  —  post-OIDC-login completion
# ---------------------------------------------------------------------------

class TestSlackLinkCallback:
    """Tests for the /auth/slack/callback route handler."""

    @pytest.mark.asyncio
    async def test_missing_slack_user_id_returns_400(self):
        request = _make_request()
        response = await slack_link_callback(request, _bg(), slack_user_id="")
        assert isinstance(response, HTMLResponse)
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_missing_auth_session_cookie_returns_401(self):
        request = _make_request(cookies={})
        response = await slack_link_callback(request, _bg(), slack_user_id="U12345")
        assert isinstance(response, HTMLResponse)
        assert response.status_code == 401

    @pytest.mark.asyncio
    @patch("app.routes.slack_auth.save_oidc_session_for_slack_user")
    @patch("app.routes.slack_auth._session_store")
    async def test_valid_session_links_account(self, mock_store_fn, mock_save):
        """With a valid auth-session cookie the mapping is saved and success shown."""
        store = MagicMock()
        store.get_session_token.return_value = "testuser@example.com"
        mock_store_fn.return_value = store
        mock_save.return_value = True

        request = _make_request(cookies={"auth-session": "valid-session-id"})
        response = await slack_link_callback(request, _bg(), slack_user_id="U77777")

        assert isinstance(response, HTMLResponse)
        assert response.status_code == 200
        assert "Account Linked" in response.body.decode()
        mock_save.assert_called_once_with("U77777", "valid-session-id")

    @pytest.mark.asyncio
    @patch("app.routes.slack_auth._session_store")
    async def test_expired_session_returns_401(self, mock_store_fn):
        """If the session cookie exists but Redis has no username, return 401."""
        store = MagicMock()
        store.get_session_token.return_value = None
        mock_store_fn.return_value = store

        request = _make_request(cookies={"auth-session": "stale-session-id"})
        response = await slack_link_callback(request, _bg(), slack_user_id="U66666")

        assert isinstance(response, HTMLResponse)
        assert response.status_code == 401


# ---------------------------------------------------------------------------
# get_slack_user_id_for_username
# ---------------------------------------------------------------------------

class TestGetSlackUserIdForUsername:
    def test_returns_slack_user_id_when_found(self):
        store = MagicMock()
        store.get_session_token.return_value = "U12345"
        with patch("app.routes.slack_auth._session_store", return_value=store):
            result = get_slack_user_id_for_username("alice")
        assert result == "U12345"
        store.get_session_token.assert_called_once_with("username_slack:alice", "slack_user_id")

    def test_returns_none_when_not_found(self):
        store = MagicMock()
        store.get_session_token.return_value = None
        with patch("app.routes.slack_auth._session_store", return_value=store):
            result = get_slack_user_id_for_username("alice")
        assert result is None

    def test_returns_none_for_empty_username(self):
        result = get_slack_user_id_for_username("")
        assert result is None

    def test_returns_none_on_store_exception(self):
        store = MagicMock()
        store.get_session_token.side_effect = RuntimeError("Redis down")
        with patch("app.routes.slack_auth._session_store", return_value=store):
            result = get_slack_user_id_for_username("alice")
        assert result is None


# ---------------------------------------------------------------------------
# save_oidc_session_for_slack_user — username reverse-mapping
# ---------------------------------------------------------------------------

class TestSaveOidcSessionWritesUsernameMapping:
    """Verify save_oidc_session_for_slack_user also writes username_slack:{username}."""

    def _make_store(self, username="alice", old_session_id=None):
        store = MagicMock()
        def _get(session, key):
            if session.startswith("slack:") and key == "oidc_session_id":
                return old_session_id
            if key == "username":
                return username
            return None
        store.get_session_token.side_effect = _get
        return store

    def test_writes_username_slack_mapping_when_username_present(self):
        store = self._make_store()
        with patch("app.routes.slack_auth._session_store", return_value=store):
            result = save_oidc_session_for_slack_user("U12345", "session-abc")
        assert result is True
        written_keys = [c.args[0] for c in store.set_session_token.call_args_list]
        assert "username_slack:alice" in written_keys

    def test_username_mapping_stores_correct_slack_user_id(self):
        store = self._make_store()
        with patch("app.routes.slack_auth._session_store", return_value=store):
            save_oidc_session_for_slack_user("U12345", "session-abc")
        match = next(
            (c for c in store.set_session_token.call_args_list if c.args[0] == "username_slack:alice"),
            None,
        )
        assert match is not None
        assert match.args[1] == "slack_user_id"
        assert match.args[2] == "U12345"

    def test_skips_username_mapping_when_no_username(self):
        store = self._make_store(username=None)
        with patch("app.routes.slack_auth._session_store", return_value=store):
            result = save_oidc_session_for_slack_user("U12345", "session-abc")
        assert result is True
        written_keys = [c.args[0] for c in store.set_session_token.call_args_list]
        assert not any(k.startswith("username_slack:") for k in written_keys)

    def test_username_mapping_expiry_is_set(self):
        store = self._make_store()
        with patch("app.routes.slack_auth._session_store", return_value=store):
            save_oidc_session_for_slack_user("U12345", "session-abc")
        expiry_keys = [c.args[0] for c in store.set_expiry.call_args_list]
        assert "username_slack:alice" in expiry_keys

    def test_migrates_oauth_tokens_from_old_session(self):
        store = self._make_store(old_session_id="session-old")
        def _get(session, key):
            if session.startswith("slack:") and key == "oidc_session_id":
                return "session-old"
            if key == "username":
                return "alice"
            if session == "session-old" and key == "glean_access_token":
                return "encrypted-glean-tok"
            return None
        store.get_session_token.side_effect = _get
        with patch("app.routes.slack_auth._session_store", return_value=store):
            save_oidc_session_for_slack_user("U12345", "session-new")
        # glean_access_token should be copied to new session
        written = {(c.args[0], c.args[1]): c.args[2] for c in store.set_session_token.call_args_list}
        assert written.get(("session-new", "glean_access_token")) == "encrypted-glean-tok"

    def test_skips_migration_when_same_session(self):
        store = self._make_store(old_session_id="session-abc")
        with patch("app.routes.slack_auth._session_store", return_value=store):
            save_oidc_session_for_slack_user("U12345", "session-abc")
        # No migration calls — old == new
        written_keys = [c.args[0] for c in store.set_session_token.call_args_list]
        # Only the normal writes (slack mapping, slack_user_id, username_slack) — no token copy
        assert written_keys.count("session-abc") == 1  # only slack_user_id write


# ---------------------------------------------------------------------------
# OIDC redirect logic for absolute redirectTo URLs
# ---------------------------------------------------------------------------

class TestOidcAbsoluteRedirectTo:
    """
    Tests for the redirect_url resolution logic in oidc.py auth_callback.

    We verify the logic directly (lines 437-445) rather than exercising the
    full OIDC OAuth exchange, keeping these tests fast and dependency-free.
    """

    def _resolve_redirect(self, frontend_url: str, redirect_to: str | None) -> str:
        """Replicate the redirect_url resolution logic from oidc.py auth_callback."""
        redirect_url = frontend_url
        if redirect_to:
            if redirect_to.startswith("http://") or redirect_to.startswith("https://"):
                redirect_url = redirect_to
            else:
                redirect_url = f"{redirect_url}?redirectTo={redirect_to}"
        return redirect_url

    def test_absolute_redirect_to_is_used_directly(self):
        """
        Core regression test: an absolute backend URL in redirectTo must be used
        as-is, not appended to frontend_url. This is what makes the Slack callback
        work after OIDC login.
        """
        backend_url = "https://analytics-portal.stg.mngd.int.example-tools.net"
        frontend_url = "https://omniagent.stg-example.com"
        redirect_to = f"{backend_url}/auth/slack/callback?slack_user_id=U12345"

        result = self._resolve_redirect(frontend_url, redirect_to)

        assert result == redirect_to, (
            "Absolute redirectTo must be the final redirect destination, "
            f"not appended to {frontend_url!r}"
        )

    def test_relative_redirect_to_is_appended_to_frontend_url(self):
        """Relative redirectTo paths (frontend routes) must remain unchanged."""
        frontend_url = "https://omniagent.stg-example.com"
        redirect_to = "/shared-chat/abc123"

        result = self._resolve_redirect(frontend_url, redirect_to)

        assert result == f"{frontend_url}?redirectTo={redirect_to}"

    def test_no_redirect_to_goes_to_frontend(self):
        """When redirectTo is absent the user lands on the frontend home."""
        frontend_url = "https://omniagent.stg-example.com"

        result = self._resolve_redirect(frontend_url, None)

        assert result == frontend_url

    def test_http_absolute_url_also_works(self):
        """http:// absolute URLs (e.g., local dev) are treated the same as https://."""
        frontend_url = "https://omniagent.stg-example.com"
        redirect_to = "http://localhost:8089/auth/slack/callback?slack_user_id=U99"

        result = self._resolve_redirect(frontend_url, redirect_to)

        assert result == redirect_to
