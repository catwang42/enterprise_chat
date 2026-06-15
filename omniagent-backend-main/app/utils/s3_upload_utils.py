"""
S3 Upload Utilities

Handles uploading, downloading, and deleting objects in S3 for conversation
file attachments. Complements s3_utils.py which handles URL proxying only.

Credentials are supplied by the IAM role attached to the instance — no explicit
keys are used. Bucket and region are read from app_config (S3_BUCKET_PATH and
S3_REGION in secret.ini).
"""

import logging

import boto3
from botocore.exceptions import ClientError

from app.core.config import app_config

logger = logging.getLogger(__name__)


def _get_s3_client():
    """Get a boto3 S3 client using the IAM role attached to the instance."""
    region = app_config.s3_region
    if not region:
        raise ValueError("S3_REGION is not configured. Check your secret.ini file.")

    try:
        client = boto3.client("s3", region_name=region)
        logger.info("Created S3 client for region: %s", region)
        return client
    except Exception as e:
        logger.error("Failed to create S3 client for region %s: %s", region, e)
        raise


def _get_bucket_name() -> str:
    """
    Extract the bucket name from the s3_bucket_path config value.

    Handles formats:
      - s3://my-bucket
      - s3://my-bucket/prefix
      - my-bucket
      - my-bucket/prefix

    Note: any path prefix after the bucket name is intentionally ignored —
    conversation-file keys are always written under the conversation-files/ prefix.
    """
    bucket_path = app_config.s3_bucket_path
    if not bucket_path:
        raise ValueError("S3_BUCKET_PATH is not configured. Check your secret.ini file.")

    stripped = bucket_path.removeprefix("s3://").rstrip("/")
    parts = stripped.split("/")
    if len(parts) > 1:
        logger.warning(
            "S3_BUCKET_PATH contains a subpath prefix ('%s') which is ignored — "
            "using bucket name '%s' only.",
            "/".join(parts[1:]),
            parts[0],
        )
    return parts[0]


def upload_bytes_to_s3(
    file_bytes: bytes,
    s3_key: str,
    content_type: str = "application/octet-stream",
) -> str:
    """
    Upload raw bytes to S3 and return the S3 key.

    Args:
        file_bytes: File content to upload
        s3_key: Destination key inside the bucket
        content_type: MIME type for the stored object

    Returns:
        The s3_key on success

    Raises:
        ClientError: On S3 API errors
        ValueError: If S3 is not configured
    """
    client = _get_s3_client()
    bucket = _get_bucket_name()

    try:
        client.put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=file_bytes,
            ContentType=content_type,
        )
        logger.info(
            "Uploaded %d bytes to s3://%s/%s (content_type=%s)",
            len(file_bytes), bucket, s3_key, content_type,
        )
        return s3_key

    except ClientError as e:
        logger.error("S3 upload failed for key %s: %s", s3_key, e)
        raise


def download_bytes_from_s3(s3_key: str) -> bytes:
    """
    Download object bytes from S3.

    Args:
        s3_key: Key of the object to fetch

    Returns:
        Raw bytes of the object

    Raises:
        ClientError: On S3 API errors (404 if key not found)
        ValueError: If S3 is not configured
    """
    client = _get_s3_client()
    bucket = _get_bucket_name()

    try:
        response = client.get_object(Bucket=bucket, Key=s3_key)
        content = response["Body"].read()
        logger.debug("Downloaded %d bytes from s3://%s/%s", len(content), bucket, s3_key)
        return content

    except ClientError as e:
        logger.error("S3 download failed for key %s: %s", s3_key, e)
        raise


def delete_s3_object(s3_key: str) -> None:
    """
    Delete an object from S3.

    Silently succeeds if the key does not exist (S3 delete_object is idempotent).

    Args:
        s3_key: Key of the object to delete
    """
    client = _get_s3_client()
    bucket = _get_bucket_name()

    try:
        client.delete_object(Bucket=bucket, Key=s3_key)
        logger.info("Deleted s3://%s/%s", bucket, s3_key)

    except ClientError as e:
        logger.error("S3 delete failed for key %s: %s", s3_key, e)
        raise


def build_conversation_file_key(session_id: str, file_id: str, filename: str) -> str:
    """
    Build a canonical S3 key for a conversation file.

    Format: conversation-files/{session_id}/{file_id}/{filename}

    Args:
        session_id: Conversation session ID
        file_id: Database file ID (used as a namespace to avoid collisions)
        filename: Original filename

    Returns:
        S3 key string
    """
    # Strip path separators from filename to prevent traversal
    safe_filename = filename.replace("/", "_").replace("\\", "_")
    return f"conversation-files/{session_id}/{file_id}/{safe_filename}"
