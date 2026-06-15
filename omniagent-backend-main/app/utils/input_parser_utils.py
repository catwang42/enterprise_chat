"""
Input parser utilities for handling multimodal content parsing.
"""

import base64
import json
import logging
from typing import List, Union

from app.storage.file_attachment_service import FileAttachmentService
from app.utils.google_drive_utils import (
    download_and_process_google_drive_file,
    download_google_drive_image,
    get_google_workspace_mime_types,
)

logger = logging.getLogger(__name__)


def plain_text_preview_from_user_input(query: str) -> str:
    """Human-readable text from ``user_input`` for Slack/logging (no I/O).

    OmniAgent sends multimodal turns as JSON, e.g.
    ``[{"type":"text","data":"what is 1+1"}]``. For mirrors and previews, show
    the ``data`` fields instead of the raw JSON string. Plain strings and
    invalid JSON are returned unchanged.
    """
    if not (query or "").strip():
        return query or ""
    try:
        parts = json.loads(query)
    except (json.JSONDecodeError, TypeError):
        return query
    if isinstance(parts, str):
        return parts
    if not isinstance(parts, list):
        return query

    lines: list[str] = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        ptype = part.get("type")
        if ptype == "text":
            data = part.get("data")
            if isinstance(data, str) and data.strip():
                lines.append(data)
        elif ptype == "image":
            lines.append(f"[Image: {part.get('name', 'uploaded_image')}]")
        elif ptype == "file":
            lines.append(f"[File: {part.get('name', 'uploaded_file')}]")
        elif ptype == "drive":
            lines.append(f"[Google Drive: {part.get('name', 'file')}]")

    if lines:
        return "\n".join(lines)
    return query


def process_plot_text(text: str) -> str:
    """Process plot text to convert local paths to accessible URLs and route S3 URLs through authenticated proxy."""
    if not text:
        return text

    # Quick optimization: skip expensive regex processing if no plots are likely present
    if not any(keyword in text.lower() for keyword in ["plot", ".png", ".jpg", ".jpeg", "s3", "amazonaws"]):
        logger.info("[DEBUG] process_plot_text: No plot content detected, skipping processing")
        return text

    logger.info(f"[DEBUG] process_plot_text input: {text[:300]}...")

    # Process S3 URLs using the dedicated S3 utilities
    from app.utils.s3_utils import process_s3_urls_in_text
    processed_text = process_s3_urls_in_text(text)

    # Replace local plot paths with HTML img tags using string operations
    local_matches = []

    # Handle "app/static/plots/" pattern
    if 'app/static/plots/' in processed_text:
        parts = processed_text.split('app/static/plots/')
        result_parts = [parts[0]]  # Keep first part as-is

        for part in parts[1:]:
            # Find the end of the filename (.png and check for space/quote)
            if '.png' in part:
                end_idx = part.find('.png') + 4
                # Get potential filename
                potential_filename = part[:end_idx]
                # Check if it's a valid path (no spaces or quotes)
                if ' ' not in potential_filename and '"' not in potential_filename:
                    filename = potential_filename
                    static_url = f"/static/plots/{filename}"
                    html_img = f'<img src="{static_url}" alt="Generated Chart" style="max-width: 100%; height: auto; border-radius: 8px; margin: 10px 0;">'
                    local_matches.append(filename)
                    result_parts.append(html_img + part[end_idx:])
                else:
                    result_parts.append('app/static/plots/' + part)
            else:
                result_parts.append('app/static/plots/' + part)

        if local_matches:
            processed_text = ''.join(result_parts)
            logger.info(f"[DEBUG] Found {len(local_matches)} local plot paths: {local_matches}")

    # Also handle just "plots/filename.png" pattern (without app/static/ prefix)
    simple_matches = []
    if 'plots/' in processed_text:
        # Split and process, but avoid matching "/plots/" (already processed)
        result = []
        idx = 0
        while idx < len(processed_text):
            plots_idx = processed_text.find('plots/', idx)
            if plots_idx == -1:
                result.append(processed_text[idx:])
                break

            # Check if it's NOT preceded by a slash (to avoid /plots/)
            if plots_idx > 0 and processed_text[plots_idx - 1] == '/':
                result.append(processed_text[idx:plots_idx + 6])
                idx = plots_idx + 6
                continue

            # Add everything before plots/
            result.append(processed_text[idx:plots_idx])

            # Extract filename after plots/
            remaining = processed_text[plots_idx + 6:]
            if '.png' in remaining:
                end_idx = remaining.find('.png') + 4
                potential_filename = remaining[:end_idx]
                if ' ' not in potential_filename and '"' not in potential_filename:
                    filename = potential_filename
                    static_url = f"/static/plots/{filename}"
                    html_img = f'<img src="{static_url}" alt="Generated Chart" style="max-width: 100%; height: auto; border-radius: 8px; margin: 10px 0;">'
                    simple_matches.append(filename)
                    logger.info(f"[DEBUG] Converting simple plot path to static URL: plots/{filename} -> {static_url}")
                    result.append(html_img)
                    idx = plots_idx + 6 + end_idx
                else:
                    result.append('plots/')
                    idx = plots_idx + 6
            else:
                result.append('plots/')
                idx = plots_idx + 6

        if simple_matches:
            processed_text = ''.join(result)
            logger.info(f"[DEBUG] Found {len(simple_matches)} simple plot paths: {simple_matches}")

    logger.info(f"[DEBUG] process_plot_text final output: {processed_text[:300]}...")
    return processed_text


async def parse_user_input(query: str, session_id: str, user_id: str) -> Union[str, List[dict]]:
    """
    Parse user input supporting multimodal content, creating proper multimodal messages for LangGraph.

    Args:
        query: User input (may be JSON string with multimodal parts)
        session_id: Session ID for storing uploaded files
        user_id: User ID for Google Drive authentication

    Returns:
        Either a simple string for text-only input, or a list of content parts for multimodal input
    """
    try:
        parts = json.loads(query)
        if isinstance(parts, list):
            content_parts = []
            has_files = False

            for part in parts:
                if isinstance(part, dict) and "type" in part:
                    if part["type"] == "text":
                        content_parts.append({
                            "type": "text",
                            "text": part["data"]
                        })
                    elif part["type"] == "image":
                        # Handle image upload
                        has_files = True
                        try:
                            # Extract base64 data from data URL
                            image_data = part["data"]
                            if image_data.startswith("data:"):
                                # Parse data URL: data:image/jpeg;base64,<data>
                                header, base64_data = image_data.split(",", 1)
                                mime_type = header.split(":")[1].split(";")[0]
                            else:
                                # Assume it's raw base64
                                base64_data = image_data
                                mime_type = part.get("mime_type", "image/jpeg")

                            # Store file and get data URL for LLM
                            file_content = base64.b64decode(base64_data)
                            filename = part.get("name", "uploaded_image.jpg")

                            file_id = FileAttachmentService.store_file(
                                session_id=session_id,
                                filename=filename,
                                mime_type=mime_type,
                                file_content=file_content
                            )

                            # Check file size to determine if we should include full image or just reference
                            file_size_mb = len(file_content) / (1024 * 1024)

                            if file_size_mb > 1.0:  # If image is larger than 1MB, just reference it
                                # For large images, provide text description instead of full image data
                                content_parts.append({
                                    "type": "text",
                                    "text": f"[Image uploaded: {filename} ({file_size_mb:.1f}MB, {mime_type}) - stored with ID {file_id}. Use the read_uploaded_file tool to analyze this image.]"
                                })
                            else:
                                # For smaller images, include the full image data for vision models
                                data_url = f"data:{mime_type};base64,{base64_data}"
                                content_parts.append({
                                    "type": "image_url",
                                    "image_url": {"url": data_url},
                                    "name": filename,
                                    "size": f"{file_size_mb:.1f}MB"
                                })

                            logger.info(f"Processed image upload: {filename} (file_id: {file_id}, size: {file_size_mb:.1f}MB)")

                        except Exception as e:
                            logger.error(f"Error processing image upload: {e}")
                            content_parts.append({
                                "type": "text",
                                "text": f"[Error processing image: {part.get('name', 'unknown')}]"
                            })

                    elif part["type"] == "file":
                        # Handle file upload
                        has_files = True
                        try:
                            # Extract base64 data from data URL
                            file_data = part["data"]
                            if file_data.startswith("data:"):
                                # Parse data URL: data:application/pdf;base64,<data>
                                header, base64_data = file_data.split(",", 1)
                                mime_type = header.split(":")[1].split(";")[0]
                            else:
                                # Assume it's raw base64
                                base64_data = file_data
                                mime_type = part.get("mime_type", "application/octet-stream")

                            file_content = base64.b64decode(base64_data)
                            filename = part.get("name", "uploaded_file")

                            file_id = FileAttachmentService.store_file(
                                session_id=session_id,
                                filename=filename,
                                mime_type=mime_type,
                                file_content=file_content
                            )

                            # Build a metadata card instead of injecting raw content
                            file_size_mb = len(file_content) / (1024 * 1024)
                            page_count_str = ""
                            scanned_warning = ""
                            if mime_type == "application/pdf" or filename.lower().endswith(".pdf"):
                                try:
                                    from app.utils.pdf_extraction_utils import (
                                        detect_scanned_pages,
                                        get_pdf_page_count,
                                    )
                                    pc = get_pdf_page_count(file_content)
                                    if pc:
                                        page_count_str = f" | Pages: {pc}"
                                    scanned_pages = detect_scanned_pages(file_content)
                                    if scanned_pages:
                                        page_list = ", ".join(str(p) for p in scanned_pages)
                                        scanned_warning = (
                                            f"\n⚠️ {len(scanned_pages)} page(s) appear to contain scanned images "
                                            f"(pages {page_list}). Text extracted from these pages may be less "
                                            f"accurate — please verify important content directly from the original file."
                                        )
                                except Exception:
                                    pass

                            is_csv = mime_type == "text/csv" or filename.lower().endswith(".csv")
                            if is_csv:
                                tool_hint = (
                                    f"To inspect schema: get_csv_metadata(file_id=\"{file_id}\"). "
                                    f"To fetch rows by index (paginated, no data loss — use start_row to walk "
                                    f"the whole file accurately): "
                                    f"read_csv_chunk(file_id=\"{file_id}\", start_row=0, num_rows=100). "
                                    f"To filter by value: filter_csv_by_column(file_id=\"{file_id}\", "
                                    f"column_name=\"...\", filter_values=\"...\"). "
                                    f"To summarise columns: get_csv_column_summary(file_id=\"{file_id}\"). "
                                    f"Each call is capped at ~20K chars; specific lookups return in full, "
                                    f"larger windows are paginated via start_row."
                                )
                            else:
                                tool_hint = (
                                    f"Use read_uploaded_file(file_id=\"{file_id}\") to read this file's content."
                                )

                            metadata_card = (
                                f"[File uploaded: {filename}"
                                f" | ID: {file_id}"
                                f" | Size: {file_size_mb:.1f}MB"
                                f" | Type: {mime_type}"
                                f"{page_count_str}]"
                                f"{scanned_warning}\n"
                                f"{tool_hint}"
                            )
                            content_parts.append({"type": "text", "text": metadata_card})

                            logger.info(
                                "Processed file upload: %s (file_id: %s, %.1fMB)",
                                filename, file_id, file_size_mb,
                            )

                        except Exception as e:
                            logger.error(f"Error processing file upload: {e}")
                            content_parts.append({
                                "type": "text",
                                "text": f"[Error processing file: {part.get('name', 'unknown')}]"
                            })

                    elif part["type"] == "drive":
                        # Handle Google Drive file
                        has_files = True
                        try:
                            # For Google Drive files, we get webViewLink or file ID
                            drive_link = part["data"]
                            filename = part.get("name", "google_drive_file")
                            mime_type = part.get("mime_type", "application/octet-stream")

                            # If it's an image, try to download and process it like a regular image
                            if mime_type and mime_type.startswith("image/"):
                                try:
                                    # Download image from Google Drive
                                    image_content = await download_google_drive_image(drive_link, user_id)

                                    if image_content:
                                        # Store the downloaded image
                                        file_id = FileAttachmentService.store_file(
                                            session_id=session_id,
                                            filename=filename,
                                            mime_type=mime_type,
                                            file_content=image_content
                                        )

                                        # Check file size to determine if we should include full image or just reference
                                        file_size_mb = len(image_content) / (1024 * 1024)

                                        if file_size_mb > 1.0:  # If image is larger than 1MB, just reference it
                                            # For large images, provide text description instead of full image data
                                            content_parts.append({
                                                "type": "text",
                                                "text": f"[Google Drive image downloaded: {filename} ({file_size_mb:.1f}MB, {mime_type}) - stored with ID {file_id}. Use the read_uploaded_file tool to analyze this image.]"
                                            })
                                        else:
                                            # For smaller images, include the full image data for vision models
                                            base64_data = base64.b64encode(image_content).decode("utf-8")
                                            data_url = f"data:{mime_type};base64,{base64_data}"
                                            content_parts.append({
                                                "type": "image_url",
                                                "image_url": {"url": data_url},
                                                "name": filename,
                                                "size": f"{file_size_mb:.1f}MB"
                                            })

                                        logger.info(f"Downloaded and processed Google Drive image: {filename} (file_id: {file_id}, size: {file_size_mb:.1f}MB)")
                                    else:
                                        # Fallback to text description if download failed
                                        content_parts.append({
                                            "type": "text",
                                            "text": f"[Google Drive image: {filename} ({mime_type}) - Link: {drive_link}. Image download failed, only link available.]"
                                        })

                                except Exception as download_error:
                                    logger.error(f"Error downloading Google Drive image {filename}: {download_error}")
                                    # Fallback to text description
                                    content_parts.append({
                                        "type": "text",
                                        "text": f"[Google Drive image: {filename} ({mime_type}) - Link: {drive_link}. Image download failed: {download_error!s}]"
                                    })
                            else:
                                # For non-image files, download and process them
                                try:
                                    file_content, processed_text = await download_and_process_google_drive_file(
                                        drive_link, user_id, filename, mime_type
                                    )

                                    if file_content and processed_text:
                                        # For Google Workspace files, use the exported MIME type for storage validation
                                        google_workspace_mime_types = get_google_workspace_mime_types()
                                        storage_mime_type = google_workspace_mime_types.get(mime_type, mime_type)

                                        # Store the original file
                                        file_id = FileAttachmentService.store_file(
                                            session_id=session_id,
                                            filename=filename,
                                            mime_type=storage_mime_type,
                                            file_content=file_content
                                        )

                                        file_size_mb = len(file_content) / (1024 * 1024)

                                        # Create a clean file reference for UI display (simple text format)
                                        content_parts.append({
                                            "type": "text",
                                            "text": f"📎 {filename} ({file_size_mb:.1f}MB)"
                                        })

                                        # Add processed text as a separate internal content part for the LLM (not shown in UI)
                                        if processed_text:
                                            content_parts.append({
                                                "type": "text",
                                                "text": processed_text,
                                                "internal": True  # Mark as internal content for LLM processing only
                                            })

                                        logger.info(f"Downloaded and processed Google Drive file: {filename} (file_id: {file_id}, size: {file_size_mb:.1f}MB)")
                                    else:
                                        # Fallback to text description if download or processing failed
                                        content_parts.append({
                                            "type": "text",
                                            "text": f"[Google Drive file shared: {filename} ({mime_type}) - Link: {drive_link}. File download or processing failed, only link available.]"
                                        })

                                except Exception as process_error:
                                    logger.error(f"Error processing Google Drive file {filename}: {process_error}")
                                    # Fallback to text description
                                    content_parts.append({
                                        "type": "text",
                                        "text": f"[Google Drive file shared: {filename} ({mime_type}) - Link: {drive_link}. File processing failed: {process_error!s}]"
                                    })

                            logger.info(f"Processed Google Drive file: {filename} (link: {drive_link})")

                        except Exception as e:
                            logger.error(f"Error processing Google Drive file: {e}")
                            content_parts.append({
                                "type": "text",
                                "text": f"[Error processing Google Drive file: {part.get('name', 'unknown')}]"
                            })

            if content_parts:
                if has_files:
                    # Return multimodal content for LangChain
                    return content_parts
                # Text only - return simple string
                text_parts = [part["text"] for part in content_parts if part["type"] == "text"]
                return "\n".join(text_parts) if text_parts else ""

    except Exception as err:
        msg = f"Error parsing user input: {err!s}"
        logger.warning(msg)

    # Fallback to treating as simple text
    return query


def filter_internal_content_for_storage(content: Union[str, List[dict]]) -> Union[str, List[dict]]:
    """
    Filter out internal content parts that should not be displayed in the UI.
    This removes processed text content that was added for LLM processing only.
    """
    if isinstance(content, list):
        # Filter out parts marked as internal
        filtered_parts = []
        for part in content:
            if isinstance(part, dict) and part.get("internal"):
                # Skip internal parts
                continue
            filtered_parts.append(part)
        return filtered_parts
    # For string content, return as-is
    return content
