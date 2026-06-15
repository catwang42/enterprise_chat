"""Recommendation config shim.

All values are now sourced from the central config at
``app.apps.non_chat.comms_compass.config``.  This module re-exports
``RecommendationConfig`` so that existing imports in the quadrant agents
continue to work without change.
"""

from pathlib import Path

from app.apps.non_chat.comms_compass.config import (
    AmplifyAgentConfig,
    BoostAgentConfig,
    ContinueAgentConfig,
    DeprioritiseAgentConfig,
)

_REC_RESOURCES = Path(__file__).resolve().parent.parent / "resources" / "context"
_REC_INTERNAL = _REC_RESOURCES / "internal"
PRODUCT_OFFERINGS_MAPPING_PATH = str(_REC_INTERNAL / "product_offerings_mapping_20260408.json")
USER_SEGMENT_MAPPING_PATH = str(_REC_INTERNAL / "user_segments.json")


class RecommendationConfig:
    """Re-exports quadrant agent config values from the central config."""

    AMPLIFY_MIN_CONTENT_THRESHOLD = AmplifyAgentConfig.MIN_CONTENT_THRESHOLD
    AMPLIFY_TOP_SCALE_UP_COUNT = AmplifyAgentConfig.TOP_SCALE_UP_COUNT
    AMPLIFY_MAX_SUCCESS_PATTERNS = AmplifyAgentConfig.MAX_SUCCESS_PATTERNS

    BOOST_MIN_CONTENT_THRESHOLD = BoostAgentConfig.MIN_CONTENT_THRESHOLD
    BOOST_TOP_N_WINNING_COMBOS_PER_SEGMENT = BoostAgentConfig.TOP_N_WINNING_COMBOS_PER_SEGMENT

    CONTINUE_MIN_CONTENT_THRESHOLD = ContinueAgentConfig.MIN_CONTENT_THRESHOLD
    CONTINUE_MAX_SUCCESS_PATTERNS = ContinueAgentConfig.MAX_SUCCESS_PATTERNS
    CONTINUE_TOP_N_WINNING_COMBOS = ContinueAgentConfig.TOP_N_WINNING_COMBOS

    DEPRIORITISE_MIN_CONTENT_THRESHOLD = DeprioritiseAgentConfig.MIN_CONTENT_THRESHOLD
    DEPRIORITISE_MAX_PITFALLS = DeprioritiseAgentConfig.MAX_PITFALLS
