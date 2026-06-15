import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import declarative_base, relationship

from app.storage.encrypted_types import EncryptedText

Base = declarative_base()


class ADKSession(Base):
    __tablename__ = "adk_sessions"
    id = Column(Integer, primary_key=True, autoincrement=True)  # BIGSERIAL
    session_id = Column(String, unique=True, nullable=False)  # UUID
    app_name = Column(
        String, nullable=False
    )  # Agent/app type (e.g., "Insights Lab", "MarketMuse") - NOT user-editable
    app = Column(String, nullable=True)  # New column for app type filtering
    user_id = Column(String, nullable=False)
    conversation_title = Column(String(500), nullable=True)  # User-editable conversation title
    cumulative_token_count = Column(Integer, default=0, nullable=False)  # Cumulative token count for session
    # Per-session token metadata (migration 079). Overwritten when newer values arrive.
    # actual_*: from API usage reports. system/tools: from TokenCounter estimates.
    # All nullable — populated as data becomes available during streaming.
    latest_actual_input_tokens = Column(Integer, nullable=True)
    latest_actual_output_tokens = Column(Integer, nullable=True)
    latest_system_tokens = Column(Integer, nullable=True)
    latest_tools_tokens = Column(Integer, nullable=True)
    summarization_count = Column(Integer, default=0, nullable=False)  # Number of times conversation was auto-summarized
    current_thread_id = Column(String, nullable=True)  # Current thread_id after summarization fork
    parent_session_id = Column(String, nullable=True, index=True)  # Sub-agent traceability
    metadata_json = Column(JSON, nullable=True)
    chat_status = Column(String, nullable=True, index=True)  # 'running' | 'complete' | 'error' | 'cancelled'
    chat_started_at = Column(DateTime, nullable=True)
    chat_ended_at = Column(DateTime, nullable=True)
    chat_heartbeat_at = Column(DateTime, nullable=True, index=True)  # Bumped every ~30s while runner is alive
    chat_cancel_requested = Column(Boolean, nullable=False, default=False)  # Cross-replica cancel signal
    created_at = Column(DateTime, default=datetime.utcnow)
    last_update_time = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class UserRules(Base):
    __tablename__ = "user_rules"
    id = Column(Integer, primary_key=True, autoincrement=True)  # BIGSERIAL
    username = Column(String, unique=True, nullable=False)
    rules_content = Column(Text, nullable=True)
    favorites = Column(JSON, nullable=True, default=list)  # Array of favorite app IDs
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class UserSkillSelection(Base):
    """
    Store skill selections with support for user-specific and global configurations.

    Modes:
    - User-specific (is_global=False): Each user has their own preferences (e.g., Insights Lab)
    - Global (is_global=True): Admin-controlled config applies to all users (e.g., RCA, Geo POI)

    Lock Status:
    - Unlocked (is_locked=False): User can modify their selections
    - Locked (is_locked=True): Configuration is locked by user or admin
    """
    __tablename__ = "user_skill_selections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, nullable=True, index=True)  # NULL for global configs
    agent_name = Column(String, nullable=False, index=True)
    skill_ids = Column(JSON, nullable=False, default=list)  # Array of selected skill IDs
    is_global = Column(Boolean, nullable=False, default=False)  # TRUE = admin config for all users
    created_by = Column(String, nullable=True)  # Admin who created global config (audit)

    # Lock fields
    is_locked = Column(Boolean, nullable=False, default=False, index=True)  # TRUE = locked
    locked_by = Column(String, nullable=True, index=True)  # Username who locked this config
    locked_at = Column(DateTime, nullable=True)  # When config was locked

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ConversationSummary(Base):
    """Store conversation summaries and key insights without full agent state"""
    __tablename__ = "conversation_summaries"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    summary = Column(Text, nullable=False)
    key_insights = Column(JSON)  # List of insights
    tools_used = Column(JSON)    # List of tools used
    message_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Token counting and compression tracking fields
    summarization_index = Column(Integer, default=1)  # Which summarization (1, 2, 3...)
    messages_start_index = Column(Integer, nullable=True)  # First message index summarized
    messages_end_index = Column(Integer, nullable=True)    # Last message index summarized
    tokens_before = Column(Integer, nullable=True)         # Tokens before summarization
    tokens_after = Column(Integer, nullable=True)          # Tokens after summarization
    compression_ratio = Column(Float, nullable=True)       # Compression percentage (0.0-1.0)
    checkpoint_id = Column(String, nullable=True)          # Associated checkpoint ID

    def __repr__(self):
        return f"<ConversationSummary(session_id='{self.session_id}', message_count={self.message_count})>"


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    role = Column(String, nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    timestamp = Column(Float, nullable=False)  # Unix timestamp
    token_count = Column(Integer, nullable=True)  # Token count for this message
    created_at = Column(DateTime, default=datetime.utcnow)

    # New fields for structured message storage (migration 036)
    message_type = Column(String(50), nullable=True, default="assistant")  # 'user', 'assistant', 'summarization_start', etc. NULL=use role
    metadata_json = Column(JSON, nullable=True)  # Structured metadata for special message types

    # Model endpoint used to generate this message (migration 061)
    model_id = Column(String(255), nullable=True)  # e.g. 'claude-3-5-sonnet-20241022', 'gpt-4o'

    # Index for efficient querying
    __table_args__ = (
        Index("idx_session_timestamp", "session_id", "timestamp"),
        Index("index_conversation_messages_message_type", "session_id", "message_type", "timestamp"),
    )

class SystemPromptOverride(Base):
    """Store user customizations of system prompts for production deployment"""
    __tablename__ = "system_prompt_overrides"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(100), nullable=False, unique=True, index=True)
    content = Column(Text, nullable=False)
    created_by = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_by = Column(String(255), nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<SystemPromptOverride(agent_name='{self.agent_name}', updated_by='{self.updated_by}')>"


class AgentModelConfiguration(Base):
    """Store admin-selected model configurations for each agent/tile"""
    __tablename__ = "agent_model_configurations"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(300), nullable=False, unique=True, index=True)
    model_provider = Column(String(50), nullable=False)
    model_name = Column(String(255), nullable=False)
    model_id = Column(String(255), nullable=False)
    locked_by = Column(String(255), nullable=False, index=True)
    locked_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AgentModelConfiguration(agent_name='{self.agent_name}', model_id='{self.model_id}', locked_by='{self.locked_by}')>"


class AgentExtendedThinkingConfiguration(Base):
    """Store admin-selected extended thinking configurations for each agent/tile"""
    __tablename__ = "agent_extended_thinking_configurations"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(255), nullable=False, unique=True, index=True)
    enable_extended_thinking = Column(Boolean, nullable=False, default=False)
    thinking_budget_tokens = Column(Integer, nullable=False, default=10000)
    locked_by = Column(String(255), nullable=False, index=True)
    locked_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AgentExtendedThinkingConfiguration(agent_name='{self.agent_name}', enable_extended_thinking={self.enable_extended_thinking}, locked_by='{self.locked_by}')>"


class AgentMCPConfiguration(Base):
    """Store MCP server configurations for each agent/tile (locked or unlocked)"""
    __tablename__ = "agent_mcp_configurations"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(300), nullable=False, unique=True, index=True)
    mcp_servers = Column(JSON, nullable=False)  # List of MCP server names
    mcp_servers_default = Column(JSON, nullable=False)  # List of default MCP server names
    mcp_ranking = Column(JSON, nullable=True)  # List of MCP server ranking objects
    mcp_ranking_default = Column(JSON, nullable=True)  # List of default MCP server ranking objects
    tool_selections = Column(JSON, nullable=True)  # Dict mapping server names to tool lists
    tool_selections_default = Column(JSON, nullable=True)  # Dict mapping server names to default tool lists
    tool_ranking = Column(JSON, nullable=True)  # Dict mapping server names to tool ranking objects
    is_locked = Column(Boolean, nullable=False, default=True, index=True)  # Whether config is admin-locked
    locked_by = Column(String(255), nullable=False, index=True)
    locked_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AgentMCPConfiguration(agent_name='{self.agent_name}', mcp_servers={self.mcp_servers}, locked_by='{self.locked_by}')>"


class AgentTemperatureConfiguration(Base):
    """Store admin-selected temperature configurations for each agent/tile"""
    __tablename__ = "agent_temperature_configurations"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(300), nullable=False, unique=True, index=True)
    temperature = Column(Float, nullable=False, default=0.0)
    locked_by = Column(String(255), nullable=False, index=True)
    locked_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AgentTemperatureConfiguration(agent_name='{self.agent_name}', temperature={self.temperature}, locked_by='{self.locked_by}')>"


class FunnelyticsSession(Base):
    """Store Funnelytics analysis sessions for stateless operations"""
    __tablename__ = "funnelytics_sessions"

    id = Column(Integer, primary_key=True, index=True)  # BIGSERIAL auto-increments
    user_id = Column(String, nullable=False, index=True)
    query_name = Column(String, nullable=True)  # User-defined name for the query
    description = Column(Text, nullable=True)  # User-defined description for the query
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Query Definition (enables re-runs and historical tracking)
    funnel_steps = Column(JSON, nullable=False)
    filters = Column(JSON, nullable=False)
    date_range = Column(JSON, nullable=False)

    # Raw Query Results (the expensive computation we want to cache)
    query_results = Column(JSON, nullable=False)

    # Current Visualization State (user's current view preferences)
    visualization_type = Column(String, default="sankey")
    metric_type = Column(String, default="users")
    current_partition = Column(String, default="Overall")

    # AI-generated insights (expensive LLM computation worth caching)
    ai_insights = Column(Text, nullable=True)

    # Metadata
    query_executed_at = Column(DateTime, default=datetime.utcnow)
    last_accessed_at = Column(DateTime, default=datetime.utcnow)

    # Certification fields
    is_certified = Column(Boolean, default=False, nullable=False)
    certified_at = Column(DateTime, nullable=True)
    certified_by = Column(String, nullable=True)
    pm_pic = Column(String, nullable=True)  # Product Manager PIC (optional)
    design_pic = Column(String, nullable=True)  # Design PIC (optional)
    pa_pic = Column(String, nullable=True)  # Product Analytics PIC (required for certification)

    # Node/Step label overrides (for D3 visualization renaming)
    label_overrides = Column(JSON, nullable=True)  # {"node_0": "Custom Name", ...}

    # Cached trend line results for conversion rate over time visualization
    trend_line_results = Column(JSON, nullable=True)

    def __repr__(self):
        return f"<FunnelyticsSession(id='{self.id}', user_id='{self.user_id}', visualization_type='{self.visualization_type}')>"


class FunnelyticsSharedAnalysis(Base):
    """Store public shareable links for Funnelytics analyses"""
    __tablename__ = "funnelytics_shared_analyses"

    id = Column(Integer, primary_key=True, index=True)  # BIGSERIAL auto-increments
    share_token = Column(String(255), unique=True, nullable=False, index=True)
    analysis_id = Column(Integer, nullable=False, index=True)  # References funnelytics_sessions(id)
    shared_by_user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True, index=True)
    allow_public_access = Column(Boolean, default=True)
    access_count = Column(Integer, default=0)
    last_accessed_at = Column(DateTime, nullable=True)

    def is_expired(self) -> bool:
        """Check if the shared analysis has expired."""
        if self.expires_at is None:
            return False  # No expiration set
        return datetime.utcnow() > self.expires_at

    def increment_access_count(self):
        """Increment access count and update last accessed time."""
        self.access_count += 1
        self.last_accessed_at = datetime.utcnow()

    def __repr__(self):
        return f"<FunnelyticsSharedAnalysis(id='{self.id}', share_token='{self.share_token}', shared_by_user_id='{self.shared_by_user_id}')>"


class UserFileShare(Base):
    """Store shareable links for user-generated CSV and Markdown files"""
    __tablename__ = "user_file_shares"

    id = Column(Integer, primary_key=True, index=True)  # BIGSERIAL
    share_token = Column(UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4, index=True)
    s3_key = Column(Text, nullable=False)
    filename = Column(Text, nullable=False)
    content_type = Column(String(50), nullable=False)
    file_size = Column(Integer, nullable=True)
    shared_by_user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)  # Will be set properly in service
    allow_public_access = Column(Boolean, default=True)
    access_count = Column(Integer, default=0)
    last_accessed_at = Column(DateTime, nullable=False, default=datetime.utcnow)  # Will be updated when accessed
    file_category = Column(String(20), nullable=True)  # No default in DB, set in service
    source_context = Column(JSON, nullable=True)

    def is_expired(self) -> bool:
        """Check if the shared file has expired."""
        # Check if expires_at is in the past (files expire after 7 days by default)
        return datetime.utcnow() > self.expires_at

    def increment_access_count(self):
        """Increment access count and update last accessed time."""
        self.access_count += 1
        self.last_accessed_at = datetime.utcnow()

    def __repr__(self):
        return f"<UserFileShare(id='{self.id}', filename='{self.filename}', shared_by='{self.shared_by_user_id}')>"


class ConversationShare(Base):
    """Store shareable links for conversations"""
    __tablename__ = "conversation_shares"

    id = Column(Integer, primary_key=True, index=True)  # BIGSERIAL
    share_token = Column(UUID(as_uuid=True), unique=True, nullable=False, default=uuid.uuid4, index=True)
    session_id = Column(String(255), nullable=False, index=True)  # References adk_sessions.session_id
    shared_by_user_id = Column(String(255), nullable=False, index=True)
    conversation_title = Column(String(500), nullable=True)  # Optional custom title for shared view
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False, index=True)  # Will be set properly in service (default 7 days)
    allow_public_access = Column(Boolean, default=True)
    access_count = Column(Integer, default=0)
    last_accessed_at = Column(DateTime, nullable=True)
    share_description = Column(Text, nullable=True)  # Optional description for the shared conversation

    def is_expired(self) -> bool:
        """Check if the shared conversation has expired."""
        # Far-future date (9999-12-31) means "never expire"
        if self.expires_at.year >= 9999:
            return False
        return datetime.utcnow() > self.expires_at

    def increment_access_count(self):
        """Increment access count and update last accessed time."""
        self.access_count += 1
        self.last_accessed_at = datetime.utcnow()

    def __repr__(self):
        return f"<ConversationShare(id='{self.id}', session_id='{self.session_id}', shared_by='{self.shared_by_user_id}')>"


class ShareViewEvent(Base):
    """Track individual view events for all share types"""
    __tablename__ = "share_view_events"

    id = Column(Integer, primary_key=True, index=True)
    share_token = Column(UUID(as_uuid=True), nullable=False, index=True)
    share_type = Column(String(50), nullable=False)
    tile_id = Column(String(255), nullable=True, index=True)
    viewer_user_id = Column(String(255), nullable=False, index=True)
    viewed_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow, index=True)

    def __repr__(self):
        return f"<ShareViewEvent(id='{self.id}', share_token='{self.share_token}', viewer='{self.viewer_user_id}', type='{self.share_type}')>"


class City(Base):
    """Cached city data for dropdown filters"""
    __tablename__ = "cities"

    id = Column(Integer, primary_key=True, index=True)
    city_name = Column(String(255), nullable=False, index=True)
    country_code = Column(String(10), nullable=False, index=True)
    country_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<City(id='{self.id}', city_name='{self.city_name}', country_code='{self.country_code}')>"


class MessageBanner(Base):
    """Site-wide message banners with time-based visibility"""
    __tablename__ = "message_banners"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    banner_type = Column(String(50), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    priority = Column(Integer, default=0, nullable=False)
    effective_date = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    expiry_date = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_by = Column(String(255), nullable=False, index=True)
    modified_by = Column(String(255), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def is_currently_effective(self) -> bool:
        """Check if banner should be displayed based on current time."""
        now = datetime.utcnow()
        # Must be active and past effective date
        if not self.is_active or now < self.effective_date:
            return False
        # Check expiry (if expiry_date is set and in the past, banner is expired)
        if self.expiry_date and now >= self.expiry_date:
            return False
        return True

    def __repr__(self):
        return f"<MessageBanner(id='{self.id}', title='{self.title}', type='{self.banner_type}', active={self.is_active})>"


class Top40ReportingCycle(Base):
    """H1/H2 reporting cycles for the Top40 Impact Scorecard"""
    __tablename__ = "top40_reporting_cycles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), nullable=False)
    half = Column(String(2), nullable=False)
    year = Column(SmallInteger, nullable=False)
    start_month = Column(String(7), nullable=False)    # 'YYYY-MM'
    end_month = Column(String(7), nullable=False)      # 'YYYY-MM'
    baseline_month = Column(String(7), nullable=False) # 'YYYY-MM'
    baseline_label = Column(String(50), nullable=False)
    target_label = Column(String(50), nullable=False)
    current_period = Column(String(7), nullable=False) # 'YYYY-MM'
    is_active = Column(Boolean, nullable=False, default=False)
    created_by = Column(String(100))
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Top40ReportingCycle(id='{self.id}', name='{self.name}', is_active={self.is_active})>"


class Top40Initiative(Base):
    """Top40 Impact Scorecard initiatives with tracking metadata"""
    __tablename__ = "top40_initiatives"

    id = Column(Integer, primary_key=True, index=True)
    initiative = Column(String(500), nullable=False)
    tf_lead = Column(String(100))
    spillover = Column(String(50))
    initiative_phase = Column(String(100))
    pm = Column(String(500))
    pa = Column(String(500))
    pa_email = Column(String(255), nullable=True)  # PA email for Slack notifications
    impact_health_flag = Column(String(50))
    impact_summary = Column(Text)
    reporting_cycle_id = Column(Integer, ForeignKey("top40_reporting_cycles.id"), nullable=True, index=True)
    # AOP flags (migration 048)
    is_aop_initiative = Column(Boolean, nullable=False, default=False)
    aop_verticals = Column(ARRAY(String), nullable=False, default=list)
    # Multi-year AOP and lifecycle tracking (migration 062)
    is_aop_future = Column(Boolean, nullable=False, default=False)
    # AOP tri-state enum columns (migration 073) — replaces is_aop_initiative / is_aop_future
    aop_impact = Column(String(20), nullable=True)
    aop_future_impact = Column(String(20), nullable=True)
    impact_tracking_state = Column(String(20), nullable=False, default="Active")
    garnet_impact = Column(String(10), nullable=True)  # 'Protect' | 'Stretch'
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(String(255))
    created_by = Column(String(255))

    def __repr__(self):
        return f"<Top40Initiative(id='{self.id}', initiative='{self.initiative}', health_flag='{self.impact_health_flag}')>"


class Top40Metric(Base):
    """Success metric definitions associated with Top40 initiatives"""
    __tablename__ = "top40_metrics"

    id = Column(Integer, primary_key=True, index=True)
    initiative_id = Column(Integer, nullable=False, index=True)
    metric_name = Column(String(500), nullable=False)
    baseline = Column(String(100))
    target = Column(String(100))
    # Deprecated: replaced by Top40SuccessMetric rows; kept for backward compat during transition
    expected_jan26 = Column(String(100))
    actuals_jan26 = Column(String(100))
    midas_metric_url = Column(String(500))
    midas_metric_id = Column(String(255))
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Revision tracking columns (migration 045)
    original_baseline = Column(String(255))
    original_target = Column(String(255))
    baseline_revised_at = Column(DateTime)
    target_revised_at = Column(DateTime)
    baseline_revised_by = Column(String(255))
    target_revised_by = Column(String(255))
    is_live = Column(Boolean, default=False, nullable=False)

    # Multi-cycle columns (migration 047)
    reporting_cycle_id = Column(Integer, ForeignKey("top40_reporting_cycles.id"), nullable=True, index=True)
    aggregation_type = Column(String(20), default="latest")
    has_midas_metric = Column(Boolean, default=True, nullable=False)
    unit_type = Column(String(20))
    # Multi-dimensional Midas URLs (migration 048)
    midas_dimensions = Column(JSONB, nullable=True)
    # Multiple Midas URLs support (migration 069)
    midas_secondary_url = Column(String(2048), nullable=True)
    midas_secondary_metric_id = Column(String(255), nullable=True)  # Metric ID extracted from secondary URL
    allow_multiple_midas_urls = Column(Boolean, nullable=False, default=False)
    midas_dimensions_per_url = Column(JSONB, nullable=True)  # {"primary": {...}, "secondary": {...}}

    def __repr__(self):
        return f"<Top40Metric(id='{self.id}', initiative_id='{self.initiative_id}', metric='{self.metric_name}')>"


class AgentTypeDefinition(Base):
    """
    Core agent type registry - links to other agent_* config tables via agent_name.

    This table stores the core identity and feature flags for each agent type.
    Related configuration (prompts, MCP, model, temperature, etc.) is stored in
    separate tables and linked via the agent_name field.
    """
    __tablename__ = "agent_type_definitions"

    id = Column(Integer, primary_key=True, index=True)

    # Core identity (only fields NOT in other tables)
    agent_name = Column(String(100), unique=True, nullable=False, index=True)
    app_name = Column(String(255), nullable=False)  # Display name

    # Feature flags (from YAML features section)
    feature_editable = Column(Boolean, default=True, nullable=False)
    feature_user_specific = Column(Boolean, default=False, nullable=False)
    feature_model_selection_open = Column(Boolean, default=False, nullable=False)
    feature_hidden = Column(Boolean, default=False, nullable=False)
    feature_restricted = Column(Boolean, default=False, nullable=False)

    # Security (from YAML security section)
    security_redact_conversation_message = Column(Boolean, default=False, nullable=False)

    # Access control (from YAML access_control section)
    hardcoded_admins = Column(JSON, default=list, nullable=False)
    user_only_roles = Column(JSON, default=list, nullable=False)
    tile_admin_roles = Column(JSON, default=list, nullable=False)

    # Metadata
    home_description = Column(Text, nullable=True)
    agent_description = Column(Text, nullable=True)
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Frontend configuration (Phase 4)
    icon_path = Column(String(500), nullable=True)
    route_path = Column(String(255), nullable=True)
    categories = Column(JSON, default=list, nullable=True)
    suggested_prompts = Column(JSON, default=list, nullable=True)

    # Audit
    created_by = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_by = Column(String(255), nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f"<AgentTypeDefinition(agent_name='{self.agent_name}', app_name='{self.app_name}', is_active={self.is_active})>"

    def to_dict(self) -> dict:
        """Convert model to dictionary representation."""
        return {
            "id": self.id,
            "agent_name": self.agent_name,
            "app_name": self.app_name,
            "features": {
                "editable": self.feature_editable,
                "user_specific": self.feature_user_specific,
                "model_selection_open": self.feature_model_selection_open,
                "hidden": self.feature_hidden,
                "restricted": self.feature_restricted,
            },
            "security": {
                "redact_conversation_message": self.security_redact_conversation_message,
            },
            "access_control": {
                "hardcoded_admins": self.hardcoded_admins or [],
                "user_only_roles": self.user_only_roles or [],
                "tile_admin_roles": self.tile_admin_roles or [],
            },
            "home_description": self.home_description,
            "agent_description": self.agent_description,
            "display_order": self.display_order,
            "is_active": self.is_active,
            "icon_path": self.icon_path,
            "route_path": self.route_path,
            "categories": self.categories or [],
            "suggested_prompts": self.suggested_prompts or [],
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_by": self.updated_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AgentWelcomeConfig(Base):
    """Welcome screen configuration for agents."""
    __tablename__ = "agent_welcome_configs"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(100), unique=True, nullable=False, index=True)
    long_description = Column(Text, nullable=True)
    layout_variant = Column(String(20), default="grid", nullable=True)
    sample_prompts_title = Column(String(255), nullable=True)
    custom_section_description = Column(Text, nullable=True)
    custom_section_button_label = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<AgentWelcomeConfig(agent_name='{self.agent_name}', layout_variant='{self.layout_variant}')>"


class AgentSamplePrompt(Base):
    """Welcome screen sample prompts for agents."""
    __tablename__ = "agent_sample_prompts"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    display_order = Column(Integer, default=0, nullable=False)
    icon = Column(String(50), nullable=False)
    text = Column(Text, nullable=False)
    description = Column(Text, nullable=False)
    icon_image = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<AgentSamplePrompt(agent_name='{self.agent_name}', order={self.display_order})>"


class AgentQuickAction(Base):
    """Quick action buttons for agent welcome screens."""
    __tablename__ = "agent_quick_actions"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    display_order = Column(Integer, default=0, nullable=False)
    icon = Column(String(50), nullable=True)
    icon_image = Column(String(500), nullable=True)
    label = Column(String(255), nullable=False)
    action = Column(Text, nullable=False)
    action_type = Column(String(20), default="prefill", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<AgentQuickAction(agent_name='{self.agent_name}', label='{self.label}', action_type='{self.action_type}')>"


class Top40SuccessMetric(Base):
    """Period-based (YYYY-MM) actual and expected values for each Top40 success metric"""
    __tablename__ = "top40_success_metrics"

    id = Column(Integer, primary_key=True, index=True)
    initiative_id = Column(
        Integer,
        ForeignKey("top40_initiatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_id = Column(
        Integer,
        ForeignKey("top40_metrics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reporting_cycle_id = Column(
        Integer,
        ForeignKey("top40_reporting_cycles.id"),
        nullable=False,
        index=True,
    )
    period = Column(String(7), nullable=False)  # 'YYYY-MM'
    actual_value = Column(Numeric(20, 6))
    expected_value = Column(Numeric(20, 6))
    actual_formatted = Column(Text)
    expected_formatted = Column(Text)
    source = Column(String(10), default="manual")
    # Path A (multi-dimension) only: [{label, rawValue, formatted}, ...]
    # Enables per-dimension MoM delta in the frontend. NULL for Path B metrics.
    dimension_actuals = Column(JSONB, nullable=True)
    # Multiple Midas URLs support (migration 070): Per-URL dimension values
    # {"primary": [{label, rawValue, formatted}, ...], "secondary": [...]}
    # When metric has allow_multiple_midas_urls=true and both sources configured
    dimension_actuals_per_url = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("initiative_id", "metric_id", "period", name="uq_metric_period"),
    )

    def __repr__(self):
        return f"<Top40SuccessMetric(metric_id={self.metric_id}, period='{self.period}', source='{self.source}')>"


class Top40MetricsSnapshot(Base):
    """Biweekly and monthly point-in-time snapshots of Top40 data for MoM reporting"""
    __tablename__ = "top40_metrics_snapshot"

    id = Column(Integer, primary_key=True, index=True)
    reporting_cycle_id = Column(
        Integer,
        ForeignKey("top40_reporting_cycles.id"),
        nullable=False,
        index=True,
    )
    snapshot_type = Column(String(20), nullable=False)
    snapshot_date = Column(Date, nullable=False, default=date.today)
    taken_by = Column(String(100))  # NULL for cron jobs, username for manual triggers
    data = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self):
        return f"<Top40MetricsSnapshot(id={self.id}, type='{self.snapshot_type}', date='{self.snapshot_date}')>"


class Top40Newsletter(Base):
    """Monthly TopX newsletter — draft → approved → published lifecycle"""
    __tablename__ = "topx_newsletters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    reporting_cycle_id = Column(
        Integer,
        ForeignKey("top40_reporting_cycles.id"),
        nullable=False,
        index=True,
    )
    period = Column(String(7), nullable=False)        # "2026-03"
    status = Column(String(20), nullable=False, default="draft")  # draft | approved | published
    html_content = Column(Text, nullable=True)
    sections_json = Column(JSONB, nullable=True)
    announcement_text = Column(Text, nullable=True)
    generated_by = Column(String(255), nullable=True)
    approved_by = Column(String(255), nullable=True)
    published_by = Column(String(255), nullable=True)
    slack_channel = Column(String(255), nullable=True)
    slack_ts = Column(String(50), nullable=True)
    slack_file_id = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Top40Newsletter(id={self.id}, period='{self.period}', status='{self.status}')>"


class NotificationConfig(Base):
    """Single-row configuration table for Top40 reporting deadline and reminders"""
    __tablename__ = "topx_notification_config"

    id = Column(Integer, primary_key=True)
    monthly_refresh_day = Column(Integer, nullable=False)
    deadline_day = Column(Integer, nullable=False)
    reminder_days_7 = Column(Boolean, nullable=False, default=True)
    reminder_days_3 = Column(Boolean, nullable=False, default=True)
    reminder_days_1 = Column(Boolean, nullable=False, default=True)
    reminder_day_of = Column(Boolean, nullable=False, default=True)
    # Slack configuration
    slack_enabled = Column(Boolean, nullable=False, default=False)
    slack_admin_channel_id = Column(String(255), nullable=True)  # Channel ID for admin notifications/snapshots
    slack_reminder_channel_id = Column(String(255), nullable=True)  # Channel ID for all reminders (manual + scheduled)
    slack_template_reminder = Column(Text, nullable=True, default=(
        "⏰ *TopX Deadline Reminder for {cycle_name}*\n\n"
        "Deadline is in *{days_remaining} days* ({deadline_date}).\n\n"
        "*Incomplete Initiatives:*\n{initiative_list}\n\n"
        "Please update your initiatives before the deadline."
    ))
    slack_template_snapshot = Column(Text, nullable=True, default=(
        ":chart_with_upwards_trend: *Top40 Snapshot Published*\n\n"
        "*Cycle:* {{cycleName}}\n"
        "*Period:* {{period}}\n"
        "*Published At:* {{publishedTime}}\n\n"
        "*Summary:*\n"
        "• Total Initiatives: {{totalInitiatives}}\n"
        "• Completed: {{completedCount}} ({{completionRate}}%)\n"
        "• Incomplete: {{incompleteCount}}\n\n"
        "{{viewSnapshotLink}}"
    ))
    # Newsletter configuration
    reknew_slack_enabled = Column(Boolean, nullable=False, default=False)
    newsletter_slack_channel = Column(String(255), nullable=True)  # e.g. "C09GG68SAM9"
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(String(255))

    def __repr__(self):
        return f"<NotificationConfig(id={self.id}, refresh_day={self.monthly_refresh_day}, deadline={self.deadline_day})>"


class DataCycleConfig(Base):
    """Single-row configuration table for Top40 monthly data cycle (simplified 2-field design)"""
    __tablename__ = "topx_data_cycle_config"

    id = Column(Integer, primary_key=True)
    monthly_refresh_day = Column(Integer, nullable=False)
    deadline_day = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = Column(String(255))

    def __repr__(self):
        return f"<DataCycleConfig(id={self.id}, refresh_day={self.monthly_refresh_day}, deadline={self.deadline_day})>"


class TopxInitiativesHistory(Base):
    """Audit trail for initiative-level field changes (migration 064)"""
    __tablename__ = "topx_initiatives_history"

    history_id = Column(Integer, primary_key=True, autoincrement=True)
    initiative_id = Column(
        Integer,
        ForeignKey("top40_initiatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name = Column(String(100), nullable=False)
    old_value = Column(Text)
    new_value = Column(Text)
    changed_by = Column(String(255), nullable=False)  # Username from JWT
    changed_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    source = Column(String(50), default="manual", nullable=False)

    def __repr__(self):
        return f"<TopxInitiativesHistory(history_id={self.history_id}, initiative_id={self.initiative_id}, field='{self.field_name}', changed_by='{self.changed_by}')>"


class TopxSuccessMetricsHistory(Base):
    """Audit trail for metric attribute changes (migration 064)"""
    __tablename__ = "topx_success_metrics_history"

    history_id = Column(Integer, primary_key=True, autoincrement=True)
    metric_id = Column(
        Integer,
        ForeignKey("top40_success_metrics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initiative_id = Column(Integer, nullable=False, index=True)  # Denormalized
    field_name = Column(String(100), nullable=False)
    old_value = Column(Text)
    new_value = Column(Text)
    changed_by = Column(String(255), nullable=False)
    changed_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    source = Column(String(50), default="manual", nullable=False)

    def __repr__(self):
        return f"<TopxSuccessMetricsHistory(history_id={self.history_id}, metric_id={self.metric_id}, field='{self.field_name}', changed_by='{self.changed_by}')>"


class TopxSuccessMetricsActualsHistory(Base):
    """Audit trail for period-specific actuals changes (migration 064)"""
    __tablename__ = "topx_success_metrics_actuals_history"

    history_id = Column(Integer, primary_key=True, autoincrement=True)
    metric_id = Column(
        Integer,
        ForeignKey("top40_success_metrics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initiative_id = Column(Integer, nullable=False, index=True)  # Denormalized
    period = Column(String(7), nullable=False)  # 'YYYY-MM'
    field_name = Column(String(100), nullable=False)
    old_value = Column(Text)
    new_value = Column(Text)
    changed_by = Column(String(255), nullable=False)
    changed_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    source = Column(String(50), default="manual", nullable=False)

    def __repr__(self):
        return f"<TopxSuccessMetricsActualsHistory(history_id={self.history_id}, metric_id={self.metric_id}, period='{self.period}', field='{self.field_name}')>"


class TopxMetricNotes(Base):
    """Cell notes for TopX metric fields (migration 067)"""
    __tablename__ = "topx_metric_notes"

    note_id = Column(Integer, primary_key=True, autoincrement=True)
    metric_id = Column(
        Integer,
        ForeignKey("top40_metrics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initiative_id = Column(Integer, nullable=False, index=True)  # Denormalized
    field_name = Column(String(50), nullable=False)  # 'metric_name', 'baseline', 'target'
    note_text = Column(Text, nullable=False)
    created_by = Column(String(255), nullable=False)  # Username from get_current_user_info()
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_by = Column(String(255))
    updated_at = Column(DateTime(timezone=True))

    def __repr__(self):
        return f"<TopxMetricNotes(note_id={self.note_id}, metric_id={self.metric_id}, field='{self.field_name}')>"


class TopXPageVisit(Base):
    """Day-level page visit counter for the TopX Impact Scorecard (migration 076)"""
    __tablename__ = "topx_page_visits"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    user_id         = Column(String(255), nullable=False, index=True)
    visit_date      = Column(Date, nullable=False)
    visit_count     = Column(Integer, nullable=False, default=1)
    last_visited_at = Column(DateTime(timezone=True), nullable=False)
    created_at      = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "visit_date", name="unique_topx_page_visits_user_date"),
    )

    def __repr__(self):
        return f"<TopXPageVisit(id={self.id}, user_id='{self.user_id}', visit_date='{self.visit_date}', visit_count={self.visit_count})>"


class QualiSightAnalysis(Base):
    """Persisted QualiSight qualitative analyses."""

    __tablename__ = "qualisight_analyses"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(String(255), unique=True, nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    filters = Column(JSON, nullable=False)
    analysis_types = Column(JSON, nullable=False)
    input_records_count = Column(Integer, nullable=False, default=0)
    filtered_records_count = Column(Integer, nullable=False, default=0)
    results = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<QualiSightAnalysis(analysis_id='{self.analysis_id}', user_id='{self.user_id}', name='{self.name}')>"


class QualiSightAnalysisFavorite(Base):
    """Per-user favorites for QualiSight analyses (supports favoriting others' public analyses)."""

    __tablename__ = "qualisight_analysis_favorites"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(String(255), nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<QualiSightAnalysisFavorite(analysis_id='{self.analysis_id}', user_id='{self.user_id}')>"


class QualiSightSharedAnalysis(Base):
    """Store public shareable links for QualiSight analyses."""

    __tablename__ = "qualisight_shared_analyses"

    id = Column(Integer, primary_key=True, index=True)
    share_token = Column(String(255), unique=True, nullable=False, index=True)
    analysis_id = Column(String(255), nullable=False, index=True)
    shared_by_user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True, index=True)
    allow_public_access = Column(Boolean, default=True)
    access_count = Column(Integer, default=0)
    last_accessed_at = Column(DateTime, nullable=True)

    def is_expired(self) -> bool:
        """Check if the shared analysis has expired."""
        if self.expires_at is None:
            return False
        return datetime.utcnow() > self.expires_at

    def increment_access_count(self):
        """Increment access count and update last accessed time."""
        self.access_count += 1
        self.last_accessed_at = datetime.utcnow()

    def __repr__(self):
        return f"<QualiSightSharedAnalysis(id='{self.id}', share_token='{self.share_token}', shared_by_user_id='{self.shared_by_user_id}')>"


class QualiSightPreview(Base):
    """Persisted QualiSight preview payloads before analysis."""

    __tablename__ = "qualisight_previews"

    id = Column(Integer, primary_key=True, index=True)
    preview_id = Column(String(255), unique=True, nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    filters = Column(JSON, nullable=False)
    feedback_sources = Column(JSON, nullable=False)
    total_messages_found = Column(Integer, nullable=False, default=0)
    sampled_messages_count = Column(Integer, nullable=False, default=0)
    is_sampled = Column(Boolean, default=False, nullable=False)
    is_translated = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class QualiSightPreviewMessage(Base):
    """Messages belonging to a QualiSight preview."""

    __tablename__ = "qualisight_preview_messages"

    id = Column(Integer, primary_key=True, index=True)
    preview_id = Column(String(255), nullable=False, index=True)
    message_index = Column(Integer, nullable=False)
    original_message = Column(Text, nullable=False)
    translated_message = Column(Text, nullable=True)
    booking_code = Column(String(255), nullable=True)
    feedback_source = Column(String(100), nullable=False)
    created_at_original = Column(String(255), nullable=True)
    merchant_id = Column(String(255), nullable=True)
    sessionid = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class MonteGraph(Base):
    """DAG graph definitions for the Monte simulation editor."""

    __tablename__ = "monte_graphs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    name = Column(String(255), nullable=False, default="Untitled Model")
    description = Column(String(1000), nullable=False, default="")
    nodes = Column(JSONB, nullable=False, default=list)
    edges = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    runs = relationship("MonteSimulationRun", back_populates="graph", cascade="all, delete-orphan")
    connectors = relationship("MonteDataConnector", back_populates="graph", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<MonteGraph(id={self.id}, name={self.name!r}, user_id={self.user_id!r})>"


class MonteSimulationRun(Base):
    """Individual simulation runs linked to a MonteGraph."""

    __tablename__ = "monte_simulation_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    graph_id = Column(UUID(as_uuid=True), ForeignKey("monte_graphs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending")
    n_iterations = Column(Integer, nullable=False, default=10_000)
    seed = Column(Integer, nullable=True)
    graph_snapshot = Column(JSONB, nullable=False, default=dict)
    results = Column(JSONB, nullable=True)
    error = Column(String(2000), nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    graph = relationship("MonteGraph", back_populates="runs")

    def __repr__(self) -> str:
        return f"<MonteSimulationRun(id={self.id}, status={self.status!r})>"


class MonteDataConnector(Base):
    """Data source connectors linked to a MonteGraph node."""

    __tablename__ = "monte_data_connectors"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    graph_id = Column(UUID(as_uuid=True), ForeignKey("monte_graphs.id", ondelete="CASCADE"), nullable=False, index=True)
    node_id = Column(String(100), nullable=False)
    connector_type = Column(String(20), nullable=False)
    config = Column(JSONB, nullable=False, default=dict)
    sample_data = Column(JSONB, nullable=True)
    last_fetched = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    graph = relationship("MonteGraph", back_populates="connectors")

    def __repr__(self) -> str:
        return f"<MonteDataConnector(id={self.id}, connector_type={self.connector_type!r}, node_id={self.node_id!r})>"


# ─── Monte AI Conversation Model ─────────────────────────────────────────────


class MonteAIConversation(Base):
    """Persisted AI chat history per user per graph, including the model used."""

    __tablename__ = "monte_ai_conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    graph_id = Column(UUID(as_uuid=True), ForeignKey("monte_graphs.id", ondelete="CASCADE"), nullable=True, index=True)
    model = Column(String(255), nullable=False, default="aws/global.anthropic.claude-sonnet-4-6")
    messages = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<MonteAIConversation(id={self.id}, user_id={self.user_id!r}, graph_id={self.graph_id})>"


# ─── Funnelytics FAQ & Feature Request Models ────────────────────────────────


class FunnelyticsFaqQuestion(Base):
    """FAQ questions posted by Funnelytics users."""

    __tablename__ = "funnelytics_faq_questions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    body = Column(Text, nullable=False)
    asked_by = Column(String(255), nullable=False, index=True)
    is_pinned = Column(Boolean, default=False)
    is_resolved = Column(Boolean, default=False)
    answer_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    answers = relationship("FunnelyticsFaqAnswer", back_populates="question", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<FunnelyticsFaqQuestion(id={self.id}, title='{self.title[:40]}', asked_by='{self.asked_by}')>"


class FunnelyticsFaqAnswer(Base):
    """Answers to Funnelytics FAQ questions."""

    __tablename__ = "funnelytics_faq_answers"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("funnelytics_faq_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    body = Column(Text, nullable=False)
    answered_by = Column(String(255), nullable=False, index=True)
    is_accepted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    question = relationship("FunnelyticsFaqQuestion", back_populates="answers")

    def __repr__(self):
        return f"<FunnelyticsFaqAnswer(id={self.id}, question_id={self.question_id}, answered_by='{self.answered_by}')>"


class FunnelyticsFeatureRequest(Base):
    """Feature requests submitted by Funnelytics users with voting."""

    __tablename__ = "funnelytics_feature_requests"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    requested_by = Column(String(255), nullable=False, index=True)
    status = Column(String(50), default="open")
    vote_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    votes = relationship("FunnelyticsFeatureVote", back_populates="feature_request", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<FunnelyticsFeatureRequest(id={self.id}, title='{self.title[:40]}', votes={self.vote_count})>"


class FunnelyticsFeatureVote(Base):
    """Tracks which users have voted for which feature requests."""

    __tablename__ = "funnelytics_feature_votes"

    id = Column(Integer, primary_key=True, index=True)
    feature_request_id = Column(Integer, ForeignKey("funnelytics_feature_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    feature_request = relationship("FunnelyticsFeatureRequest", back_populates="votes")

    __table_args__ = (UniqueConstraint("feature_request_id", "user_id", name="uq_feature_vote_user"),)

    def __repr__(self):
        return f"<FunnelyticsFeatureVote(feature_request_id={self.feature_request_id}, user_id='{self.user_id}')>"


class EnergonReport(Base):
    """Stores generated Energon reports with shareable links."""

    __tablename__ = "energon_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    energon_report_id = Column(String(25), unique=True, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)

    country = Column(String(255), nullable=False)
    vertical = Column(String(255), nullable=False)
    product_offering = Column(String(255), nullable=False)
    analysis_start_date = Column(String(20), nullable=False)
    analysis_end_date = Column(String(20), nullable=False)

    report_html = Column(Text, nullable=False, default="")
    report_data = Column(JSONB, nullable=False, default=dict)
    llm_usage = Column(JSONB, nullable=True)

    report_generation_start_timestamp_utc = Column(DateTime, nullable=False, default=datetime.utcnow)
    report_generation_end_timestamp_utc = Column(DateTime, nullable=False, default=datetime.utcnow)
    report_generation_status = Column(String(10), nullable=True)  # None=in progress, 'success', 'failure', 'cancelled'

    access_count = Column(Integer, nullable=False, default=0)

    last_accessed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "report_generation_status IN ('success', 'failure', 'cancelled')",
            name="energon_reports_report_generation_status_check",
        ),
    )

    def increment_access_count(self) -> None:
        self.access_count += 1
        self.last_accessed_at = datetime.utcnow()

    def __repr__(self) -> str:
        return (
            f"<EnergonReport(energon_report_id='{self.energon_report_id}', "
            f"user='{self.user_id}', status='{self.report_generation_status}')>"
        )



class VeritasValidationRun(Base):
    """Per-user validation run metrics for the Veritas reconciliation tool."""

    __tablename__ = "veritas_validation_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(String(255), nullable=False, index=True)
    report_name = Column(String(500), nullable=False, default="")

    # Source file metadata
    source_a_file_name = Column(String(500), nullable=False, default="")
    source_b_file_name = Column(String(500), nullable=False, default="")
    source_a_row_count = Column(Integer, nullable=False, default=0)
    source_b_row_count = Column(Integer, nullable=False, default=0)
    source_a_file_size = Column(Integer, nullable=False, default=0)
    source_b_file_size = Column(Integer, nullable=False, default=0)

    # Reconciliation config
    column_mapping_count = Column(Integer, nullable=False, default=0)
    tolerance = Column(Float, nullable=True)
    standardize_keys = Column(Boolean, nullable=False, default=False)
    standardize_dates = Column(Boolean, nullable=False, default=False)

    # Result summary
    total_rows_a = Column(Integer, nullable=False, default=0)
    total_rows_b = Column(Integer, nullable=False, default=0)
    matched_rows = Column(Integer, nullable=False, default=0)
    variance_count = Column(Integer, nullable=False, default=0)
    total_variance_amount = Column(Float, nullable=False, default=0)
    missing_in_a = Column(Integer, nullable=False, default=0)
    missing_in_b = Column(Integer, nullable=False, default=0)
    amount_mismatches = Column(Integer, nullable=False, default=0)
    within_tolerance_count = Column(Integer, nullable=False, default=0)

    run_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self):
        return f"<VeritasValidationRun(id={self.id}, user_id='{self.user_id}', report='{self.report_name}')>"


class TopXKnowledgeDoc(Base):
    """Curated Google Drive documents used by the Re-knew agent as knowledge context."""
    __tablename__ = "topx_knowledge_docs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    drive_url = Column(String(1024), nullable=False)
    drive_file_id = Column(String(255), nullable=False)    # extracted from drive_url at insert
    drive_file_name = Column(String(512), nullable=True)   # resolved from Drive API at insert
    mime_type = Column(String(255), nullable=True)         # resolved from Drive API at insert
    web_view_link = Column(String(1024), nullable=True)    # resolved from Drive API at insert
    is_active = Column(Boolean, nullable=False, default=True)
    doc_category = Column(String(50), nullable=False, default="reference")  # 'reference' | 'newsletter'
    max_chars = Column(Integer, nullable=False, default=30000)
    anchor_user_id = Column(String(255), nullable=True)    # admin email whose OAuth token fetches this doc
    # Cache columns — extracted_text is never cleared on fetch failure
    extracted_text = Column(Text, nullable=True)
    token_estimate = Column(Integer, nullable=True)        # approximate token count (char_count / 4)
    last_fetched_at = Column(DateTime(timezone=True), nullable=True)
    last_fetch_status = Column(String(50), nullable=True)  # 'ok' | 'error'
    fetch_error = Column(Text, nullable=True)
    created_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<TopXKnowledgeDoc(id={self.id}, name='{self.drive_file_name}', active={self.is_active})>"


class PortalSkill(Base):
    """
    Private/restricted skills registered directly in the portal.

    These skills live in GitLab (same SKILL.md format as public skills) but are
    managed here rather than via the public mcp-server-registry, so they are
    scoped to a specific restricted tile (agent).

    Permission semantics:
    - tile_name = NULL    → legacy skill; visible only to owner (created_by)
    - tile_name = <name>  → visible to users who belong to that tile's OIDC groups
                            (tile_admin_roles OR user_only_roles in permissions.py)
    - created_by always retains full access (view + edit + delete)
    - Only tile admins may register new skills; user-only members may only view/use

    Skill IDs are surfaced to the frontend / agent layer as ``portal:{id}`` so they
    can be distinguished from public registry skill IDs which are plain integers.
    """

    __tablename__ = "portal_skills"
    __table_args__ = (
        UniqueConstraint(
            "gitlab_file_path", "gitlab_project_id", name="uq_portal_skills_gitlab"
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)

    # GitLab source of truth
    gitlab_project_id = Column(String(255), nullable=False)   # numeric project ID (API use)
    gitlab_project_path = Column(String(1024), nullable=True)  # e.g. "analytics/edw-skills-store"
    gitlab_file_path = Column(String(1024), nullable=False)
    gitlab_default_branch = Column(String(255), nullable=True)  # e.g. "main"
    file_content = Column(EncryptedText, nullable=False)  # cached SKILL.md (encrypted at rest)

    # Ownership & metadata
    created_by = Column(String(255), nullable=False, index=True)
    author = Column(String(255), nullable=False)
    tags = Column(ARRAY(String), nullable=True)
    status = Column(String(50), nullable=False, default="active", index=True)

    # Tile-scoped access control
    # NULL = legacy skill (visible to owner only); otherwise restricts to tile's OIDC groups
    tile_name = Column(String(255), nullable=True, index=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<PortalSkill(id={self.id}, name='{self.name}', tile='{self.tile_name}', created_by='{self.created_by}')>"
