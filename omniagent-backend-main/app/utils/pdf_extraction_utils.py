"""
PDF Extraction Utilities

Provides a single, shared PDF text extraction function used by:
  - app/tools/file_reader_tool.py
  - app/utils/google_drive_utils.py
  - app/agents/agent_utils.py (system context PDFs)

Uses pymupdf (fitz) for text extraction and pytesseract for OCR on
scanned pages where text extraction yields fewer than MIN_TEXT_CHARS characters.

No page cap is enforced here — callers control how many pages they consume.
"""

import io
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Pages with fewer than this many characters after extraction are treated as scanned
MIN_TEXT_CHARS = 50

# Embedded images smaller than this fraction of the page area are considered
# decorative (logos, icons, borders) and do not trigger OCR
MIN_IMAGE_AREA_FRACTION = 0.10


def extract_pdf_pages(
    file_bytes: bytes,
    max_pages: Optional[int] = None,
    use_ocr: bool = True,
) -> list[tuple[int, str]]:
    """
    Extract text from every page of a PDF.

    For pages where pymupdf returns fewer than MIN_TEXT_CHARS, pytesseract
    OCR is attempted on a rendered image of the page (300 DPI).

    Args:
        file_bytes: Raw PDF bytes
        max_pages: If set, stop after this many pages (None = all pages)
        use_ocr: Whether to attempt pytesseract OCR on low-text pages

    Returns:
        List of (page_number_1based, text) tuples. Empty-text pages are
        included with an empty string so callers know they exist.
    """
    try:
        import fitz  # pymupdf
    except ImportError:
        logger.warning("pymupdf (fitz) not installed — falling back to PyPDF2")
        return _extract_pdf_pages_pypdf2(file_bytes, max_pages)

    results: list[tuple[int, str]] = []

    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")

        if doc.needs_pass:
            logger.warning("PDF is password-protected — cannot extract text")
            return [(-1, "[This PDF is password-protected and cannot be read without the password.]")]

        total_pages = len(doc)
        pages_to_read = min(total_pages, max_pages) if max_pages else total_pages

        for page_idx in range(pages_to_read):
            page = doc[page_idx]
            page_num = page_idx + 1
            text = page.get_text("text")

            if use_ocr:
                text_is_sparse = len(text.strip()) < MIN_TEXT_CHARS
                has_substantial_image = _has_substantial_image(page)

                if text_is_sparse:
                    # No meaningful text at all — OCR the whole rendered page
                    text = _ocr_page(page, page_num)
                elif has_substantial_image:
                    # Slide/page has some text overlay but also a large embedded
                    # image (e.g. a presentation slide with a screenshot). Merge.
                    ocr_text = _ocr_page(page, page_num)
                    if ocr_text.strip():
                        text = text.strip() + "\n\n[Image content via OCR]\n" + ocr_text.strip()

            results.append((page_num, text))

        doc.close()

    except Exception as e:
        logger.error("pymupdf extraction failed: %s", e)
        return _extract_pdf_pages_pypdf2(file_bytes, max_pages)

    return results


def format_pdf_text(
    pages: list[tuple[int, str]],
    filename: str,
    total_pages: Optional[int] = None,
) -> str:
    """
    Format extracted PDF pages into a single string suitable for LLM context.

    Args:
        pages: Output of extract_pdf_pages()
        filename: Original filename (for the header)
        total_pages: Actual total page count (for the note when truncated)

    Returns:
        Formatted multi-page text string
    """
    header_lines = [f"File: {filename}", f"Pages extracted: {len(pages)}"]
    if total_pages and total_pages > len(pages):
        header_lines.append(f"(Total pages in document: {total_pages})")
    header_lines.append("")

    body_parts = []
    for page_num, text in pages:
        if text.strip():
            body_parts.append(f"--- Page {page_num} ---\n{text.strip()}")
        else:
            body_parts.append(f"--- Page {page_num} --- [no extractable text]")

    return "\n".join(header_lines) + "\n" + "\n\n".join(body_parts)


def get_pdf_page_count(file_bytes: bytes) -> int:
    """Return the number of pages in a PDF, or 0 on error."""
    try:
        import fitz
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        count = len(doc)
        doc.close()
        return count
    except Exception:
        try:
            import PyPDF2
            return len(PyPDF2.PdfReader(io.BytesIO(file_bytes)).pages)
        except Exception:
            return 0


def detect_scanned_pages(file_bytes: bytes) -> list[int]:
    """
    Quickly scan all pages and return 1-based page numbers that appear to be
    scanned images (i.e. text extraction yields fewer than MIN_TEXT_CHARS).

    No OCR is performed — this is a lightweight pass used at upload time to
    warn users that some pages may have lower text accuracy.

    Returns:
        List of 1-based page numbers that are likely scanned. Empty list if
        all pages have sufficient extractable text or if the PDF cannot be read.
    """
    try:
        import fitz
    except ImportError:
        return []

    scanned: list[int] = []
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        for page_idx in range(len(doc)):
            text = doc[page_idx].get_text("text")
            if len(text.strip()) < MIN_TEXT_CHARS:
                scanned.append(page_idx + 1)
        doc.close()
    except Exception as e:
        logger.warning("detect_scanned_pages failed: %s", e)

    return scanned


# ── private helpers ────────────────────────────────────────────────────────────

def _has_substantial_image(page) -> bool:
    """
    Return True if the page contains at least one embedded image that occupies
    more than MIN_IMAGE_AREA_FRACTION of the page area.

    Skips tiny decorative images (logos, icons, borders) that would otherwise
    trigger an unnecessary and slow OCR pass on clean text pages.
    """
    page_rect = page.rect
    page_area = page_rect.width * page_rect.height
    if page_area == 0:
        return False

    for img in page.get_images(full=True):
        xref = img[0]
        # get_image_rects returns the bounding boxes where this image is drawn
        rects = page.get_image_rects(xref)
        for rect in rects:
            image_area = rect.width * rect.height
            if image_area / page_area >= MIN_IMAGE_AREA_FRACTION:
                return True

    return False


def _ocr_page(page, page_num: int) -> str:
    """Render a pymupdf page as an image and run pytesseract OCR on it."""
    try:
        import pytesseract
        from PIL import Image

        # 300 DPI rendering for acceptable OCR quality
        pixmap = page.get_pixmap(dpi=300)
        img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)

        # Correct physical page rotation so Tesseract reads top-to-bottom
        rotation = page.rotation
        if rotation == 90:
            img = img.rotate(-90, expand=True)
        elif rotation == 180:
            img = img.rotate(180, expand=True)
        elif rotation == 270:
            img = img.rotate(90, expand=True)

        text = pytesseract.image_to_string(img)
        if text.strip():
            logger.debug("OCR page %d: extracted %d chars", page_num, len(text))
        return text

    except ImportError:
        logger.debug("pytesseract or Pillow not installed — skipping OCR for page %d", page_num)
        return ""
    except Exception as e:
        logger.warning("OCR failed for page %d: %s", page_num, e)
        return ""


def _extract_pdf_pages_pypdf2(
    file_bytes: bytes,
    max_pages: Optional[int],
) -> list[tuple[int, str]]:
    """Fallback extractor using PyPDF2 (no OCR, still no page cap)."""
    try:
        import PyPDF2
        reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
        total = len(reader.pages)
        limit = min(total, max_pages) if max_pages else total
        results = []
        for i in range(limit):
            try:
                text = reader.pages[i].extract_text() or ""
            except Exception:
                text = ""
            results.append((i + 1, text))
        return results
    except Exception as e:
        logger.error("PyPDF2 fallback also failed: %s", e)
        return []
