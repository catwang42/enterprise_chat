"""Unit tests for agent icon upload, delete, and proxy endpoints."""

import io
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.server import app
from app.services.agent_icon_service import AgentIconService


client = TestClient(app)

SUPERADMIN_INFO = ("admin_user", ["ti-plf-analytics-portal-superadmin"])
REGULAR_USER_INFO = ("regular_user", ["some-group"])


class TestAgentIconUpload:
    """Tests for POST /api/agent-types/{agent_name}/icon."""

    @patch("app.services.agent_icon_service.AgentIconService.upload_icon", new_callable=AsyncMock)
    @patch("app.routes.agent_types.portal_registry")
    @patch("app.routes.agent_types.get_current_user_info")
    def test_upload_icon_success(self, mock_user_info, mock_registry, mock_upload):
        mock_user_info.return_value = SUPERADMIN_INFO
        mock_upload.return_value = {"icon_path": "/api/agent-icons/test.png", "filename": "test.png"}

        response = client.post(
            "/api/agent-types/test_agent/icon",
            files={"file": ("icon.png", b"fakepng", "image/png")},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["icon_path"] == "/api/agent-icons/test.png"
        mock_upload.assert_called_once()
        mock_registry.reload_all.assert_called_once()

    @patch("app.routes.agent_types.get_current_user_info")
    def test_upload_icon_requires_superadmin(self, mock_user_info):
        mock_user_info.return_value = REGULAR_USER_INFO

        response = client.post(
            "/api/agent-types/test_agent/icon",
            files={"file": ("icon.png", b"fakepng", "image/png")},
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @patch("app.services.agent_icon_service.AgentIconService.delete_icon")
    @patch("app.routes.agent_types.portal_registry")
    @patch("app.routes.agent_types.get_current_user_info")
    def test_delete_icon_success(self, mock_user_info, mock_registry, mock_delete):
        mock_user_info.return_value = SUPERADMIN_INFO

        response = client.delete("/api/agent-types/test_agent/icon")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        mock_delete.assert_called_once()
        mock_registry.reload_all.assert_called_once()


class TestAgentIconService:
    """Tests for AgentIconService methods."""

    @pytest.mark.asyncio
    @patch("app.services.agent_icon_service.app_config")
    @patch("app.services.agent_icon_service.AgentIconService._get_s3_client")
    @patch("app.services.agent_icon_service.AgentIconService._get_bucket_name", return_value="test-bucket")
    async def test_upload_to_s3(self, mock_bucket, mock_s3, mock_config):
        mock_config.is_dev.return_value = False
        mock_config.s3_region = "ap-southeast-1"
        mock_s3.return_value = MagicMock()

        file = MagicMock()
        file.read = AsyncMock(return_value=b"\x89PNG" + b"\x00" * 100)
        file.content_type = "image/png"
        file.filename = "icon.png"

        session = MagicMock()
        repo = MagicMock()
        repo.get_by_agent_name.return_value = MagicMock(icon_path=None)
        with patch("app.services.agent_icon_service.AgentTypeDefinitionRepository", return_value=repo):
            result = await AgentIconService.upload_icon(file, "test_agent", "admin", session)

        assert "icon_path" in result
        assert "filename" in result
        assert "s3_url=" in result["icon_path"]
        mock_s3.return_value.put_object.assert_called_once()

    @pytest.mark.asyncio
    @patch("app.services.agent_icon_service.app_config")
    async def test_upload_to_local(self, mock_config, tmp_path):
        mock_config.is_dev.return_value = True

        file = MagicMock()
        file.read = AsyncMock(return_value=b"\x89PNG" + b"\x00" * 100)
        file.content_type = "image/png"
        file.filename = "icon.png"

        session = MagicMock()
        repo = MagicMock()
        repo.get_by_agent_name.return_value = MagicMock(icon_path=None)

        with patch("app.services.agent_icon_service.AgentTypeDefinitionRepository", return_value=repo), \
             patch("app.services.agent_icon_service.LOCAL_ICONS_DIR", tmp_path):
            result = await AgentIconService.upload_icon(file, "test_agent", "admin", session)

        assert "icon_path" in result
        assert "s3_url=" not in result["icon_path"]
        assert "/api/agent-icons/" in result["icon_path"]
        # Verify file was written locally
        written_files = list(tmp_path.iterdir())
        assert len(written_files) == 1

    @pytest.mark.asyncio
    @patch("app.services.agent_icon_service.app_config")
    @patch("app.services.agent_icon_service.AgentIconService._get_s3_client")
    @patch("app.services.agent_icon_service.AgentIconService._get_bucket_name", return_value="test-bucket")
    async def test_upload_replaces_old_icon(self, mock_bucket, mock_s3, mock_config):
        mock_config.is_dev.return_value = False
        mock_config.s3_region = "ap-southeast-1"
        s3_client = MagicMock()
        mock_s3.return_value = s3_client

        file = MagicMock()
        file.read = AsyncMock(return_value=b"\x89PNG" + b"\x00" * 100)
        file.content_type = "image/png"
        file.filename = "icon.png"

        old_icon_path = "/api/agent-icons/old.png?s3_url=https%3A%2F%2Ftest-bucket.s3.ap-southeast-1.amazonaws.com%2Fagent-icons%2Fold.png"
        session = MagicMock()
        repo = MagicMock()
        repo.get_by_agent_name.return_value = MagicMock(icon_path=old_icon_path)
        with patch("app.services.agent_icon_service.AgentTypeDefinitionRepository", return_value=repo):
            await AgentIconService.upload_icon(file, "test_agent", "admin", session)

        # Old icon should be deleted from S3
        s3_client.delete_object.assert_called_once()
        # New icon should be uploaded
        s3_client.put_object.assert_called_once()

    def test_validate_rejects_invalid_extension(self):
        file = MagicMock()
        file.content_type = "application/pdf"
        file.filename = "doc.pdf"

        with pytest.raises(Exception) as exc_info:
            AgentIconService._validate_file(file, b"content")
        assert exc_info.value.status_code == 400

    def test_validate_rejects_oversized_file(self):
        file = MagicMock()
        file.content_type = "image/png"
        file.filename = "big.png"
        content = b"\x00" * (3 * 1024 * 1024)  # 3MB

        with pytest.raises(Exception) as exc_info:
            AgentIconService._validate_file(file, content)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    @patch("app.services.agent_icon_service.app_config")
    async def test_upload_unknown_agent(self, mock_config):
        mock_config.is_dev.return_value = False
        file = MagicMock()
        file.read = AsyncMock(return_value=b"\x89PNG" + b"\x00" * 100)
        file.content_type = "image/png"
        file.filename = "icon.png"

        session = MagicMock()
        repo = MagicMock()
        repo.get_by_agent_name.return_value = None
        with patch("app.services.agent_icon_service.AgentTypeDefinitionRepository", return_value=repo):
            with pytest.raises(Exception) as exc_info:
                await AgentIconService.upload_icon(file, "nonexistent", "admin", session)
            assert exc_info.value.status_code == 404

    @patch("app.services.agent_icon_service.app_config")
    def test_delete_clears_db(self, mock_config):
        mock_config.is_dev.return_value = True
        session = MagicMock()
        repo = MagicMock()
        repo.get_by_agent_name.return_value = MagicMock(icon_path="/api/agent-icons/test.png")
        with patch("app.services.agent_icon_service.AgentTypeDefinitionRepository", return_value=repo), \
             patch("app.services.agent_icon_service.LOCAL_ICONS_DIR", MagicMock()):
            AgentIconService.delete_icon("test_agent", "admin", session)
        repo.update.assert_called_once_with("test_agent", updated_by="admin", icon_path=None)


class TestAgentIconProxy:
    """Tests for GET /api/agent-icons/{filename}."""

    @patch("app.routes.agent_icons.app_config")
    def test_proxy_local_serves_file(self, mock_config, tmp_path):
        mock_config.is_dev.return_value = True
        icon_file = tmp_path / "test.png"
        icon_file.write_bytes(b"\x89PNG fake image data")

        with patch("app.routes.agent_icons.LOCAL_ICONS_DIR", tmp_path):
            response = client.get("/api/agent-icons/test.png")

        assert response.status_code == status.HTTP_200_OK
        assert response.headers["cache-control"] == "public, max-age=86400"

    @patch("app.routes.agent_icons.app_config")
    def test_proxy_local_404_missing(self, mock_config, tmp_path):
        mock_config.is_dev.return_value = True

        with patch("app.routes.agent_icons.LOCAL_ICONS_DIR", tmp_path):
            response = client.get("/api/agent-icons/nonexistent.png")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch("app.routes.agent_icons.proxy_s3_content", new_callable=AsyncMock)
    @patch("app.routes.agent_icons.validate_s3_url", return_value=True)
    @patch("app.routes.agent_icons.app_config")
    def test_proxy_s3_serves_icon(self, mock_config, mock_validate, mock_proxy):
        mock_config.is_dev.return_value = False
        from fastapi.responses import StreamingResponse
        mock_proxy.return_value = StreamingResponse(io.BytesIO(b"image"), media_type="image/png", headers={})

        response = client.get("/api/agent-icons/test.png?s3_url=https://bucket.s3.region.amazonaws.com/key.png")

        assert response.status_code == status.HTTP_200_OK

    @patch("app.routes.agent_icons.app_config")
    def test_proxy_s3_requires_s3_url(self, mock_config):
        mock_config.is_dev.return_value = False

        response = client.get("/api/agent-icons/test.png")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch("app.routes.agent_icons.validate_s3_url", return_value=False)
    @patch("app.routes.agent_icons.app_config")
    def test_proxy_s3_rejects_invalid_url(self, mock_config, mock_validate):
        mock_config.is_dev.return_value = False

        response = client.get("/api/agent-icons/test.png?s3_url=http://evil.com/bad")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
