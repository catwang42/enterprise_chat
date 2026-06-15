"""
MCP Skills Registry Service

This service handles all interactions with the MCP Skills Registry API.
It provides methods to fetch skills metadata and content with proper error handling,
retry logic, and caching capabilities.

Architecture:
- Follows single responsibility principle
- Uses async/await for non-blocking I/O
- Implements robust error handling
- Provides detailed logging for debugging
- Designed for testability and extensibility
"""

import logging
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta

import httpx
from pydantic import BaseModel, Field, validator

from app.core.config import app_config

logger = logging.getLogger(__name__)


# ============================================================================
# Pydantic Models for Type Safety and Validation
# ============================================================================

class SkillMetadata(BaseModel):
    """Model for skill metadata from the registry."""
    
    id: str = Field(..., description="Unique skill identifier")
    name: str = Field(..., description="Display name of the skill")
    description: Optional[str] = Field(None, description="Brief description of the skill")
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Last update timestamp")
    author: Optional[str] = Field(None, description="Skill creator/author")
    tags: Optional[List[str]] = Field(default_factory=list, description="Skill tags/categories")
    version: Optional[str] = Field(None, description="Skill version")
    
    @validator('id', pre=True)
    def convert_id_to_string(cls, v):
        """Convert id to string if it comes as integer from API."""
        return str(v) if v is not None else v
    
    class Config:
        """Pydantic configuration."""
        extra = "allow"  # Allow additional fields from API


class SkillFile(BaseModel):
    """Represents a single supporting file bundled with a skill."""

    filename: str = Field(..., description="Relative filename, e.g. 'reference.md' or 'scripts/helper.py'")
    file_type: str = Field(
        "other",
        description="Semantic type: 'reference' | 'examples' | 'script' | 'requirements' | 'other'",
    )
    content: Optional[str] = Field(
        None,
        description="File content — populated either from the registry's embedded scripts array or via get_skill_file()",
    )

    class Config:
        extra = "allow"


class SkillContent(BaseModel):
    """Model for full skill content including the prompt."""
    
    id: str = Field(..., description="Unique skill identifier")
    name: str = Field(..., description="Display name of the skill")
    description: Optional[str] = Field(None, description="Brief description of the skill")
    content: Optional[str] = Field(None, description="The actual skill prompt/instruction content")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Last update timestamp")
    author: Optional[str] = Field(None, description="Skill creator/author")
    tags: Optional[List[str]] = Field(default_factory=list, description="Skill tags/categories")
    version: Optional[str] = Field(None, description="Skill version")
    # Level 3 supporting files — list of metadata entries (no content until explicitly loaded)
    supporting_files: List[SkillFile] = Field(
        default_factory=list,
        description="Supporting files bundled with the skill (reference.md, examples.md, scripts/…)",
    )
    # Inline requirements.txt content from the registry (optional)
    requirements: Optional[str] = Field(
        None,
        description="requirements.txt content declaring Python dependencies for skill scripts",
    )

    @validator('id', pre=True)
    def convert_id_to_string(cls, v):
        """Convert id to string if it comes as integer from API."""
        return str(v) if v is not None else v

    @validator('supporting_files', pre=True, always=True)
    def parse_supporting_files(cls, v):
        """Accept list of dicts or SkillFile objects."""
        if not v:
            return []
        result = []
        for item in v:
            if isinstance(item, SkillFile):
                result.append(item)
            elif isinstance(item, dict):
                result.append(SkillFile(**item))
        return result
    
    class Config:
        """Pydantic configuration."""
        extra = "allow"  # Allow additional fields from API


class SkillsListResponse(BaseModel):
    """Response model for paginated skills list."""
    
    skills: List[SkillMetadata] = Field(..., description="List of skill metadata")
    total: int = Field(..., description="Total number of skills available")
    limit: int = Field(..., description="Number of results per page")
    offset: int = Field(..., description="Current offset in pagination")
    has_more: bool = Field(..., description="Whether more results are available")
    
    @validator('has_more', always=True, pre=True)
    def calculate_has_more(cls, v, values):
        """Calculate if there are more results."""
        if v is not None:
            return v
        total = values.get('total', 0)
        offset = values.get('offset', 0)
        limit = values.get('limit', 0)
        return (offset + limit) < total


# ============================================================================
# Service Exception Classes
# ============================================================================

class MCPRegistryError(Exception):
    """Base exception for MCP Registry service errors."""
    pass


class MCPRegistryConnectionError(MCPRegistryError):
    """Raised when connection to registry fails."""
    pass


class MCPRegistryNotFoundError(MCPRegistryError):
    """Raised when a skill is not found."""
    pass


class MCPRegistryTimeoutError(MCPRegistryError):
    """Raised when API request times out."""
    pass


# ============================================================================
# Main Service Class
# ============================================================================

class MCPRegistryService:
    """
    Service for interacting with the MCP Skills Registry API.
    
    This service provides a clean interface to:
    - List all available skills with pagination
    - Fetch detailed skill content by ID
    - Handle errors gracefully with retries
    - Cache responses for performance
    
    Design Principles:
    - Singleton pattern for connection pooling
    - Async operations for performance
    - Comprehensive error handling
    - Detailed logging for debugging
    """
    
    # Class-level HTTP client for connection pooling (singleton pattern)
    _client: Optional[httpx.AsyncClient] = None
    _cache: Dict[str, tuple[Any, datetime]] = {}
    _cache_ttl_seconds: int = 300  # 5 minutes default cache TTL
    
    def __init__(self):
        """Initialize the MCP Registry Service."""
        self.base_url = app_config.mcp_registry_url
        if not self.base_url:
            logger.warning("MCP_REGISTRY_URL not configured in app config")
            raise MCPRegistryError("MCP Registry URL not configured")
        
        logger.info(f"Initialized MCPRegistryService with base URL: {self.base_url}")
    
    @classmethod
    async def get_client(cls) -> httpx.AsyncClient:
        """
        Get or create the shared async HTTP client.
        
        Uses connection pooling for efficiency.
        """
        if cls._client is None or cls._client.is_closed:
            cls._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
                follow_redirects=True
            )
            logger.debug("Created new httpx.AsyncClient for MCP Registry")
        return cls._client
    
    @classmethod
    async def close_client(cls):
        """Close the shared HTTP client."""
        if cls._client and not cls._client.is_closed:
            await cls._client.aclose()
            cls._client = None
            logger.debug("Closed httpx.AsyncClient for MCP Registry")
    
    def _get_cached(self, cache_key: str) -> Optional[Any]:
        """
        Retrieve item from cache if not expired.
        
        Args:
            cache_key: The cache key
            
        Returns:
            Cached value or None if not found/expired
        """
        if cache_key in self._cache:
            value, expiry = self._cache[cache_key]
            if datetime.utcnow() < expiry:
                logger.debug(f"Cache hit for key: {cache_key}")
                return value
            else:
                # Expired, remove from cache
                del self._cache[cache_key]
                logger.debug(f"Cache expired for key: {cache_key}")
        return None
    
    def _set_cache(self, cache_key: str, value: Any, ttl_seconds: Optional[int] = None):
        """
        Store item in cache with TTL.
        
        Args:
            cache_key: The cache key
            value: The value to cache
            ttl_seconds: Time-to-live in seconds (default: class default)
        """
        ttl = ttl_seconds or self._cache_ttl_seconds
        expiry = datetime.utcnow() + timedelta(seconds=ttl)
        self._cache[cache_key] = (value, expiry)
        logger.debug(f"Cached item with key: {cache_key}, TTL: {ttl}s")
    
    def _clear_cache(self):
        """Clear all cached items."""
        self._cache.clear()
        logger.info("Cleared MCP Registry cache")
    
    async def list_skills(
        self,
        limit: int = 50,
        offset: int = 0,
        use_cache: bool = True
    ) -> SkillsListResponse:
        """
        Fetch a paginated list of skills from the registry.
        
        Args:
            limit: Number of skills to fetch per page (default: 50)
            offset: Pagination offset (default: 0)
            use_cache: Whether to use cached results (default: True)
            
        Returns:
            SkillsListResponse with skills metadata and pagination info
            
        Raises:
            MCPRegistryConnectionError: If connection fails
            MCPRegistryTimeoutError: If request times out
            MCPRegistryError: For other errors
        """
        cache_key = f"skills_list_{limit}_{offset}"
        
        # Check cache first
        if use_cache:
            cached = self._get_cached(cache_key)
            if cached:
                return cached
        
        url = f"{self.base_url}/skills"
        params = {"limit": limit, "offset": offset}
        
        logger.info(f"Fetching skills list: limit={limit}, offset={offset}")
        
        try:
            client = await self.get_client()
            response = await client.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            logger.debug(f"Received skills list response: {len(data.get('skills', []))} skills")

            # Parse response into Pydantic model
            skills_data = data.get("skills", [])
            received_count = len(skills_data)

            # Determine has_more using the registry's own fields when available.
            # Falling back to the count-vs-limit heuristic is unreliable in PRD because
            # the registry can return fewer items than the requested limit on a non-last
            # page (e.g. due to soft-deleted IDs), which would cause early termination
            # and silently drop all skills at higher offsets.
            registry_total = data.get("total")
            registry_has_more = data.get("has_more")

            if registry_has_more is not None:
                # Registry explicitly signals whether more pages exist — most reliable.
                has_more = bool(registry_has_more)
            elif registry_total is not None:
                # Registry reports total count — derive has_more from offset math.
                has_more = (offset + received_count) < int(registry_total)
            else:
                # Last resort: assume more pages only when a full batch was returned.
                # This can under-count in PRD if a batch has gaps, but is the best we
                # can do without any registry-provided pagination hint.
                has_more = received_count == limit

            total = registry_total if registry_total is not None else (
                offset + received_count if not has_more else offset + received_count + 1
            )
            
            skills_response = SkillsListResponse(
                skills=[SkillMetadata(**skill) for skill in skills_data],
                total=total,
                limit=limit,
                offset=offset,
                has_more=has_more
            )
            
            # Cache the response
            if use_cache:
                self._set_cache(cache_key, skills_response)
            
            logger.info(f"Successfully fetched {len(skills_response.skills)} skills "
                       f"(received: {received_count}, limit requested: {limit}, has_more: {skills_response.has_more})")
            
            return skills_response
            
        except httpx.TimeoutException as e:
            logger.error(f"Timeout while fetching skills list: {e}")
            raise MCPRegistryTimeoutError(f"Request timed out: {e}")
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error while fetching skills list: {e.response.status_code} - {e}")
            if e.response.status_code == 404:
                raise MCPRegistryNotFoundError(f"Skills endpoint not found: {url}")
            raise MCPRegistryConnectionError(f"HTTP error {e.response.status_code}: {e}")
        except httpx.RequestError as e:
            logger.error(f"Connection error while fetching skills list: {e}")
            raise MCPRegistryConnectionError(f"Failed to connect to registry: {e}")
        except Exception as e:
            logger.error(f"Unexpected error while fetching skills list: {e}", exc_info=True)
            raise MCPRegistryError(f"Unexpected error: {e}")
    
    async def get_skill(
        self,
        skill_id: str,
        use_cache: bool = True
    ) -> SkillContent:
        """
        Fetch detailed content for a specific skill.
        
        Args:
            skill_id: The unique identifier of the skill
            use_cache: Whether to use cached results (default: True)
            
        Returns:
            SkillContent with full skill details and prompt content
            
        Raises:
            MCPRegistryNotFoundError: If skill doesn't exist
            MCPRegistryConnectionError: If connection fails
            MCPRegistryTimeoutError: If request times out
            MCPRegistryError: For other errors
        """
        if not skill_id:
            raise MCPRegistryError("skill_id cannot be empty")
        
        cache_key = f"skill_{skill_id}"
        
        # Check cache first
        if use_cache:
            cached = self._get_cached(cache_key)
            if cached:
                return cached
        
        url = f"{self.base_url}/skills/{skill_id}"
        
        logger.info(f"Fetching skill content for ID: {skill_id}")
        
        try:
            client = await self.get_client()
            response = await client.get(url)
            response.raise_for_status()
            
            data = response.json()
            logger.debug(f"Received skill content for ID: {skill_id}")
            
            # Handle wrapped response format: {"status": "OK", "skill": {...}}
            if "skill" in data:
                skill_data = data["skill"]
            else:
                skill_data = data
            
            # Map file_content to content field
            if "file_content" in skill_data and "content" not in skill_data:
                skill_data["content"] = skill_data["file_content"]

            # The registry embeds ALL supporting files (reference docs, examples,
            # requirements.txt, and real scripts) in a field called "scripts".
            # Map this into our typed "supporting_files" list so that
            # load_skill_file / execute_skill_script can use the embedded content
            # without making additional HTTP requests.
            _scripts_raw = skill_data.get("scripts")
            if _scripts_raw and isinstance(_scripts_raw, list) and not skill_data.get("supporting_files"):
                skill_name = skill_data.get("name", "")
                # Prefix to strip: "skills/<skill_name>/"
                path_prefix = f"skills/{skill_name}/" if skill_name else None
                parsed_supporting_files: List[Dict[str, Any]] = []

                for entry in _scripts_raw:
                    if not isinstance(entry, dict):
                        continue

                    raw_path: str = entry.get("path", "")
                    entry_content: str = entry.get("content", "") or ""

                    if not raw_path:
                        continue

                    # Derive the skill-relative filename
                    # e.g. "skills/sample-skill/scripts/summarise.py" → "scripts/summarise.py"
                    #      "skills/sample-skill/reference.md"          → "reference.md"
                    if path_prefix and raw_path.startswith(path_prefix):
                        relative = raw_path[len(path_prefix):]
                    elif raw_path.count("/") >= 2:
                        # Fallback: drop the two leading segments (skills/<name>/)
                        parts = raw_path.split("/", 2)
                        relative = parts[2]
                    else:
                        relative = PurePosixPath(raw_path).name

                    # Classify the file so callers know how to use it
                    base = PurePosixPath(relative).name
                    suffix = PurePosixPath(relative).suffix.lower()

                    if base == "requirements.txt":
                        file_type = "requirements"
                        # Also populate the top-level requirements field for fast
                        # access during the dependency pre-flight in execute_skill_script
                        if entry_content and not skill_data.get("requirements"):
                            skill_data["requirements"] = entry_content
                    elif suffix in {".py", ".sh", ".bash"}:
                        file_type = "script"
                    elif base.lower() in {"reference.md"}:
                        file_type = "reference"
                    elif base.lower() in {"examples.md"}:
                        file_type = "examples"
                    elif suffix == ".md":
                        file_type = "reference"
                    else:
                        file_type = "other"

                    parsed_supporting_files.append(
                        {
                            "filename": relative,
                            "file_type": file_type,
                            "content": entry_content,
                        }
                    )

                if parsed_supporting_files:
                    skill_data["supporting_files"] = parsed_supporting_files
                    logger.info(
                        f"Mapped {len(parsed_supporting_files)} file(s) from registry "
                        f"'scripts' field → 'supporting_files' for skill {skill_id}"
                    )

            # Parse response into Pydantic model
            skill_content = SkillContent(**skill_data)
            
            # Cache the response
            if use_cache:
                self._set_cache(cache_key, skill_content)
            
            logger.info(f"Successfully fetched skill: {skill_content.name} (ID: {skill_id})")
            
            return skill_content
            
        except httpx.TimeoutException as e:
            logger.error(f"Timeout while fetching skill {skill_id}: {e}")
            raise MCPRegistryTimeoutError(f"Request timed out: {e}")
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error while fetching skill {skill_id}: {e.response.status_code} - {e}")
            if e.response.status_code == 404:
                raise MCPRegistryNotFoundError(f"Skill not found: {skill_id}")
            raise MCPRegistryConnectionError(f"HTTP error {e.response.status_code}: {e}")
        except httpx.RequestError as e:
            logger.error(f"Connection error while fetching skill {skill_id}: {e}")
            raise MCPRegistryConnectionError(f"Failed to connect to registry: {e}")
        except Exception as e:
            logger.error(f"Unexpected error while fetching skill {skill_id}: {e}", exc_info=True)
            raise MCPRegistryError(f"Unexpected error: {e}")
    
    async def list_skill_files(
        self,
        skill_id: str,
        use_cache: bool = True,
    ) -> List[SkillFile]:
        """
        List supporting files available for a skill (metadata only, no content).

        Calls ``GET /skills/{skill_id}/files``.  Returns an empty list when the
        registry does not support this endpoint (404) — callers must handle
        graceful degradation.

        Args:
            skill_id: The unique identifier of the skill.
            use_cache: Whether to use cached results (default: True).

        Returns:
            List of :class:`SkillFile` objects without content populated.
        """
        cache_key = f"skill_files_{skill_id}"

        if use_cache:
            cached = self._get_cached(cache_key)
            if cached is not None:
                return cached

        url = f"{self.base_url}/skills/{skill_id}/files"

        try:
            client = await self.get_client()
            response = await client.get(url)

            if response.status_code == 404:
                logger.debug(f"Registry does not expose supporting files for skill {skill_id} (404)")
                result: List[SkillFile] = []
                if use_cache:
                    self._set_cache(cache_key, result)
                return result

            response.raise_for_status()
            data = response.json()

            files_data = data if isinstance(data, list) else data.get("files", [])
            skill_files = [SkillFile(**f) if isinstance(f, dict) else f for f in files_data]

            if use_cache:
                self._set_cache(cache_key, skill_files)

            logger.info(f"Listed {len(skill_files)} supporting files for skill {skill_id}")
            return skill_files

        except httpx.TimeoutException as e:
            logger.warning(f"Timeout listing files for skill {skill_id}: {e}")
            return []
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return []
            logger.warning(f"HTTP {e.response.status_code} listing files for skill {skill_id}")
            return []
        except httpx.RequestError as e:
            logger.warning(f"Connection error listing files for skill {skill_id}: {e}")
            return []
        except Exception as e:
            logger.warning(f"Unexpected error listing files for skill {skill_id}: {e}")
            return []

    async def get_skill_file(
        self,
        skill_id: str,
        filename: str,
        use_cache: bool = True,
    ) -> Optional[str]:
        """
        Fetch the content of a specific supporting file for a skill.

        Calls ``GET /skills/{skill_id}/files/{filename}``.  Returns ``None``
        when the registry does not support supporting files or the file does not
        exist — callers must handle graceful degradation.

        Args:
            skill_id: The unique identifier of the skill.
            filename: Relative filename, e.g. ``"reference.md"`` or
                      ``"scripts/helper.py"``.
            use_cache: Whether to use cached results (default: True).

        Returns:
            File content as a string, or ``None`` if unavailable.
        """
        # URL-safe encode nested paths (e.g. scripts/helper.py)
        encoded_filename = filename.replace("/", "%2F")
        cache_key = f"skill_file_{skill_id}_{filename}"

        if use_cache:
            cached = self._get_cached(cache_key)
            if cached is not None:
                return cached

        url = f"{self.base_url}/skills/{skill_id}/files/{encoded_filename}"

        try:
            client = await self.get_client()
            response = await client.get(url)

            if response.status_code == 404:
                logger.debug(f"Supporting file '{filename}' not found for skill {skill_id}")
                return None

            response.raise_for_status()
            data = response.json()

            # Registry may return {"content": "..."} or {"file": {"content": "..."}}
            if isinstance(data, dict):
                content: Optional[str] = (
                    data.get("content")
                    or data.get("file", {}).get("content")
                )
            else:
                content = str(data) if data else None

            if use_cache and content:
                self._set_cache(cache_key, content)

            logger.info(
                f"Fetched supporting file '{filename}' for skill {skill_id} "
                f"({len(content or '')} chars)"
            )
            return content

        except httpx.TimeoutException as e:
            logger.warning(f"Timeout fetching file '{filename}' for skill {skill_id}: {e}")
            return None
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            logger.warning(
                f"HTTP {e.response.status_code} fetching file '{filename}' for skill {skill_id}"
            )
            return None
        except httpx.RequestError as e:
            logger.warning(f"Connection error fetching file '{filename}' for skill {skill_id}: {e}")
            return None
        except Exception as e:
            logger.warning(f"Unexpected error fetching file '{filename}' for skill {skill_id}: {e}")
            return None

    async def get_all_skills(self, batch_size: int = 100) -> List[SkillMetadata]:
        """
        Fetch all skills from the registry using pagination.

        Uses batch_size=100 (the registry maximum) by default to minimise round-trips
        and reduce exposure to the partial-batch edge case where a non-last page
        returns fewer items than requested (e.g. due to gaps from deleted IDs).

        Args:
            batch_size: Number of skills to fetch per request (default: 100, max: 100)

        Returns:
            List of all SkillMetadata objects

        Raises:
            MCPRegistryError: If fetching fails
        """
        all_skills: List[SkillMetadata] = []
        offset = 0
        page = 0

        logger.info(f"Starting to fetch ALL skills from registry (batch_size={batch_size})")

        while True:
            page += 1
            try:
                logger.info(f"Fetching page {page}: offset={offset}, limit={batch_size}")
                response = await self.list_skills(limit=batch_size, offset=offset, use_cache=False)
                fetched = len(response.skills)
                all_skills.extend(response.skills)

                logger.info(
                    f"Page {page}: fetched={fetched}, total_so_far={len(all_skills)}, "
                    f"registry_total={response.total}, has_more={response.has_more}"
                )

                if not response.has_more:
                    logger.info(f"Pagination complete after {page} page(s) — {len(all_skills)} skills total")
                    break

                if fetched == 0:
                    # Safety guard: stop if the registry returns an empty page to avoid
                    # an infinite loop when has_more is somehow stuck on True.
                    logger.warning(
                        f"Registry returned 0 skills at offset={offset} but has_more=True; "
                        "stopping pagination to avoid infinite loop"
                    )
                    break

                offset += batch_size

            except Exception as e:
                logger.error(f"Error fetching skills at offset={offset} (page {page}): {e}")
                raise

        logger.info(f"Successfully fetched {len(all_skills)} skills from registry")
        return all_skills
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check on the MCP Registry service.
        
        Returns:
            Dictionary with health status information
        """
        try:
            # Try to fetch first page of skills
            response = await self.list_skills(limit=1, offset=0, use_cache=False)
            
            return {
                "status": "healthy",
                "base_url": self.base_url,
                "total_skills": response.total,
                "message": "MCP Registry is accessible"
            }
        except MCPRegistryTimeoutError:
            return {
                "status": "unhealthy",
                "base_url": self.base_url,
                "error": "Connection timeout",
                "message": "MCP Registry is not responding"
            }
        except MCPRegistryConnectionError as e:
            return {
                "status": "unhealthy",
                "base_url": self.base_url,
                "error": str(e),
                "message": "Cannot connect to MCP Registry"
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "base_url": self.base_url,
                "error": str(e),
                "message": "Unknown error"
            }


# ============================================================================
# Singleton Instance
# ============================================================================

# Global service instance (lazy-loaded)
_service_instance: Optional[MCPRegistryService] = None


def get_mcp_registry_service() -> MCPRegistryService:
    """
    Get the singleton instance of MCPRegistryService.
    
    Returns:
        MCPRegistryService instance
    """
    global _service_instance
    if _service_instance is None:
        _service_instance = MCPRegistryService()
    return _service_instance
