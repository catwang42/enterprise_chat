"""
Funnelytics Module

Isolated Funnelytics functionality for Analytics Portal.
This module provides funnel analysis capabilities without depending on the agent system.
"""

from .ai_insights import FunnelyticsAIInsights
from .query_builder import FunnelQueryBuilder
from .visualization import FunnelVisualization

__all__ = ["FunnelQueryBuilder", "FunnelVisualization", "FunnelyticsAIInsights"]
