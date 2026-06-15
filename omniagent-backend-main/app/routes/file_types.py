"""
File Types API Routes

Provides information about supported file types for frontend validation
and dynamic file upload configuration.
"""

import logging

from fastapi import APIRouter

from app.core.config import app_config
from app.storage.file_type_detector import (
    get_all_supported_extensions,
    get_supported_extensions_by_category,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/file-types", tags=["file-types"])


@router.get("/supported")
async def get_supported_file_types() -> dict:
    """
    Get comprehensive information about supported file types.
    
    This endpoint provides:
    - Complete list of supported extensions
    - Extensions organized by category
    - Capability flags (e.g., accept_all_text)
    - Version for cache management
    
    Frontend can use this to:
    - Dynamically configure file upload dialogs
    - Validate file types client-side
    - Display user-friendly messages about what's supported
    
    Returns:
        Dictionary containing:
        - extensions: Flat list of all supported extensions
        - categories: Extensions grouped by type (code, config, documents, etc.)
        - accept_all_text: Boolean flag indicating text file support
        - version: API version for cache management
    """
    try:
        all_extensions = get_all_supported_extensions()
        categories = get_supported_extensions_by_category()
        
        max_size_mb = app_config.file_max_size_mb
        max_size_bytes = max_size_mb * 1024 * 1024

        return {
            "success": True,
            "extensions": all_extensions,
            "categories": categories,
            "accept_all_text": True,  # We accept all text-based files
            "version": "2.0",  # Increment when adding breaking changes
            "total_supported": len(all_extensions),
            "max_file_size_bytes": max_size_bytes,
            "max_file_size_label": f"{max_size_mb}MB",
            "message": (
                "This system supports all text-based file formats "
                "(SQL, Python, YAML, etc.) in addition to structured "
                "formats (CSV, PDF, images, etc.)"
            )
        }
    
    except Exception as e:
        logger.error(f"Error retrieving supported file types: {e}")
        return {
            "success": False,
            "error": str(e),
            "extensions": [],
            "categories": {},
            "accept_all_text": False,
            "version": "2.0"
        }


@router.get("/extensions")
async def get_supported_extensions() -> dict:
    """
    Get a simple list of all supported file extensions.
    
    Lightweight endpoint for quick validation checks.
    
    Returns:
        Dictionary with list of extensions
    """
    try:
        extensions = get_all_supported_extensions()
        return {
            "success": True,
            "extensions": extensions,
            "count": len(extensions)
        }
    except Exception as e:
        logger.error(f"Error retrieving extensions: {e}")
        return {
            "success": False,
            "error": str(e),
            "extensions": [],
            "count": 0
        }


@router.get("/categories")
async def get_file_categories() -> dict:
    """
    Get supported file extensions organized by category.
    
    Useful for creating categorized file upload dialogs or
    displaying organized lists to users.
    
    Returns:
        Dictionary with categories as keys and extension lists as values
    """
    try:
        categories = get_supported_extensions_by_category()
        return {
            "success": True,
            "categories": categories,
            "category_count": len(categories)
        }
    except Exception as e:
        logger.error(f"Error retrieving categories: {e}")
        return {
            "success": False,
            "error": str(e),
            "categories": {},
            "category_count": 0
        }

