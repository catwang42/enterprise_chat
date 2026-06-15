"""
Service for managing user file operations (CSV, Markdown) with S3 storage.
Handles file creation, upload, and sharing functionality.
"""

import csv
import io
import logging
import urllib.parse
from datetime import datetime
from typing import Dict, List, Optional, Any

from app.core.config import app_config
from app.storage.connection import get_session
from app.storage.user_file_share_repository import UserFileShareRepository
from app.utils.s3_utils import get_s3_client_for_proxy

logger = logging.getLogger(__name__)


class UserFileService:
    """Service for managing user files (CSV, Markdown) in S3."""

    @staticmethod
    def _get_s3_client():
        """Get S3 client for file operations."""
        try:
            s3_client = get_s3_client_for_proxy(app_config.s3_region)
            return s3_client
        except Exception as e:
            logger.error(f"Failed to create S3 client: {e}")
            raise

    @staticmethod
    def _get_bucket_name() -> str:
        """Extract bucket name from s3_bucket_path config."""
        bucket_path = app_config.s3_bucket_path
        
        if not bucket_path:
            logger.error("S3_BUCKET_PATH not configured. Please check your secret.ini file.")
            raise ValueError("S3_BUCKET_PATH not configured")
        
        # Handle different S3 path formats
        if bucket_path.startswith("s3://"):
            return bucket_path.replace("s3://", "").split("/")[0]
        elif "/" in bucket_path:
            return bucket_path.split("/")[0]
        else:
            return bucket_path

    @staticmethod
    def _generate_user_file_s3_key(username: str, directory: str, filename: str) -> str:
        """Generate S3 key for user files with proper sanitization."""
        safe_username = username.replace("/", "_").replace("\\", "_")
        safe_directory = directory.replace("/", "_").replace("\\", "_")
        safe_filename = filename.replace("/", "_").replace("\\", "_")
        
        return f"user-files/{safe_username}/{safe_directory}/{safe_filename}"

    @staticmethod
    def _generate_timestamped_filename(base_name: str, extension: str) -> str:
        """Generate filename with timestamp."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{base_name}_{timestamp}.{extension}"

    @staticmethod
    async def create_csv_file(
        data: List[Dict[str, Any]], 
        username: str, 
        filename: Optional[str] = None,
        source_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """
        Create CSV file from data and upload to S3.
        
        Args:
            data: List of dictionaries representing rows
            username: Username of file creator
            filename: Optional custom filename
            source_context: Optional context about file creation
            
        Returns:
            Dict with file information and URLs
        """
        try:
            if not data:
                raise ValueError("Data cannot be empty")
            
            # Generate filename if not provided
            if not filename:
                filename = UserFileService._generate_timestamped_filename("export", "csv")
            elif not filename.endswith('.csv'):
                filename = f"{filename}.csv"
            
            # Convert data to CSV
            csv_buffer = io.StringIO()
            
            # Use keys from first row as headers
            fieldnames = list(data[0].keys())
            writer = csv.DictWriter(csv_buffer, fieldnames=fieldnames)
            
            writer.writeheader()
            writer.writerows(data)
            
            csv_content = csv_buffer.getvalue()
            
            # Upload to S3
            result = await UserFileService._upload_file_to_s3(
                content=csv_content,
                filename=filename,
                content_type="text/csv",
                username=username,
                directory="exports",
                source_context=source_context
            )
            
            logger.info(f"Created CSV file {filename} for user {username}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to create CSV file: {e}")
            raise

    @staticmethod
    async def create_markdown_file(
        content: str, 
        username: str, 
        filename: Optional[str] = None,
        source_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """
        Create Markdown file and upload to S3.
        
        Args:
            content: Markdown content
            username: Username of file creator
            filename: Optional custom filename
            source_context: Optional context about file creation
            
        Returns:
            Dict with file information and URLs
        """
        try:
            if not content.strip():
                raise ValueError("Content cannot be empty")
            
            # Generate filename if not provided
            if not filename:
                filename = UserFileService._generate_timestamped_filename("report", "md")
            elif not filename.endswith('.md'):
                filename = f"{filename}.md"
            
            # Upload to S3
            result = await UserFileService._upload_file_to_s3(
                content=content,
                filename=filename,
                content_type="text/markdown",
                username=username,
                directory="reports",
                source_context=source_context
            )
            
            logger.info(f"Created Markdown file {filename} for user {username}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to create Markdown file: {e}")
            raise

    @staticmethod
    async def create_pdf_file(
        content: str,
        username: str,
        filename: Optional[str] = None,
        agent_name: Optional[str] = None,
        source_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """
        Create PDF file from Markdown content and upload to S3.
        
        Args:
            content: Markdown content to convert
            username: Username of file creator
            filename: Optional custom filename
            agent_name: Optional agent name for PDF header
            source_context: Optional context about file creation
            
        Returns:
            Dict with file information and URLs
        """
        try:
            if not content.strip():
                raise ValueError("Content cannot be empty")
            
            # Generate filename if not provided
            if not filename:
                filename = UserFileService._generate_timestamped_filename("report", "pdf")
            elif not filename.endswith('.pdf'):
                filename = f"{filename}.pdf"
            
            # Convert markdown to PDF
            from datetime import datetime
            from app.utils.pdf_utils import markdown_to_pdf
            
            timestamp = datetime.now().strftime("%B %d, %Y at %I:%M %p")
            pdf_bytes = markdown_to_pdf(
                md_content=content,
                agent_name=agent_name,
                timestamp=timestamp
            )
            
            # Upload to S3 (need to handle binary content)
            result = await UserFileService._upload_binary_file_to_s3(
                content=pdf_bytes,
                filename=filename,
                content_type="application/pdf",
                username=username,
                directory="reports",
                source_context=source_context
            )
            
            logger.info(f"Created PDF file {filename} for user {username}")
            return result
            
        except Exception as e:
            logger.error(f"Failed to create PDF file: {e}")
            raise

    @staticmethod
    async def _upload_file_to_s3(
        content: str,
        filename: str,
        content_type: str,
        username: str,
        directory: str,
        source_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """Upload file content to S3 and create share record."""
        try:
            # Generate S3 key
            s3_key = UserFileService._generate_user_file_s3_key(username, directory, filename)
            
            # Get S3 client and bucket
            s3_client = UserFileService._get_s3_client()
            bucket_name = UserFileService._get_bucket_name()
            
            # Upload to S3
            file_content = content.encode('utf-8')
            file_size = len(file_content)
            
            s3_client.put_object(
                Bucket=bucket_name,
                Key=s3_key,
                Body=file_content,
                ContentType=content_type,
                Metadata={
                    "uploaded_by": username,
                    "file_type": "user_export"
                }
            )
            
            # Generate URLs
            s3_url = f"https://{bucket_name}.s3.{app_config.s3_region}.amazonaws.com/{s3_key}"
            proxy_url = f"/api/user-files/{filename}?s3_url={urllib.parse.quote(s3_url, safe='')}"
            
            # Create share record in database
            session_generator = get_session()
            session = next(session_generator)
            
            try:
                repo = UserFileShareRepository(session)
                file_share = repo.create_file_share(
                    s3_key=s3_key,
                    filename=filename,
                    content_type=content_type,
                    file_size=file_size,
                    shared_by_user_id=username,
                    source_context=source_context
                )
                
                # Generate public shareable URL
                shareable_url = f"/shared/files/{file_share.share_token}"
                
                return {
                    "filename": filename,
                    "s3_url": s3_url,
                    "proxy_url": proxy_url,
                    "shareable_url": shareable_url,
                    "share_token": str(file_share.share_token),
                    "s3_key": s3_key,
                    "file_size": file_size,
                    "content_type": content_type
                }
                
            finally:
                # Close session properly
                try:
                    next(session_generator)
                except StopIteration:
                    pass
            
        except Exception as e:
            logger.error(f"Failed to upload file to S3: {e}")
            raise

    @staticmethod
    async def _upload_binary_file_to_s3(
        content: bytes,
        filename: str,
        content_type: str,
        username: str,
        directory: str,
        source_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, str]:
        """Upload binary file content to S3 and create share record."""
        try:
            # Generate S3 key
            s3_key = UserFileService._generate_user_file_s3_key(username, directory, filename)
            
            # Get S3 client and bucket
            s3_client = UserFileService._get_s3_client()
            bucket_name = UserFileService._get_bucket_name()
            
            # Upload to S3
            file_size = len(content)
            
            s3_client.put_object(
                Bucket=bucket_name,
                Key=s3_key,
                Body=content,
                ContentType=content_type,
                Metadata={
                    "uploaded_by": username,
                    "file_type": "user_export"
                }
            )
            
            # Generate URLs
            s3_url = f"https://{bucket_name}.s3.{app_config.s3_region}.amazonaws.com/{s3_key}"
            proxy_url = f"/api/user-files/{filename}?s3_url={urllib.parse.quote(s3_url, safe='')}"
            
            # Create share record in database
            session_generator = get_session()
            session = next(session_generator)
            
            try:
                repo = UserFileShareRepository(session)
                file_share = repo.create_file_share(
                    s3_key=s3_key,
                    filename=filename,
                    content_type=content_type,
                    file_size=file_size,
                    shared_by_user_id=username,
                    source_context=source_context
                )
                
                # Generate public shareable URL
                shareable_url = f"/shared/files/{file_share.share_token}"
                
                return {
                    "filename": filename,
                    "s3_url": s3_url,
                    "proxy_url": proxy_url,
                    "shareable_url": shareable_url,
                    "share_token": str(file_share.share_token),
                    "s3_key": s3_key,
                    "file_size": file_size,
                    "content_type": content_type
                }
                
            finally:
                # Close session properly
                try:
                    next(session_generator)
                except StopIteration:
                    pass
            
        except Exception as e:
            logger.error(f"Failed to upload binary file to S3: {e}")
            raise

    @staticmethod
    def get_user_files(username: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get all files shared by a user."""
        session_generator = get_session()
        session = next(session_generator)
        
        try:
            repo = UserFileShareRepository(session)
            file_shares = repo.get_user_file_shares(username, limit)
            
            return [
                {
                    "id": share.id,
                    "filename": share.filename,
                    "content_type": share.content_type,
                    "file_size": share.file_size,
                    "share_token": str(share.share_token),
                    "created_at": share.created_at.isoformat(),
                    "expires_at": share.expires_at.isoformat(),
                    "access_count": share.access_count,
                    "file_category": share.file_category,
                    "is_expired": share.is_expired()
                }
                for share in file_shares
            ]
            
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

    @staticmethod
    def revoke_file_share(share_token: str, username: str) -> bool:
        """Revoke a file share."""
        session_generator = get_session()
        session = next(session_generator)
        
        try:
            repo = UserFileShareRepository(session)
            return repo.revoke_file_share(share_token, username)
            
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass

    @staticmethod
    def get_share_statistics(username: str) -> Dict[str, int]:
        """Get file sharing statistics for a user."""
        session_generator = get_session()
        session = next(session_generator)
        
        try:
            repo = UserFileShareRepository(session)
            return repo.get_share_statistics(username)
            
        finally:
            try:
                next(session_generator)
            except StopIteration:
                pass
