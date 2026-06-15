"""
Utility functions for converting Markdown to PDF with smart page breaks.
Uses weasyprint for high-quality PDF generation with CSS page-break support.
"""

import logging
import re
from typing import Optional

import markdown
from weasyprint import HTML, CSS

logger = logging.getLogger(__name__)


def _clean_emoji_rendering(html_content: str) -> str:
    """
    Replace emoji characters with clean Unicode symbols for PDF rendering.
    Weasyprint cannot render emojis without shadow artifacts, so we replace them
    with regular Unicode characters that look similar but render cleanly.
    
    Reference: https://github.com/Kozea/WeasyPrint/issues/568
    """
    # Emoji to clean Unicode replacements
    # Using ⬤ (U+2B24 BLACK LARGE CIRCLE) - larger and more prominent than ●
    emoji_replacements = {
        # Colored circles - replace with styled large bullet (more emoji-like)
        '🟢': '<span style="color: #10B981; font-size: 1.2em; line-height: 1;">⬤</span>',  # Green circle
        '🔴': '<span style="color: #EF4444; font-size: 1.2em; line-height: 1;">⬤</span>',  # Red circle
        '🟠': '<span style="color: #F59E0B; font-size: 1.2em; line-height: 1;">⬤</span>',  # Orange circle
        '🟡': '<span style="color: #FBBF24; font-size: 1.2em; line-height: 1;">⬤</span>',  # Yellow circle
        '🟤': '<span style="color: #92400E; font-size: 1.2em; line-height: 1;">⬤</span>',  # Brown circle
        '🔵': '<span style="color: #3B82F6; font-size: 1.2em; line-height: 1;">⬤</span>',  # Blue circle
        '🟣': '<span style="color: #9333EA; font-size: 1.2em; line-height: 1;">⬤</span>',  # Purple circle
        
        # Checkmarks and X marks
        '✅': '<span style="color: #10B981; font-weight: bold; font-size: 1.1em;">✓</span>',  # Checkmark
        '❌': '<span style="color: #EF4444; font-weight: bold; font-size: 1.1em;">✗</span>',  # X mark
        '✔️': '<span style="color: #10B981; font-weight: bold; font-size: 1.1em;">✓</span>',  # Checkmark (with variation selector)
        '✔': '<span style="color: #10B981; font-weight: bold; font-size: 1.1em;">✓</span>',   # Checkmark (without variation selector)
        '❎': '<span style="color: #10B981; font-weight: bold; font-size: 1.1em;">☑</span>',   # Ballot box with check
        
        # Warning signs - remove variation selector that causes emoji rendering
        '⚠️': '<span style="color: #F59E0B; font-weight: bold; font-size: 1.1em;">⚠</span>',  # Warning (with variation selector)
        '⚠': '<span style="color: #F59E0B; font-weight: bold; font-size: 1.1em;">⚠</span>',   # Warning (without variation selector)
        
        # Info and other indicators
        'ℹ️': '<span style="color: #3B82F6; font-weight: bold; font-size: 1.1em;">ℹ</span>',  # Info
        '❗': '<span style="color: #EF4444; font-weight: bold; font-size: 1.1em;">!</span>',   # Exclamation
    }
    
    # Apply replacements
    for emoji, replacement in emoji_replacements.items():
        html_content = html_content.replace(emoji, replacement)
    
    # Catch any remaining emoji characters and wrap them to at least try to minimize shadows
    # This is a fallback for emojis not in our replacement map
    emoji_pattern = re.compile(
        '['
        '\U0001F600-\U0001F64F'  # emoticons
        '\U0001F300-\U0001F5FF'  # symbols & pictographs
        '\U0001F680-\U0001F6FF'  # transport & map symbols
        '\U0001F700-\U0001F77F'  # alchemical symbols
        '\U0001F780-\U0001F7FF'  # Geometric Shapes Extended
        '\U0001F800-\U0001F8FF'  # Supplemental Arrows-C
        '\U0001F900-\U0001F9FF'  # Supplemental Symbols and Pictographs
        '\U0001FA00-\U0001FA6F'  # Chess Symbols
        '\U0001FA70-\U0001FAFF'  # Symbols and Pictographs Extended-A
        ']+',
        flags=re.UNICODE
    )
    
    # Wrap any remaining emojis with styling to minimize shadow effect
    html_content = emoji_pattern.sub(r'<span class="emoji-fallback">\g<0></span>', html_content)
    
    return html_content


def markdown_to_pdf(
    md_content: str,
    agent_name: Optional[str] = None,
    timestamp: Optional[str] = None
) -> bytes:
    """
    Convert Markdown content to PDF with smart page breaks and professional formatting.
    
    Args:
        md_content: Markdown text content
        agent_name: Optional agent name for header
        timestamp: Optional timestamp string for header
        
    Returns:
        bytes: PDF file content
        
    Raises:
        ValueError: If content is empty
        Exception: If PDF generation fails
    """
    if not md_content.strip():
        raise ValueError("Markdown content cannot be empty")
    
    try:
        # Convert markdown to HTML with extensions for tables, code highlighting
        html_content = markdown.markdown(
            md_content,
            extensions=['extra', 'tables', 'fenced_code', 'codehilite'],
            extension_configs={
                'codehilite': {
                    'css_class': 'highlight',
                    'guess_lang': False
                }
            }
        )
        
        # Preprocess HTML to add classes for better page break control
        html_content = _add_page_break_hints(html_content)
        
        # Clean up emoji rendering to prevent black shadows
        html_content = _clean_emoji_rendering(html_content)
        
        # Create styled HTML document with CSS for page breaks
        styled_html = _create_styled_html(html_content, agent_name, timestamp)
        
        # Generate PDF using weasyprint
        pdf_bytes = HTML(string=styled_html).write_pdf()
        
        logger.info(f"Successfully generated PDF ({len(pdf_bytes)} bytes)")
        return pdf_bytes
        
    except Exception as e:
        logger.error(f"Failed to generate PDF: {e}")
        raise


def _add_page_break_hints(html_content: str) -> str:
    """
    Preprocess HTML to add classes for elements that should stay together.
    Prevents labels like "SQL Query:" from being separated from their code blocks.
    """
    # Pattern to find paragraphs with labels ending in colon followed by pre/code blocks
    # Examples: "SQL Query:", "Interpretation:", "Purpose:", etc.
    patterns_to_fix = [
        # <p><strong>Label:</strong></p> followed by <pre>
        (r'(<p><strong>[^<]+:</strong></p>)\s*(<pre>)', r'<div class="keep-together">\1\2'),
        # <p>Label:</p> followed by <pre>
        (r'(<p>[^<]*[A-Z][^<]*:</p>)\s*(<pre>)', r'<div class="keep-together">\1\2'),
        # <p><strong>Label:</strong> text</p> (but keep as-is, add class)
        (r'<p>(<strong>(?:SQL Query|Query|Purpose|Interpretation|Recommendation|Key Insights|Data Source|Query Type|Execution Date):</strong>[^<]*)</p>',
         r'<p class="section-label">\1</p>'),
    ]
    
    for pattern, replacement in patterns_to_fix:
        html_content = re.sub(pattern, replacement, html_content, flags=re.IGNORECASE)
    
    # Close any opened keep-together divs before the next major section
    # Find </pre> tags and close the div after them if one was opened
    html_content = re.sub(
        r'(</pre>)(</div>)?(\s*)(<h[123]|<hr|<table)',
        r'\1</div>\3\4',
        html_content
    )
    
    return html_content


def _create_styled_html(content: str, agent_name: Optional[str], timestamp: Optional[str]) -> str:
    """Create full HTML document with CSS styling for PDF generation."""
    
    # Build header section if metadata is provided
    header_html = ""
    if agent_name or timestamp:
        header_html = '<div class="document-header">'
        header_html += '<h1 class="header-title">Message Export</h1>'
        header_html += '<div class="header-meta">'
        if agent_name:
            header_html += f'<p><strong>Agent:</strong> {agent_name}</p>'
        if timestamp:
            header_html += f'<p><strong>Exported:</strong> {timestamp}</p>'
        header_html += '</div>'
        header_html += '</div>'
        header_html += '<hr class="header-divider">'
    
    # Build footer section
    footer_html = '<div class="document-footer"><p>Exported from OmniAgent</p></div>'
    
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Document Export</title>
    <style>
        /* Base styling */
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        @page {{
            size: A4;
            margin: 0.75in;
            @bottom-right {{
                content: "Page " counter(page) " of " counter(pages);
                font-size: 9pt;
                color: #666;
            }}
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #1f2937;
            font-size: 11pt;
            word-wrap: break-word;     /* Ensure all content can wrap */
            overflow-wrap: break-word;  /* Additional wrapping support */
        }}
        
        /* Header styling */
        .document-header {{
            margin-bottom: 20px;
        }}
        
        .header-title {{
            color: #00B14F;
            font-size: 18pt;
            margin-bottom: 8px;
        }}
        
        .header-meta {{
            color: #6b7280;
            font-size: 9pt;
        }}
        
        .header-meta p {{
            margin: 2px 0;
        }}
        
        .header-divider {{
            border: none;
            border-top: 2px solid #e5e7eb;
            margin: 15px 0 25px 0;
        }}
        
        /* Footer styling */
        .document-footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e5e7eb;
            text-align: center;
        }}
        
        .document-footer p {{
            color: #9ca3af;
            font-size: 9pt;
            margin: 0;
        }}
        
        /* Headings - smart page breaks */
        h1 {{
            font-size: 16pt;
            font-weight: 700;
            margin: 20px 0 12px;
            color: #111827;
            page-break-after: avoid;
            word-wrap: break-word;     /* Handle very long headings */
            overflow-wrap: break-word;
        }}
        
        h1:not(:first-of-type) {{
            page-break-before: always;
        }}
        
        h2 {{
            font-size: 14pt;
            font-weight: 600;
            margin: 18px 0 10px;
            color: #1f2937;
            page-break-after: avoid;
            word-wrap: break-word;     /* Handle very long headings */
            overflow-wrap: break-word;
        }}
        
        
        h3 {{
            font-size: 12pt;
            font-weight: 600;
            margin: 14px 0 8px;
            color: #374151;
            page-break-after: avoid;
            word-wrap: break-word;     /* Handle very long headings */
            overflow-wrap: break-word;
        }}
        
        /* Paragraphs */
        p {{
            margin-bottom: 10px;
        }}
        
        /* Strong text for section labels like "Interpretation:" */
        p strong {{
            font-weight: 600;
            color: #111827;
        }}
        
        /* Section labels - keep with following content */
        .section-label {{
            page-break-after: avoid !important;
            margin-top: 15px;
            margin-bottom: 5px;
        }}
        
        /* Keep label and content together wrapper */
        .keep-together {{
            page-break-inside: avoid !important;
        }}
        
        .keep-together p {{
            margin-bottom: 5px;
            page-break-after: avoid !important;
        }}
        
        .keep-together pre {{
            page-break-before: avoid !important;
            margin-top: 5px;
        }}
        
        /* Lists */
        ul, ol {{
            margin: 10px 0 10px 25px;
        }}
        
        li {{
            margin-bottom: 5px;
        }}
        
        /* Tables - crucial for StatSig reports */
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 15px 0;
            font-size: 8pt;
            page-break-inside: auto;
            table-layout: fixed;  /* Even column distribution for wide tables */
        }}
        
        th {{
            background-color: #f3f4f6;
            padding: 5px 4px;  /* Reduced padding for more horizontal space */
            text-align: left;
            font-weight: 600;
            border: 1px solid #e5e7eb;
            page-break-after: avoid;
            word-wrap: break-word;  /* Enable text wrapping */
            word-break: break-word;  /* Break long words if needed */
            white-space: normal;     /* Allow multi-line content */
            vertical-align: top;     /* Align content to top for better readability */
        }}
        
        td {{
            padding: 5px 4px;  /* Reduced padding for more horizontal space */
            border: 1px solid #e5e7eb;
            word-wrap: break-word;  /* Enable text wrapping */
            word-break: break-word;  /* Break long words if needed */
            white-space: normal;     /* Allow multi-line content */
            vertical-align: top;     /* Align content to top for better readability */
        }}
        
        tr {{
            page-break-inside: avoid;
            page-break-after: auto;
        }}
        
        tbody tr:nth-child(even) {{
            background-color: #f9fafb;
        }}
        
        /* Code blocks - light background for PDF */
        code {{
            background-color: #f3f4f6;
            color: #1f2937;
            padding: 2px 5px;
            border-radius: 3px;
            font-family: 'Courier New', 'Consolas', 'Monaco', monospace;
            font-size: 9pt;
            word-wrap: break-word;  /* Allow wrapping for long inline code */
            word-break: break-all;   /* Break long strings without spaces */
        }}
        
        pre {{
            background-color: #f3f4f6;
            color: #1f2937;
            padding: 12px;
            border-radius: 5px;
            border: 1px solid #e5e7eb;
            margin: 12px 0;
            page-break-inside: avoid;
            white-space: pre-wrap;      /* Wrap long lines instead of overflow */
            word-wrap: break-word;      /* Allow word wrapping */
            word-break: break-all;      /* Break long strings without spaces */
            overflow-wrap: break-word;  /* Additional wrapping support */
        }}
        
        pre code {{
            background: none;
            padding: 0;
            font-size: 9pt;
            white-space: pre-wrap;      /* Inherit wrapping from pre */
        }}
        
        /* Blockquotes */
        blockquote {{
            border-left: 4px solid #00B14F;
            padding-left: 15px;
            margin: 12px 0;
            color: #4b5563;
            font-style: italic;
            page-break-inside: avoid;
        }}
        
        /* Horizontal rules */
        hr {{
            border: none;
            border-top: 1px solid #e5e7eb;
            margin: 20px 0;
        }}
        
        /* Links */
        a {{
            color: #00B14F;
            text-decoration: none;
            word-wrap: break-word;     /* Wrap very long URLs */
            word-break: break-all;      /* Break long URLs without spaces */
            overflow-wrap: break-word;
        }}
        
        /* Strong emphasis */
        strong {{
            font-weight: 600;
        }}
        
        /* Emphasis */
        em {{
            font-style: italic;
        }}
        
        /* Fallback styling for any remaining emojis not replaced */
        .emoji-fallback {{
            font-size: 0.9em;
            display: inline-block;
        }}
    </style>
</head>
<body>
    {header_html}
    <div class="content">
        {content}
    </div>
    {footer_html}
</body>
</html>"""



