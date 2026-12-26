"""tools/ — split from tools.py (4138 lines) into 8 modules."""
from __future__ import annotations

# Constants (used by agent_v2.py fast path)
from ._common import (
    EMERGENCY_TERMS,
    GREETING_TERMS,
    NEARBY_TERMS,
    PROFILE_TERMS,
    SERVICE_TERMS,
    WEATHER_TERMS,
)

# Base types
from ._common import ToolResult, ToolSpec, ToolRegistry

# Tool classes
from .amap_mcp import AmapMcpTool
from .conversation import GreetingTool, ProfileTool
from .emergency import EmergencyTool
from .scenic import (
    RecommendTool, ScenicPlaceResolverTool,
    ScenicQaTool, ScenicRecommendationComposer,
)
from .search import FacilityPoiTool, NearbySearchTool, OpenWebSearchTool
from .route import RoutePersonalizeTool, RouteTool, TrafficTool
from .weather import WeatherTool

__all__ = [
    # Constants
    "EMERGENCY_TERMS", "GREETING_TERMS", "NEARBY_TERMS",
    "PROFILE_TERMS", "SERVICE_TERMS", "WEATHER_TERMS",
    # Base
    "ToolRegistry", "ToolResult", "ToolSpec",
    # Tools
    "AmapMcpTool",
    "EmergencyTool", "FacilityPoiTool", "GreetingTool", "NearbySearchTool",
    "OpenWebSearchTool", "ProfileTool", "RecommendTool",
    "RoutePersonalizeTool", "RouteTool",
    "ScenicPlaceResolverTool", "ScenicQaTool", "ScenicRecommendationComposer",
    "TrafficTool", "WeatherTool",
]
