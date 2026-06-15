from pathlib import Path

_RESOURCES_ROOT = Path(__file__).resolve().parent.parent / "resources" / "context"
INTERNAL_DIR = _RESOURCES_ROOT / "internal"
EXTERNAL_DIR = _RESOURCES_ROOT / "external"
PRODUCT_OFFERINGS_MAPPING_PATH = str(INTERNAL_DIR / "product_offerings_mapping_20260408.json")
USER_SEGMENT_MAPPING_PATH = str(INTERNAL_DIR / "user_segments.json")
