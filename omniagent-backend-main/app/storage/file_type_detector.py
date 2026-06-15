"""
File Type Detector - Smart file type detection for text-based files.

This module provides intelligent file type detection that goes beyond MIME types
and extensions, similar to how text editors like Notepad++ handle files.

Detection Strategy:
1. Known structured formats (CSV, JSON, PDF, etc.) - specific handlers
2. Common text extensions - fast path for known types
3. Content-based detection - analyze file content for text vs binary
4. Encoding detection - determine text encoding for proper reading
"""

import logging
import os
from enum import Enum
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


class FileTypeCategory(str, Enum):
    """
    File type categories for processing and validation.
    
    Each category determines how the file will be processed and displayed.
    """
    STRUCTURED_TEXT = "structured_text"      # CSV, JSON - need parsing
    DOCUMENT = "document"                     # PDF, DOCX - need extraction
    SPREADSHEET = "spreadsheet"               # XLSX, XLS
    PRESENTATION = "presentation"             # PPTX, PPT
    IMAGE = "image"                          # JPG, PNG, etc.
    PLAIN_TEXT = "plain_text"                # TXT, MD, LOG, SQL, PY, etc.
    UNKNOWN_TEXT = "unknown_text"            # Detected as text but unknown extension
    BINARY = "binary"                        # Truly binary files


# Known structured formats that need special processing
STRUCTURED_TEXT_TYPES = {
    "text/csv": [".csv"],
    "application/json": [".json"],
    "text/tab-separated-values": [".tsv"],
    "application/x-ndjson": [".jsonl", ".ndjson"],
}

# Document formats that need extraction
DOCUMENT_TYPES = {
    "application/pdf": [".pdf"],
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
    "application/msword": [".doc"],
    # Google Workspace formats (exported to Office formats)
    "application/vnd.google-apps.document": [".gdoc"],
}

# Spreadsheet formats
SPREADSHEET_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
    "application/vnd.ms-excel": [".xls"],
    "application/vnd.google-apps.spreadsheet": [".gsheet"],
}

# Presentation formats
PRESENTATION_TYPES = {
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": [".pptx"],
    "application/vnd.ms-powerpoint": [".ppt"],
    "application/vnd.google-apps.presentation": [".gslides"],
    "application/vnd.google-apps.form": [".gform"],
}

# Image formats
IMAGE_TYPES = {
    "image/jpeg": [".jpg", ".jpeg"],
    "image/png": [".png"],
    "image/gif": [".gif"],
    "image/webp": [".webp"],
    "image/svg+xml": [".svg"],
    "image/bmp": [".bmp"],
    "image/tiff": [".tiff", ".tif"],
}

# Comprehensive list of text-based file extensions
# This is the key to supporting "all text files like Notepad++"
TEXT_BASED_EXTENSIONS = {
    # Programming languages
    '.py', '.pyw',           # Python
    '.java',                 # Java
    '.cpp', '.cc', '.cxx', '.c', '.h', '.hpp',  # C/C++
    '.cs',                   # C#
    '.go',                   # Go
    '.rs',                   # Rust
    '.rb',                   # Ruby
    '.php',                  # PHP
    '.js', '.mjs', '.cjs',   # JavaScript
    '.ts', '.tsx',           # TypeScript
    '.jsx',                  # React JSX
    '.vue',                  # Vue
    '.swift',                # Swift
    '.kt', '.kts',           # Kotlin
    '.scala',                # Scala
    '.r',                    # R
    '.m',                    # MATLAB/Objective-C
    '.pl', '.pm',            # Perl
    '.lua',                  # Lua
    '.dart',                 # Dart
    '.ex', '.exs',           # Elixir
    
    # Shell scripts
    '.sh', '.bash', '.zsh', '.fish',  # Unix shells
    '.ps1', '.psm1',         # PowerShell
    '.bat', '.cmd',          # Windows batch
    
    # Database & Query languages
    '.sql',                  # SQL (THIS IS THE KEY ONE!)
    '.plsql', '.pls',        # PL/SQL
    '.hql',                  # HiveQL
    
    # Data & Config formats
    '.xml',                  # XML
    '.yaml', '.yml',         # YAML
    '.toml',                 # TOML
    '.ini', '.cfg', '.conf', '.config',  # Config files
    '.env',                  # Environment files
    '.properties',           # Java properties
    '.editorconfig',         # Editor config
    
    # Web technologies
    '.html', '.htm',         # HTML
    '.css', '.scss', '.sass', '.less',  # CSS and preprocessors
    '.svg',                  # SVG (text-based)
    
    # Documentation & Markup
    '.md', '.markdown',      # Markdown
    '.txt',                  # Plain text
    '.rst',                  # reStructuredText
    '.adoc', '.asciidoc',    # AsciiDoc
    '.tex',                  # LaTeX
    '.rtf',                  # Rich Text Format
    
    # Data formats (text-based)
    '.json',                 # JSON
    '.csv',                  # CSV
    '.tsv',                  # TSV
    '.jsonl', '.ndjson',     # JSON Lines
    
    # Logs & Debug
    '.log',                  # Log files
    '.out',                  # Output files
    '.err',                  # Error logs
    
    # Build & CI/CD
    '.dockerfile',           # Dockerfile
    '.makefile',             # Makefile
    '.gradle',               # Gradle
    '.maven',                # Maven
    '.rake',                 # Rake
    '.cmake',                # CMake
    
    # Version Control & Git
    '.gitignore', '.gitattributes', '.gitmodules',
    '.dockerignore',
    '.npmignore',
    
    # IDE & Editor configs
    '.vscode',
    '.idea',
    '.editorconfig',
}

# Special files without extensions that are text-based
TEXT_FILE_NAMES = {
    'dockerfile', 'makefile', 'rakefile', 'cmakelists.txt',
    'readme', 'license', 'changelog', 'authors', 'contributors',
    'copying', 'install', 'news', 'thanks', 'todo',
    'manifest', 'gemfile', 'podfile', 'cartfile',
}


def detect_file_type_category(
    filename: str,
    mime_type: str,
    content_sample: bytes
) -> FileTypeCategory:
    """
    Detect file category using multi-layer detection strategy.
    
    Args:
        filename: Name of the file
        mime_type: MIME type of the file
        content_sample: First few KB of file content for analysis
    
    Returns:
        FileTypeCategory enum value
    """
    filename_lower = filename.lower()
    mime_type_lower = mime_type.lower()
    
    # Layer 1: Known structured formats (need special processing)
    if _is_structured_format(filename_lower, mime_type_lower):
        return FileTypeCategory.STRUCTURED_TEXT
    
    # Layer 2: Document formats (need extraction)
    if _is_document_format(filename_lower, mime_type_lower):
        return FileTypeCategory.DOCUMENT
    
    # Layer 3: Spreadsheet formats
    if _is_spreadsheet_format(filename_lower, mime_type_lower):
        return FileTypeCategory.SPREADSHEET
    
    # Layer 4: Presentation formats
    if _is_presentation_format(filename_lower, mime_type_lower):
        return FileTypeCategory.PRESENTATION
    
    # Layer 5: Image formats
    if _is_image_format(filename_lower, mime_type_lower):
        return FileTypeCategory.IMAGE
    
    # Layer 6: Known text extensions (fast path - this is our expansion!)
    if _is_common_text_extension(filename_lower):
        return FileTypeCategory.PLAIN_TEXT
    
    # Layer 7: Content-based detection (for files with unknown extensions)
    if _is_likely_text_content(content_sample):
        return FileTypeCategory.UNKNOWN_TEXT
    
    # Layer 8: Binary fallback
    return FileTypeCategory.BINARY


def _is_structured_format(filename: str, mime_type: str) -> bool:
    """Check if file is a structured text format (CSV, JSON, etc.)"""
    # Check by MIME type
    if mime_type in STRUCTURED_TEXT_TYPES:
        return True
    
    # Check by extension
    for extensions in STRUCTURED_TEXT_TYPES.values():
        if any(filename.endswith(ext) for ext in extensions):
            return True
    
    return False


def _is_document_format(filename: str, mime_type: str) -> bool:
    """Check if file is a document format (PDF, DOCX, etc.)"""
    if mime_type in DOCUMENT_TYPES:
        return True
    
    for extensions in DOCUMENT_TYPES.values():
        if any(filename.endswith(ext) for ext in extensions):
            return True
    
    return False


def _is_spreadsheet_format(filename: str, mime_type: str) -> bool:
    """Check if file is a spreadsheet format"""
    if mime_type in SPREADSHEET_TYPES:
        return True
    
    for extensions in SPREADSHEET_TYPES.values():
        if any(filename.endswith(ext) for ext in extensions):
            return True
    
    return False


def _is_presentation_format(filename: str, mime_type: str) -> bool:
    """Check if file is a presentation format"""
    if mime_type in PRESENTATION_TYPES:
        return True
    
    for extensions in PRESENTATION_TYPES.values():
        if any(filename.endswith(ext) for ext in extensions):
            return True
    
    return False


def _is_image_format(filename: str, mime_type: str) -> bool:
    """Check if file is an image format"""
    if mime_type.startswith('image/') or mime_type in IMAGE_TYPES:
        return True
    
    for extensions in IMAGE_TYPES.values():
        if any(filename.endswith(ext) for ext in extensions):
            return True
    
    return False


def _is_common_text_extension(filename: str) -> bool:
    """
    Check if file has a known text-based extension.
    
    This is the KEY function that enables support for .sql, .py, .yaml, etc.
    """
    filename_lower = filename.lower()
    
    # Check standard text extensions
    for ext in TEXT_BASED_EXTENSIONS:
        if filename_lower.endswith(ext):
            return True
    
    # Check special files without extensions (Dockerfile, Makefile, etc.)
    base_name = os.path.basename(filename_lower)
    # Remove all extensions to get base name
    base_without_ext = base_name.split('.')[0]
    
    if base_without_ext in TEXT_FILE_NAMES:
        return True
    
    return False


def _is_likely_text_content(content_sample: bytes, sample_size: int = 8192) -> bool:
    """
    Detect if content is text-based using heuristics.
    
    This is similar to how the Unix 'file' command works.
    
    Args:
        content_sample: First chunk of file content
        sample_size: How many bytes to analyze
    
    Returns:
        True if content appears to be text, False if binary
    """
    if not content_sample:
        return False
    
    sample = content_sample[:sample_size]
    
    # Quick reject: null bytes are strong binary indicator
    # (except UTF-16/UTF-32 which we'll handle)
    if b'\x00' in sample:
        # Check if it might be UTF-16 or UTF-32
        try:
            sample.decode('utf-16')
            return True
        except (UnicodeDecodeError, UnicodeError):
            try:
                sample.decode('utf-32')
                return True
            except (UnicodeDecodeError, UnicodeError):
                return False  # Has null bytes but not UTF-16/32 = binary
    
    # Try UTF-8 decode (most common encoding)
    try:
        sample.decode('utf-8')
        return True
    except UnicodeDecodeError:
        pass
    
    # Try common encodings
    for encoding in ['latin-1', 'iso-8859-1', 'windows-1252', 'ascii']:
        try:
            sample.decode(encoding)
            return True
        except (UnicodeDecodeError, LookupError):
            continue
    
    # Heuristic: calculate ratio of printable ASCII characters
    # Text files should have high ratio of readable characters
    printable_count = sum(
        1 for b in sample
        if (32 <= b < 127) or b in (9, 10, 13)  # Printable ASCII + tab, newline, CR
    )
    
    if len(sample) == 0:
        return False
    
    printable_ratio = printable_count / len(sample)
    
    # If > 85% printable, likely text
    return printable_ratio > 0.85


def detect_text_encoding(content: bytes, sample_size: int = 8192) -> Tuple[str, float]:
    """
    Detect the encoding of text content.
    
    Args:
        content: File content bytes
        sample_size: How many bytes to sample for detection
    
    Returns:
        Tuple of (encoding_name, confidence)
        
    Note:
        This is a basic implementation. For production, consider using chardet library.
    """
    sample = content[:sample_size]
    
    # Try UTF-8 first (most common and universal)
    try:
        sample.decode('utf-8')
        return ('utf-8', 0.99)
    except UnicodeDecodeError:
        pass
    
    # Try other common encodings
    encoding_attempts = [
        ('latin-1', 0.7),
        ('iso-8859-1', 0.7),
        ('windows-1252', 0.7),
        ('ascii', 0.6),
        ('utf-16', 0.8),
        ('utf-32', 0.8),
    ]
    
    for encoding, confidence in encoding_attempts:
        try:
            sample.decode(encoding)
            return (encoding, confidence)
        except (UnicodeDecodeError, LookupError):
            continue
    
    # Fallback to utf-8 with error handling
    return ('utf-8', 0.3)


def get_all_supported_extensions() -> list[str]:
    """
    Get a comprehensive list of all supported file extensions.
    
    Returns:
        List of file extensions (including the dot)
    """
    all_extensions = set()
    
    # Add structured text extensions
    for extensions in STRUCTURED_TEXT_TYPES.values():
        all_extensions.update(extensions)
    
    # Add document extensions
    for extensions in DOCUMENT_TYPES.values():
        all_extensions.update(extensions)
    
    # Add spreadsheet extensions
    for extensions in SPREADSHEET_TYPES.values():
        all_extensions.update(extensions)
    
    # Add presentation extensions
    for extensions in PRESENTATION_TYPES.values():
        all_extensions.update(extensions)
    
    # Add image extensions
    for extensions in IMAGE_TYPES.values():
        all_extensions.update(extensions)
    
    # Add text extensions (THIS IS THE BIG EXPANSION)
    all_extensions.update(TEXT_BASED_EXTENSIONS)
    
    return sorted(all_extensions)


def get_supported_extensions_by_category() -> dict[str, list[str]]:
    """
    Get supported extensions organized by category.
    
    Returns:
        Dictionary mapping category names to lists of extensions
    """
    return {
        "structured_text": list({ext for exts in STRUCTURED_TEXT_TYPES.values() for ext in exts}),
        "documents": list({ext for exts in DOCUMENT_TYPES.values() for ext in exts}),
        "spreadsheets": list({ext for exts in SPREADSHEET_TYPES.values() for ext in exts}),
        "presentations": list({ext for exts in PRESENTATION_TYPES.values() for ext in exts}),
        "images": list({ext for exts in IMAGE_TYPES.values() for ext in exts}),
        "code": sorted([
            ext for ext in TEXT_BASED_EXTENSIONS
            if ext in {'.py', '.java', '.cpp', '.c', '.js', '.ts', '.go', '.rs', '.rb', '.php',
                      '.cs', '.swift', '.kt', '.scala', '.sql'}
        ]),
        "config": sorted([
            ext for ext in TEXT_BASED_EXTENSIONS
            if ext in {'.yaml', '.yml', '.xml', '.toml', '.ini', '.conf', '.env', '.properties'}
        ]),
        "web": sorted([
            ext for ext in TEXT_BASED_EXTENSIONS
            if ext in {'.html', '.htm', '.css', '.scss', '.sass', '.less', '.svg'}
        ]),
        "scripts": sorted([
            ext for ext in TEXT_BASED_EXTENSIONS
            if ext in {'.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd'}
        ]),
        "markup": sorted([
            ext for ext in TEXT_BASED_EXTENSIONS
            if ext in {'.md', '.txt', '.rst', '.adoc', '.tex'}
        ]),
    }

