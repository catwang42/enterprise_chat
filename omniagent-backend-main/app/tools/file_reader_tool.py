"""
File Reader Tool for Agent

This tool allows the agent to read uploaded file content using the FileAttachmentService.
It can read various file types including CSV, JSON, TXT, and ALL text-based formats
(SQL, Python, YAML, etc.) with intelligent encoding detection.

CSV files are always returned as a metadata card (schema, types, small preview).
The agent is expected to use the dedicated CSV tools (read_csv_chunk,
filter_csv_by_column, get_csv_column_summary) for actual data retrieval. This
keeps context bounded regardless of file size or how many CSVs are uploaded.
"""

import base64
import io
import json
import logging

import pandas as pd
from langchain_core.tools import tool

from app.storage.file_attachment_service import FileAttachmentService
from app.storage.file_type_detector import FileTypeCategory
from app.utils.csv_utils import extract_csv_metadata

logger = logging.getLogger(__name__)


@tool
def read_uploaded_file(file_id: str, max_rows: int = 1000) -> str:
    """
    Read the content of an uploaded file by its ID.

    This tool can read various file formats including:
    - CSV files (returns metadata card with schema + small preview; use
      read_csv_chunk / filter_csv_by_column / get_csv_column_summary for data)
    - JSON files (returns parsed content)
    - Text files (returns raw content)
    - PDF / DOCX / XLSX / PPTX (returns extracted text)

    Args:
        file_id: The ID of the uploaded file to read
        max_rows: Ignored for CSVs (use read_csv_chunk instead). Retained for
            backward compatibility with text-format readers.

    Returns:
        String containing the file content or structured metadata card
    """
    try:
        file_data = FileAttachmentService.get_file(file_id)

        if not file_data:
            return f"Error: File with ID '{file_id}' not found"

        logger.info(f"Reading file: {file_data.filename} ({file_data.mime_type})")

        category = file_data.category if hasattr(file_data, 'category') and file_data.category else None

        if category == FileTypeCategory.STRUCTURED_TEXT.value or \
           file_data.mime_type == "text/csv" or file_data.filename.lower().endswith(".csv"):
            return _read_csv_metadata_only(file_data, file_id)
        
        if file_data.mime_type == "application/json" or file_data.filename.lower().endswith(".json"):
            return _read_json_file(file_data)
        
        if category in (FileTypeCategory.PLAIN_TEXT.value, FileTypeCategory.UNKNOWN_TEXT.value) or \
           file_data.mime_type.startswith("text/") or \
           file_data.filename.lower().endswith((".txt", ".md", ".log")):
            # Use the new encoding-aware text reader (supports .sql, .py, .yaml, etc.)
            return _read_text_file_with_encoding_detection(file_data)
        
        if category == FileTypeCategory.IMAGE.value or file_data.mime_type.startswith("image/"):
            return _read_image_file(file_data)
        
        if file_data.filename.lower().endswith((".docx", ".doc")):
            return _read_docx_file(file_data)

        if category == FileTypeCategory.DOCUMENT.value or \
           file_data.mime_type == "application/pdf" or file_data.filename.lower().endswith(".pdf"):
            return _read_pdf_file(file_data)

        if category == FileTypeCategory.SPREADSHEET.value or \
           file_data.filename.lower().endswith((".xlsx", ".xls")):
            return _read_xlsx_file(file_data)

        if category == FileTypeCategory.PRESENTATION.value or \
           file_data.filename.lower().endswith((".pptx", ".ppt")):
            return _read_pptx_file(file_data)

        # Try to read as text first with encoding detection
        try:
            return _read_text_file_with_encoding_detection(file_data)
        except Exception:
            return f"File: {file_data.filename}\nSize: {file_data.file_size} bytes\nType: {file_data.mime_type}\nError: Binary file cannot be displayed as text"

    except Exception as e:
        logger.error(f"Error reading file {file_id}: {e}")
        return f"Error reading file: {e!s}"


def _read_csv_metadata_only(file_data, file_id: str) -> str:
    """
    Return a compact metadata card for a CSV file.

    Always used for CSVs regardless of size — the row data itself is fetched
    on demand by the agent via read_csv_chunk / filter_csv_by_column. This
    keeps the LLM context bounded by metadata size, not row count, even when
    multiple CSV files are uploaded in the same session.
    """
    try:
        metadata = extract_csv_metadata(file_data.content, sample_size=5)

        lines = [
            f"File: {file_data.filename}",
            f"File ID: {file_id}",
            f"Size: {metadata['size_mb']}MB | Rows: ~{metadata['row_count']:,} | Columns: {metadata['column_count']}",
            "",
            "Schema:",
        ]

        for col in metadata["columns"][:20]:
            dtype = metadata["column_types"].get(col, "unknown")
            lines.append(f"  - {col} ({dtype})")
        if len(metadata["columns"]) > 20:
            lines.append(f"  ... and {len(metadata['columns']) - 20} more columns")

        if metadata["sample_rows"]:
            lines.extend(["", f"Preview ({len(metadata['sample_rows'])} rows, first 5 columns):"])
            display_cols = metadata["columns"][:5]
            df_sample = pd.DataFrame(metadata["sample_rows"])[display_cols]
            lines.append(df_sample.to_string(index=False))
            if len(metadata["columns"]) > 5:
                lines.append(f"... and {len(metadata['columns']) - 5} more columns not shown")

        lines.extend([
            "",
            "To retrieve data, use:",
            f"  - read_csv_chunk(file_id='{file_id}', start_row=0, num_rows=100)",
            f"  - filter_csv_by_column(file_id='{file_id}', column_name='...', filter_values='...')",
            f"  - get_csv_column_summary(file_id='{file_id}')",
        ])

        return "\n".join(lines)

    except Exception as e:
        logger.error(f"Error reading CSV metadata for {file_id}: {e}")
        return (
            f"Error reading CSV {file_data.filename}: {e!s}\n"
            f"Try get_csv_metadata(file_id='{file_id}') for raw structure access."
        )


def _read_json_file(file_data) -> str:
    """Read and format JSON file content."""
    try:
        import json
        content = file_data.content.decode("utf-8")
        parsed_json = json.loads(content)

        info_lines = [
            f"File: {file_data.filename}",
            f"Size: {file_data.file_size} bytes",
            "JSON Content:",
            ""
        ]

        # Pretty print JSON with some limits
        json_str = json.dumps(parsed_json, indent=2)
        if len(json_str) > 5000:
            json_str = json_str[:5000] + "\n... (truncated)"

        info_lines.append(json_str)
        return "\n".join(info_lines)

    except Exception as e:
        logger.error(f"Error reading JSON file: {e}")
        return f"Error reading JSON file {file_data.filename}: {e!s}"


def _read_text_file(file_data) -> str:
    """Read and format text file content (legacy function - kept for compatibility)."""
    return _read_text_file_with_encoding_detection(file_data)


def _read_text_file_with_encoding_detection(file_data) -> str:
    """
    Read text file with robust encoding handling.
    
    Supports all text-based files (.sql, .py, .yaml, .xml, etc.) with
    intelligent encoding detection similar to how Notepad++ handles files.
    """
    try:
        # Try to use stored encoding if available
        encoding = getattr(file_data, 'file_encoding', 'utf-8')
        
        # Attempt to decode with detected/stored encoding
        try:
            content = file_data.content.decode(encoding)
            encoding_used = encoding
            encoding_note = ""
        except (UnicodeDecodeError, LookupError):
            # Fallback: try UTF-8
            try:
                content = file_data.content.decode('utf-8')
                encoding_used = 'utf-8'
                encoding_note = f" (fallback from {encoding})"
            except UnicodeDecodeError:
                # Last resort: decode with error replacement
                content = file_data.content.decode('utf-8', errors='replace')
                encoding_used = 'utf-8'
                encoding_note = " (with character replacements - some characters could not be decoded)"
        
        # Calculate file statistics
        lines = content.split('\n')
        num_lines = len(lines)
        
        # Determine file type/language from extension for display
        file_ext = file_data.filename.lower().split('.')[-1] if '.' in file_data.filename else 'text'
        file_type_display = {
            'sql': 'SQL',
            'py': 'Python',
            'js': 'JavaScript',
            'ts': 'TypeScript',
            'java': 'Java',
            'cpp': 'C++',
            'c': 'C',
            'go': 'Go',
            'rs': 'Rust',
            'rb': 'Ruby',
            'php': 'PHP',
            'yaml': 'YAML',
            'yml': 'YAML',
            'xml': 'XML',
            'html': 'HTML',
            'css': 'CSS',
            'sh': 'Shell Script',
            'bash': 'Bash Script',
            'json': 'JSON',
            'md': 'Markdown',
            'txt': 'Text',
        }.get(file_ext, file_ext.upper())
        
        # Build formatted response
        info_lines = [
            f"📄 **File:** {file_data.filename}",
            f"📊 **Type:** {file_type_display}",
            f"📏 **Size:** {file_data.file_size:,} bytes",
            f"📐 **Lines:** {num_lines:,}",
            f"🔤 **Encoding:** {encoding_used}{encoding_note}",
            "",
        ]
        
        # Truncate if too large for context
        max_chars = 50000  # Reasonable limit for LLM context
        truncated = len(content) > max_chars
        
        if truncated:
            display_content = content[:max_chars]
            info_lines.append(
                f"⚠️  **Note:** Content truncated (showing first {max_chars:,} of {len(content):,} characters)\n"
            )
        else:
            display_content = content
        
        info_lines.extend([
            "--- **CONTENT START** ---",
            display_content,
            "--- **CONTENT END** ---"
        ])
        
        if truncated:
            info_lines.append(f"\n⚠️  ... ({len(content) - max_chars:,} characters truncated)")
        
        return "\n".join(info_lines)
    
    except Exception as e:
        logger.error(f"Error reading text file {file_data.filename}: {e}")
        return f"Error reading text file {file_data.filename}: {e!s}"


def _read_image_file(file_data) -> str:
    """Read and format image file information."""
    try:
        file_size_mb = file_data.file_size / (1024 * 1024)

        info_lines = [
            f"File: {file_data.filename}",
            f"Size: {file_data.file_size} bytes ({file_size_mb:.1f} MB)",
            f"Type: {file_data.mime_type}",
            "Image Analysis:",
            ""
        ]

        # Try to get basic image info using PIL if available
        try:
            import io

            from PIL import Image

            image_io = io.BytesIO(file_data.content)
            with Image.open(image_io) as img:
                info_lines.extend([
                    f"- Dimensions: {img.width} x {img.height} pixels",
                    f"- Mode: {img.mode}",
                    f"- Format: {img.format}",
                    ""
                ])

                # If image is small enough, provide base64 data URL for vision models
                if file_size_mb <= 5.0:  # Increased limit to 5MB for better support
                    base64_data = base64.b64encode(file_data.content).decode("utf-8")
                    data_url = f"data:{file_data.mime_type};base64,{base64_data}"
                    info_lines.extend([
                        "",
                        "🖼️ **VISUAL CONTENT ANALYSIS**:",
                        "This image can be analyzed by vision-capable models. The image data is provided below in base64 format.",
                        "",
                        "**Image for AI Vision Analysis:**",
                        data_url,
                        "",
                        "**Instructions for AI:** Please analyze this image and describe:",
                        "- What you can see in the image (objects, people, text, UI elements, etc.)",
                        "- Any text content visible in the image",
                        "- The context and purpose of the image (screenshot, diagram, photo, etc.)",
                        "- Any relevant details that would help understand the content",
                        ""
                    ])
                else:
                    info_lines.extend([
                        "",
                        "🖼️ **LARGE IMAGE NOTICE**:",
                        f"Image is {file_size_mb:.1f}MB (above 5MB limit for vision analysis).",
                        "Only metadata provided. Consider resizing image for visual content analysis.",
                        ""
                    ])

        except ImportError:
            info_lines.append("PIL not available - basic image info only")
        except Exception as img_error:
            info_lines.append(f"Could not analyze image: {img_error}")

        return "\n".join(info_lines)

    except Exception as e:
        logger.error(f"Error reading image file: {e}")
        return f"Error reading image file {file_data.filename}: {e!s}"


def _read_pdf_file(file_data) -> str:
    """
    Extract text from a PDF using pymupdf (with OCR fallback for scanned pages).

    Output is hard-capped at 50,000 characters to match the DOCX/PPTX/text
    behavior and prevent context overflow on large or heavily-scanned PDFs.
    Pages are appended in order until the cap is reached; remaining pages are
    omitted with a clear truncation note.
    """
    from app.utils.pdf_extraction_utils import extract_pdf_pages, get_pdf_page_count

    max_chars = 50_000

    try:
        file_size_mb = file_data.file_size / (1024 * 1024)
        total_pages = get_pdf_page_count(file_data.content)

        pages = extract_pdf_pages(file_data.content, use_ocr=True)

        header = (
            f"File: {file_data.filename}\n"
            f"Size: {file_size_mb:.1f} MB | Pages: {total_pages} | Type: PDF\n"
            f"Pages extracted: {len(pages)}"
        )
        if total_pages and total_pages > len(pages):
            header += f" (Total pages in document: {total_pages})"
        header += "\n"

        if not pages:
            return header + "No text could be extracted from this PDF."

        body_parts: list[str] = []
        running_chars = 0
        pages_included = 0
        for page_num, text in pages:
            stripped = text.strip()
            block = (
                f"--- Page {page_num} ---\n{stripped}"
                if stripped
                else f"--- Page {page_num} --- [no extractable text]"
            )
            if running_chars + len(block) > max_chars and pages_included > 0:
                # Stop here so the next page boundary is the truncation point
                # rather than splitting a page mid-paragraph.
                body_parts.append(
                    f"\n⚠️ Content truncated at {max_chars:,} characters "
                    f"({pages_included} of {len(pages)} pages included). "
                    "For accurate answers about pages beyond this point, ask the "
                    "user to narrow the question to specific page numbers or "
                    "sections, or split the PDF into smaller documents."
                )
                break
            body_parts.append(block)
            running_chars += len(block)
            pages_included += 1

        body = "\n\n".join(body_parts)
        return header + body

    except Exception as e:
        logger.error("Error reading PDF file %s: %s", file_data.filename, e)
        return f"Error reading PDF file {file_data.filename}: {e!s}"


def _read_docx_file(file_data) -> str:
    """Extract text and tables from a DOCX/DOC file."""
    import io

    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(io.BytesIO(file_data.content))
        file_size_mb = file_data.file_size / (1024 * 1024)

        sections: list[str] = [
            f"File: {file_data.filename}",
            f"Size: {file_size_mb:.1f} MB | Type: Word Document",
            "",
        ]

        total_chars = 0
        max_chars = 50_000

        for block in doc.element.body:
            if total_chars >= max_chars:
                sections.append(f"\n⚠️ Content truncated at {max_chars:,} characters.")
                break

            tag = block.tag.split("}")[-1] if "}" in block.tag else block.tag

            if tag == "p":
                # Wrap raw XML element in high-level Paragraph so .style.name and .text work correctly
                para = Paragraph(block, doc)
                style_name = para.style.name if para.style else ""
                text = para.text.strip()
                if not text:
                    continue
                if "Heading" in style_name:
                    sections.append(f"\n### {text}")
                else:
                    sections.append(text)
                total_chars += len(text)

            elif tag == "tbl":
                # Wrap raw XML element in high-level Table so row/cell text extraction works correctly
                tbl = Table(block, doc)
                table_lines = []
                for i, row in enumerate(tbl.rows):
                    cell_texts = [cell.text.strip() for cell in row.cells]
                    table_lines.append("| " + " | ".join(cell_texts) + " |")
                    if i == 0:
                        table_lines.append("|" + "|".join(["---"] * len(cell_texts)) + "|")
                if table_lines:
                    sections.append("\n" + "\n".join(table_lines))
                    total_chars += sum(len(line) for line in table_lines)

        if len(sections) <= 3:
            return "\n".join(sections) + "\nNo readable text found in this document."

        return "\n".join(sections)

    except Exception as e:
        logger.error("Error reading DOCX file %s: %s", file_data.filename, e)
        return f"Error reading Word document {file_data.filename}: {e!s}"


def _read_xlsx_file(file_data) -> str:
    """Extract sheet data from XLSX or XLS files."""
    import io

    try:
        file_size_mb = file_data.file_size / (1024 * 1024)
        filename_lower = file_data.filename.lower()
        sections: list[str] = [
            f"File: {file_data.filename}",
            f"Size: {file_size_mb:.1f} MB | Type: Spreadsheet",
            "",
        ]

        if filename_lower.endswith(".xls"):
            import xlrd
            wb = xlrd.open_workbook(file_contents=file_data.content)
            sheet_names = wb.sheet_names()

            for sheet_name in sheet_names[:5]:  # cap at 5 sheets
                sheet = wb.sheet_by_name(sheet_name)
                sections.append(f"\n### Sheet: {sheet_name} ({sheet.nrows} rows × {sheet.ncols} cols)")
                rows_to_show = min(sheet.nrows, 100)
                for rx in range(rows_to_show):
                    row = [str(sheet.cell_value(rx, cx)) for cx in range(sheet.ncols)]
                    sections.append("| " + " | ".join(row) + " |")
                    if rx == 0:
                        sections.append("|" + "|".join(["---"] * sheet.ncols) + "|")
                if sheet.nrows > 100:
                    sections.append(f"... ({sheet.nrows - 100} more rows not shown)")

        else:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(file_data.content), read_only=True, data_only=True)
            sheet_names = wb.sheetnames

            for sheet_name in sheet_names[:5]:  # cap at 5 sheets
                ws = wb[sheet_name]
                sections.append(f"\n### Sheet: {sheet_name} ({ws.max_row} rows × {ws.max_column} cols)")
                header_written = False
                rows_shown = 0
                for row in ws.iter_rows(values_only=True):
                    if rows_shown >= 100:
                        remaining = (ws.max_row or 0) - rows_shown
                        if remaining > 0:
                            sections.append(f"... ({remaining} more rows not shown)")
                        break
                    cells = [str(c) if c is not None else "" for c in row]
                    sections.append("| " + " | ".join(cells) + " |")
                    if not header_written:
                        sections.append("|" + "|".join(["---"] * len(cells)) + "|")
                        header_written = True
                    rows_shown += 1

            wb.close()

        if len(sheet_names) > 5:
            sections.append(f"\n⚠️ Only first 5 of {len(sheet_names)} sheets shown.")

        return "\n".join(sections)

    except Exception as e:
        logger.error("Error reading spreadsheet %s: %s", file_data.filename, e)
        return f"Error reading spreadsheet {file_data.filename}: {e!s}"


def _read_pptx_file(file_data) -> str:
    """Extract slide text and speaker notes from PPTX/PPT files."""
    import io

    try:
        file_size_mb = file_data.file_size / (1024 * 1024)
        filename_lower = file_data.filename.lower()
        sections: list[str] = [
            f"File: {file_data.filename}",
            f"Size: {file_size_mb:.1f} MB | Type: Presentation",
            "",
        ]

        if filename_lower.endswith(".ppt"):
            return "\n".join(sections) + (
                "⚠️ Legacy .ppt format is not directly readable. "
                "Please convert to .pptx and re-upload."
            )

        from pptx import Presentation
        from pptx.util import Pt

        prs = Presentation(io.BytesIO(file_data.content))
        total_slides = len(prs.slides)
        sections.append(f"Total Slides: {total_slides}\n")

        total_chars = 0
        max_chars = 50_000

        for i, slide in enumerate(prs.slides, 1):
            if total_chars >= max_chars:
                sections.append(f"\n⚠️ Content truncated at {max_chars:,} characters.")
                break

            slide_lines = [f"--- Slide {i} ---"]

            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        slide_lines.append(text)
                        total_chars += len(text)

            # Speaker notes
            if slide.has_notes_slide:
                notes_text = slide.notes_slide.notes_text_frame.text.strip()
                if notes_text:
                    slide_lines.append(f"[Notes: {notes_text}]")
                    total_chars += len(notes_text)

            if len(slide_lines) > 1:
                sections.extend(slide_lines)
                sections.append("")

        return "\n".join(sections)

    except Exception as e:
        logger.error("Error reading presentation %s: %s", file_data.filename, e)
        return f"Error reading presentation {file_data.filename}: {e!s}"


@tool
def list_uploaded_files(session_id: str) -> str:
    """
    List all files uploaded in the current conversation session.

    Args:
        session_id: The session ID to list files for

    Returns:
        String containing information about all uploaded files in the session
    """
    try:
        files = FileAttachmentService.get_session_files(session_id)

        if not files:
            return "No files have been uploaded in this conversation session."

        info_lines = [f"Uploaded files in session {session_id}:", ""]

        for i, file_data in enumerate(files, 1):
            size_mb = file_data.file_size / (1024 * 1024)
            info_lines.append(
                f"{i}. {file_data.filename} (ID: {file_data.file_id})"
                f"\n   - Size: {size_mb:.1f}MB"
                f"\n   - Type: {file_data.mime_type}"
                f"\n   - Uploaded: {file_data.created_at}"
                f"\n"
            )

        return "\n".join(info_lines)

    except Exception as e:
        logger.error(f"Error listing files for session {session_id}: {e}")
        return f"Error listing files: {e!s}"
