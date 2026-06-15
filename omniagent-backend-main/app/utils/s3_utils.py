"""
S3 utilities for handling AWS S3 operations and URL processing.
"""

import io
import logging
import urllib.parse

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

# S3 URL patterns for matching various S3 URL formats (includes images and HTML)
S3_URL_PATTERN = r'https://[^"\s]*\.amazonaws\.com/[^"\s]*\.(?:png|jpg|jpeg|gif|svg|webp|html)'
S3_SUCCESS_PATTERN = r'Plot uploaded to S3 successfully:\s*(https://[^"\s]*\.amazonaws\.com/[^"\s]*\.(?:png|jpg|jpeg|gif|svg|webp|html))'

def get_s3_client_for_proxy(region: str):
    """Get S3 client using environment-specific authentication for proxy requests."""
    # Use IAM role for staging/production
    try:
        s3_client = boto3.client("s3", region_name=region)
        logger.info(f"Successfully created S3 client using IAM role for region: {region}")
        s3_client.list_buckets()
        logger.info("Successfully listed items in bucket")
        return s3_client
    except Exception as e:
        logger.error(f"Failed to create S3 client with IAM role: {e}")
        raise


def parse_s3_url(s3_url: str) -> tuple[str, str, str]:
    """
    Parse S3 URL to extract bucket name, region, and key.

    Supports formats like:
    - https://unified-server-stg.s3.ap-southeast-1.amazonaws.com/plots/file.png
    - https://bucket.s3-region.amazonaws.com/path/file.png
    - https://s3.region.amazonaws.com/bucket/path/file.png
    - https://s3-region.amazonaws.com/bucket/path/file.png

    Returns:
        Tuple of (bucket_name, region, s3_key)
    """
    parsed_url = urllib.parse.urlparse(s3_url)
    hostname = parsed_url.hostname

    # Extract bucket name and region from hostname
    if ".s3." in hostname:
        # Format: bucket.s3.region.amazonaws.com
        bucket_name = hostname.split(".s3.")[0]
        region = hostname.split(".s3.")[1].split(".amazonaws.com")[0]
    elif ".s3-" in hostname:
        # Format: bucket.s3-region.amazonaws.com
        bucket_name = hostname.split(".s3-")[0]
        region = hostname.split(".s3-")[1].split(".amazonaws.com")[0]
    else:
        raise ValueError(f"Unsupported S3 URL format: {s3_url}")

    # Extract S3 key (object path)
    s3_key = parsed_url.path.lstrip("/")

    return bucket_name, region, s3_key


async def proxy_s3_content(s3_url: str) -> StreamingResponse:
    """
    Proxy S3 content through FastAPI backend with AWS authentication.
    This solves the 403 Forbidden issue by using server-side AWS credentials.

    Args:
        s3_url: The S3 URL to proxy

    Returns:
        StreamingResponse with the S3 content

    Raises:
        HTTPException: Various HTTP errors for different S3 issues
    """
    try:
        # Parse S3 URL to extract components
        bucket_name, region, s3_key = parse_s3_url(s3_url)

        logger.info(f"Proxying S3 content - Bucket: {bucket_name}, Key: {s3_key}, Region: {region}")

        # Get S3 client using centralized authentication logic
        s3_client = get_s3_client_for_proxy(region)

        # Fetch content from S3 using authenticated client
        try:
            logger.info(f"Attempting to fetch S3 object: Bucket={bucket_name}, Key={s3_key}")

            # Determine expected content type from file extension
            if s3_key.lower().endswith(".html"):
                expected_content_type = "text/html"
            elif s3_key.lower().endswith((".png", ".jpg", ".jpeg")):
                expected_content_type = "image/png"
            else:
                expected_content_type = "application/octet-stream"

            response = s3_client.get_object(Bucket=bucket_name, Key=s3_key)
            content = response["Body"].read()
            content_type = response.get("ContentType", expected_content_type)

            # Log detailed response info for debugging
            logger.info(f"Successfully fetched S3 content: {len(content)} bytes, type: {content_type}")
            logger.info(f"S3 response metadata: {response.get('Metadata', {})}")

            # Check if content looks like an error (XML starting with <?xml or <Error>)
            if content.startswith(b"<?xml") or content.startswith(b"<Error>"):
                logger.error(f"S3 returned XML error instead of content: {content[:500]}")
                raise HTTPException(status_code=500, detail="S3 returned error XML instead of content")

            # Inject dynamic height script for HTML files (Plotly charts)
            if content_type == "text/html" and s3_key.lower().endswith(".html"):
                content = inject_dynamic_height_script(content)
                logger.info(f"Processed HTML content with dynamic height script: {s3_key}")

            # Build response headers
            headers = {
                "Content-Disposition": f"inline; filename={s3_key.split('/')[-1]}",
                "Cache-Control": "public, max-age=3600"  # Cache for 1 hour
            }

            # Add CORS and security headers for HTML content
            if content_type == "text/html":
                headers.update({
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                    "Access-Control-Allow-Headers": "*",
                    "X-Content-Type-Options": "nosniff",
                })
                logger.info(f"Added CORS headers for HTML content: {s3_key}")

            # Return content as streaming response
            return StreamingResponse(
                io.BytesIO(content),
                media_type=content_type,
                headers=headers
            )

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(f"S3 ClientError: {error_code} - {error_message}")
            logger.error(f"Bucket: {bucket_name}, Key: {s3_key}")
            logger.error(f"Full S3 URL: {s3_url}")

            if error_code == "NoSuchKey":
                logger.error(f"S3 object not found: {s3_url}")
                raise HTTPException(status_code=404, detail=f"S3 object not found: {s3_key}")
            if error_code == "AccessDenied":
                logger.error(f"S3 access denied: {s3_url}")
                logger.error(f"Check if your AWS credentials have s3:GetObject permission for bucket: {bucket_name}")
                raise HTTPException(status_code=403, detail="S3 access denied - check AWS credentials and bucket permissions")
            if error_code == "NoSuchBucket":
                logger.error(f"S3 bucket not found: {bucket_name}")
                raise HTTPException(status_code=404, detail=f"S3 bucket not found: {bucket_name}")
            logger.error(f"Unexpected S3 error: {e}")
            raise HTTPException(status_code=500, detail=f"S3 error: {error_code} - {error_message}")

    except Exception as e:
        logger.error(f"General error proxying S3 content from {s3_url}: {e}")
        logger.error(f"Error type: {type(e).__name__}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to proxy S3 content: {e}")


def is_s3_url(url: str) -> bool:
    """Check if a URL is an S3 URL using shared utilities."""
    from app.utils.text_processing_utils import URLDetector

    return URLDetector.has_s3_url(url, image_only=False)


def convert_s3_url_to_proxy_url(s3_url: str, tile_id: str | None = None) -> str:
    """
    Convert S3 URL to proxy URL for authenticated access.
    
    Returns relative URL - frontend normalizeImageSrc() will convert to absolute URL
    based on environment (works for both <img> and <iframe> tags).

    Args:
        s3_url: Original S3 URL
        tile_id: Optional tile/agent identifier for access control on restricted tiles

    Returns:
        Relative proxy URL (e.g., /api/plots/chart.html?s3_url=...&tile=finsight)
    """
    filename = s3_url.split("/")[-1]
    encoded_s3_url = urllib.parse.quote(s3_url, safe="")

    proxy_url = f"/api/plots/{filename}?s3_url={encoded_s3_url}"
    if tile_id:
        proxy_url += f"&tile={urllib.parse.quote(tile_id, safe='')}"

    logger.debug(f"Using relative proxy URL: {proxy_url[:80]}...")

    return proxy_url


def convert_s3_url_to_html_img(s3_url: str) -> str:
    """
    Convert S3 URL to appropriate HTML tag (img for images, iframe for HTML).
    Both use proxy URL for authenticated S3 access via backend IAM role.
    
    Security: S3 bucket is private by design. Backend service uses IAM role
    to proxy content securely to users.

    Args:
        s3_url: Original S3 URL (private, requires IAM role access)

    Returns:
        HTML tag (img or iframe) with proxy URL
    """
    # Convert S3 URL to proxy URL for authenticated access via backend IAM role
    proxy_url = convert_s3_url_to_proxy_url(s3_url)

    # Check file extension to determine tag type
    if s3_url.lower().endswith(".html"):
        # For HTML files (Plotly), use iframe with proxy URL
        # Default height 600px - frontend will dynamically resize via postMessage
        # Width 100% with min-width ensures chart is readable even in narrow containers
        return f'<iframe src="{proxy_url}" style="width: 100%; min-width: 800px; height: 600px; border: 1px solid #ddd; border-radius: 8px; margin: 10px 0;" frameborder="0" sandbox="allow-scripts allow-same-origin"></iframe>'
    # For images, use img tag with proxy URL
    return f'<img src="{proxy_url}" alt="Generated Chart" style="max-width: 100%; height: auto; border-radius: 8px; margin: 10px 0;">'


def inject_dynamic_height_script(html_content: bytes) -> bytes:
    """
    Inject a script into Plotly HTML to send actual chart height to parent iframe.
    This enables dynamic iframe resizing via postMessage.
    
    Multiple setTimeout calls ensure the height is reported after Plotly fully renders,
    as Plotly can take time to initialize and render complex charts.
    
    Args:
        html_content: The original HTML content as bytes
    
    Returns:
        Modified HTML content with injected script as bytes
    """
    try:
        html_str = html_content.decode("utf-8")

        # Script to send chart height to parent iframe
        # Uses multiple timeouts to ensure height is reported after Plotly fully renders
        # Based on best practices from BACKEND_DYNAMIC_HEIGHT.md
        dynamic_height_script = """<script>
    (function() {
        function reportHeight() {
            var height = Math.max(
                document.body.scrollHeight,
                document.body.offsetHeight,
                document.documentElement.clientHeight,
                document.documentElement.scrollHeight,
                document.documentElement.offsetHeight
            );
            
            // Send height to parent iframe for dynamic resizing
            window.parent.postMessage({
                type: 'plotly-resize',
                height: height
            }, '*');
        }
        
        // Report height multiple times to catch Plotly rendering stages
        window.addEventListener('load', function() {
            // Initial report
            reportHeight();
            // After quick render (simple charts)
            setTimeout(reportHeight, 100);
            // After moderate render (most charts)
            setTimeout(reportHeight, 500);
            // After full render (complex charts with animations)
            setTimeout(reportHeight, 1000);
        });
    })();
    </script>"""

        # Inject script before closing body tag
        if "</body>" in html_str:
            html_str = html_str.replace("</body>", dynamic_height_script + "</body>")
            logger.info("Injected dynamic height script into Plotly HTML")
        else:
            # Fallback: append to end if no body tag found
            html_str += dynamic_height_script
            logger.warning("No </body> tag found, appended script to end of HTML")

        return html_str.encode("utf-8")
    except Exception as e:
        logger.error(f"Failed to inject dynamic height script: {e}")
        # Return original content if injection fails
        return html_content


def process_s3_urls_in_text(text: str, tile_id: str | None = None) -> str:
    """
    Extract S3 URL from text and convert to proxy URL.
    Strips any prefix text like "Plot saved to:", "visualization saved to:", etc.

    Args:
        text: Text potentially containing S3 URLs
        tile_id: Optional tile/agent identifier passed through to the proxy URL
                 for tile-based access control on restricted tiles
    """
    if not text:
        return text

    if not any(keyword in text.lower() for keyword in ["s3", "amazonaws"]):
        return text

    from app.utils.text_processing_utils import URLDetector

    visualization_extensions = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.html')
    s3_urls = URLDetector.extract_urls_from_text(
        text,
        domain_filter="amazonaws.com",
        extension_filter=visualization_extensions
    )

    if not s3_urls:
        return text

    s3_url = s3_urls[0]
    return convert_s3_url_to_proxy_url(s3_url, tile_id=tile_id)


def validate_s3_url(url: str) -> bool:
    """
    Validate that a URL is a valid S3 URL.

    Args:
        url: URL to validate

    Returns:
        True if valid S3 URL, False otherwise
    """
    if not url or not url.startswith("https://") or "amazonaws.com" not in url:
        return False

    try:
        parse_s3_url(url)
        return True
    except ValueError:
        return False
