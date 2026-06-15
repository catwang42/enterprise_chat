"""
Conversation Summary Routes

Provides endpoints to view conversation summaries and insights
stored by the hybrid persistence approach.
"""
import logging
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.llm.router import ModelRouter
from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.conversation_service import ConversationService
from app.storage.conversation_share_repository import ConversationShareRepository
from app.storage.models import ADKSession, ConversationShare

logger = logging.getLogger(__name__)
conversation_router = APIRouter()


async def _get_session_context_tokens(session_id: str, db: Session) -> int:
    """
    Calculate total context tokens for a session including system overhead.

    Uses current agent configuration as an approximation:
    - Message content tokens (stored in database)
    - System prompt tokens (from current agent config)
    - Tool definition tokens (from current agent config)

    Returns:
        Total context tokens, or 0 if calculation fails
    """
    try:
        # Get session to determine agent type
        adk_session = db.query(ADKSession).filter(
            ADKSession.session_id == session_id
        ).first()

        if not adk_session:
            logger.warning(f"No session found for {session_id}, returning message-only token count")
            return ConversationService.get_cumulative_token_count(session_id)

        agent_type_str = adk_session.app or adk_session.app_name

        # Resolve agent name from app_name or agent_name string
        from app.agents.config.permissions import get_agent_config
        from app.services.agent_service import agent_service

        agent_name = agent_service.get_agent_name_by_app_name(agent_type_str)
        if not agent_name and agent_service.exists(agent_type_str):
            agent_name = agent_type_str
        if not agent_name:
            logger.warning(f"Unknown agent type '{agent_type_str}' for session {session_id}")
            return ConversationService.get_cumulative_token_count(session_id)

        # Get current agent configuration (not the historical one)
        agent_config = get_agent_config(agent_name)

        # Get system prompt from current agent config
        system_prompt = agent_config.instruction if hasattr(agent_config, "instruction") else None

        # Get model name using centralized helper
        model_name = ModelRouter.get_model_name_from_config(agent_config, agent_config.llm_provider)

        # Note: We don't include tools in this calculation to avoid expensive MCP connections
        # This means the token count will be an underestimate, but it's fast and good enough
        # Real-time streaming token counts include tools and are 100% accurate
        tools = None

        # Calculate total context tokens using current config (without tools)
        total_tokens = ConversationService.calculate_total_context_tokens(
            session_id=session_id,
            model_name=model_name,
            system_prompt=system_prompt,
            tools=tools  # None - approximation without tools
        )

        logger.info(f"Calculated context tokens for session {session_id}: {total_tokens} (model: {model_name}, approximation without tool overhead)")
        return total_tokens

    except Exception as e:
        logger.error(f"Error calculating session context tokens for {session_id}: {e}")
        # Fallback to message-only count
        return ConversationService.get_cumulative_token_count(session_id)


class ConversationSummaryResponse(BaseModel):
    session_id: str
    summary: str
    key_insights: list[str]
    tools_used: list[str]
    message_count: int
    created_at: str
    updated_at: str


class UserSummariesResponse(BaseModel):
    user_id: str
    summaries: list[ConversationSummaryResponse]
    total_count: int


class ConversationMessage(BaseModel):
    role: str
    content: str
    timestamp: float
    formatted_time: str
    token_count: int | None = None  # Token count for this message
    message_type: str | None = None
    sender: str | None = None  # DB user_id (e.g. Slack speaker display name)
    is_invoker: bool | None = None  # metadata_json for slack_thread_context only


class ConversationHistoryResponse(BaseModel):
    session_id: str
    messages: list[ConversationMessage]
    total_messages: int
    total_tokens: int | None = None  # Total tokens used in conversation (messages + overhead)
    summarization_count: int | None = None  # Number of times conversation was summarized
    # Per-session token metadata — NULL for fresh or pre-deploy sessions.
    # actual_*: from API usage reports (Anthropic via unified endpoint won't have these).
    # system/tools: TokenCounter estimates of the agent's system prompt + tool schemas.
    latest_actual_input_tokens: int | None = None
    latest_actual_output_tokens: int | None = None
    latest_system_tokens: int | None = None
    latest_tools_tokens: int | None = None


def _extract_is_invoker(msg: Any) -> bool | None:
    if msg.message_type != "slack_thread_context":
        return None
    _v = (msg.metadata_json or {}).get("is_invoker")
    return bool(_v) if _v is not None else None


@conversation_router.get("/conversations/summary/{session_id}")
async def get_conversation_summary(session_id: str) -> ConversationSummaryResponse | None:
    """Get conversation summary for a specific session"""
    try:
        summary_data = ConversationService.get_session_summary(session_id)

        if not summary_data:
            raise HTTPException(status_code=404, detail="Conversation summary not found")

        return ConversationSummaryResponse(
            session_id=summary_data["session_id"],
            summary=summary_data["summary"],
            key_insights=summary_data["key_insights"],
            tools_used=summary_data["tools_used"],
            message_count=summary_data["message_count"],
            created_at=summary_data["created_at"].isoformat(),
            updated_at=summary_data["updated_at"].isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting conversation summary for {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@conversation_router.get("/conversations/user/{user_id}")
async def get_user_conversations(
    user_id: str,
    limit: int = 20
) -> UserSummariesResponse:
    """Get recent conversation summaries for a user"""
    try:
        summaries_data = ConversationService.get_user_session_summaries(user_id, limit)

        summaries = []
        for summary_data in summaries_data:
            summaries.append(ConversationSummaryResponse(
                session_id=summary_data["session_id"],
                summary=summary_data["summary"],
                key_insights=summary_data["key_insights"],
                tools_used=summary_data["tools_used"],
                message_count=summary_data["message_count"],
                created_at=summary_data["created_at"].isoformat(),
                updated_at=summary_data["updated_at"].isoformat()
            ))

        return UserSummariesResponse(
            user_id=user_id,
            summaries=summaries,
            total_count=len(summaries)
        )

    except Exception as e:
        logger.error(f"Error getting user conversations for {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@conversation_router.get("/conversations/insights/{session_id}")
async def get_conversation_insights(session_id: str) -> dict[str, Any]:
    """Get detailed insights for a conversation"""
    try:
        summary_data = ConversationService.get_session_summary(session_id)

        if not summary_data:
            raise HTTPException(status_code=404, detail="Conversation not found")

        # Enhanced insights view
        tools_used = summary_data["tools_used"]
        insights = summary_data["key_insights"]

        # Categorize tools
        tool_categories = {
            "data_exploration": [],
            "querying": [],
            "visualization": [],
            "metrics": []
        }

        for tool in tools_used:
            if "table_definition" in tool:
                tool_categories["data_exploration"].append(tool)
            elif "query" in tool:
                tool_categories["querying"].append(tool)
            elif "visualization" in tool:
                tool_categories["visualization"].append(tool)
            elif "metric" in tool:
                tool_categories["metrics"].append(tool)

        return {
            "session_id": session_id,
            "summary": summary_data["summary"],
            "insights": insights,
            "tool_usage": {
                "total_tools": len(tools_used),
                "unique_tools": len(set(tools_used)),
                "categories": tool_categories,
                "all_tools": tools_used
            },
            "conversation_stats": {
                "message_count": summary_data["message_count"],
                "created_at": summary_data["created_at"].isoformat(),
                "updated_at": summary_data["updated_at"].isoformat()
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting conversation insights for {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@conversation_router.get("/conversations/history/{session_id}")
async def get_conversation_history(
    session_id: str,
    db: Annotated[Session, Depends(get_session)]
) -> ConversationHistoryResponse:
    """Get full conversation message history for a specific session"""
    try:
        messages = ConversationService.get_conversation_messages(session_id)
        if not messages:
            raise HTTPException(status_code=404, detail="No conversation history found for this session")

        formatted_messages = []
        for msg in messages:
            formatted_messages.append(ConversationMessage(
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp,
                formatted_time=datetime.fromtimestamp(msg.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                token_count=msg.token_count,
                message_type=msg.message_type,
                sender=msg.user_id,
                is_invoker=_extract_is_invoker(msg),
            ))

        # Get total context tokens including system overhead (approximation)
        cumulative_token_count = await _get_session_context_tokens(session_id, db)

        # Get session-level token metadata from database
        summarization_count = None
        latest_actual_input_tokens = None
        latest_actual_output_tokens = None
        latest_system_tokens = None
        latest_tools_tokens = None

        try:
            adk_session = db.query(ADKSession).filter(
                ADKSession.session_id == session_id
            ).first()

            if adk_session:
                summarization_count = adk_session.summarization_count or 0
                latest_actual_input_tokens = adk_session.latest_actual_input_tokens
                latest_actual_output_tokens = adk_session.latest_actual_output_tokens
                latest_system_tokens = adk_session.latest_system_tokens
                latest_tools_tokens = adk_session.latest_tools_tokens

        except Exception as e:
            logger.warning(f"Failed to get session metadata for {session_id}: {e}", exc_info=True)

        return ConversationHistoryResponse(
            session_id=session_id,
            messages=formatted_messages,
            total_messages=len(formatted_messages),
            total_tokens=cumulative_token_count if cumulative_token_count > 0 else None,
            summarization_count=summarization_count,
            latest_actual_input_tokens=latest_actual_input_tokens,
            latest_actual_output_tokens=latest_actual_output_tokens,
            latest_system_tokens=latest_system_tokens,
            latest_tools_tokens=latest_tools_tokens,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting conversation history for {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@conversation_router.post("/conversations/migrate")
async def migrate_conversations() -> dict[str, Any]:
    """Migrate conversation history from file storage to database"""
    try:
        migrated_count = ConversationService.migrate_file_conversations_to_db()

        return {
            "success": True,
            "migrated_messages": migrated_count,
            "message": f"Successfully migrated {migrated_count} messages to database"
        }

    except Exception as e:
        logger.error(f"Error during conversation migration: {e}")
        raise HTTPException(status_code=500, detail=f"Migration failed: {e!s}")


class ManualSummarizationRequest(BaseModel):
    model_id: str  # Required model ID for summarization


@conversation_router.post("/conversations/{session_id}/summarize")
async def trigger_manual_summarization(
    session_id: str,
    request_body: ManualSummarizationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)]
) -> StreamingResponse:
    """
    Manually trigger summarization for a conversation.

    Streams two events: summarization_start immediately, then summarization_result when complete.
    """
    username, _ = user_info

    async def event_stream():
        from app.services.summarization import ManualTriggerHandler
        from app.services.summarization.service import get_forked_thread_id
        from app.streaming.agent_config import (
            get_checkpointer_context,
            setup_agent_config,
        )
        from app.streaming.events import EventFactory
        from app.utils.conversation_utils import load_conversation_state

        try:
            thread_id = get_forked_thread_id(session_id) or session_id

            async with await get_checkpointer_context() as checkpointer:
                config = setup_agent_config(thread_id)
                current_messages, original_count, load_success, _, _ = await load_conversation_state(checkpointer, config)

                if not load_success or len(current_messages) == 0:
                    error_event = {"type": "error", "session_id": session_id, "content": "No messages to summarize"}
                    yield EventFactory.create_json_event(error_event)
                    return

                # Emit start event immediately
                start_event = EventFactory.create_summarization_start_event(
                    session_id,
                    messages_count=len(current_messages),
                    tokens_before=original_count
                )
                start_event["metadata"]["status"] = "in_progress"
                yield EventFactory.create_json_event(start_event)

                try:
                    result = await ManualTriggerHandler.summarize(
                        session_id=session_id,
                        user_id=username,
                        model_id=request_body.model_id,
                        checkpointer=checkpointer,
                        config=config,
                        current_messages=current_messages
                    )
                except ValueError as e:
                    error_event = {"type": "error", "session_id": session_id, "content": str(e)}
                    yield EventFactory.create_json_event(error_event)
                    return

                if not result.success:
                    error_event = {"type": "error", "session_id": session_id, "content": result.reason or "Summarization execution failed"}
                    yield EventFactory.create_json_event(error_event)
                    return

                result_event = EventFactory.create_summarization_result_event(
                    session_id,
                    result.summary_message or "",
                    result.tokens_after
                )
                result_event["metadata"]["status"] = "completed"
                result_event["metadata"]["messages_count"] = result.messages_before
                result_event["metadata"]["tokens_before"] = result.tokens_before
                yield EventFactory.create_json_event(result_event)

        except Exception as e:
            logger.error(f"Manual summarization failed for session {session_id}: {e}", exc_info=True)
            from app.streaming.events import EventFactory
            error_event = {"type": "error", "session_id": session_id, "content": f"Summarization failed: {e!s}"}
            yield EventFactory.create_json_event(error_event)

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


# ================================
# CONVERSATION SHARING ENDPOINTS
# ================================

class ShareConversationRequest(BaseModel):
    conversation_title: str | None = None
    expires_in_hours: int = 168  # 7 days default
    share_description: str | None = None


class ShareConversationResponse(BaseModel):
    share_token: str
    share_url: str
    conversation_title: str | None
    expires_at: str
    created_at: str


class SharedConversationResponse(BaseModel):
    session_id: str
    conversation_title: str | None
    shared_by_user_id: str
    share_description: str | None
    messages: list[ConversationMessage]
    created_at: str
    access_count: int
    app_name: str | None  # Agent/tile type for correct icon display
    viewer_count: int = 0
    recent_viewers: list[str] = []
    viewer_summary: str = "Not yet viewed"


class MySharedConversationsResponse(BaseModel):
    shared_conversations: list[dict[str, Any]]
    total_count: int
    statistics: dict[str, int]


class CloneConversationResponse(BaseModel):
    new_session_id: str
    original_session_id: str
    message_count: int
    app_name: str
    conversation_title: str | None


class CloneConversationRequest(BaseModel):
    conversation_title: str | None = None

    @field_validator("conversation_title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        # Treat empty string as None (fall back to original title)
        if v is not None and v.strip() == "":
            return None
        # Validate max length (matches database constraint)
        if v is not None and len(v) > 50:
            raise ValueError("Conversation title must not exceed 50 characters")
        return v


@conversation_router.get("/conversations/{session_id}/share")
async def get_existing_share_link(
    session_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
) -> ShareConversationResponse | None:
    """
    Smart detection: Check if an existing share link exists for this conversation.
    Returns the existing share link if found, otherwise returns 404.
    This enables the hybrid UX where we show copy/delete if a link exists,
    or create flow if no link exists yet.
    """
    username, _ = user_info

    try:
        # Verify the session exists and user owns it
        adk_session = (
            db.query(ADKSession)
            .filter(ADKSession.session_id == session_id, ADKSession.user_id == username)
            .first()
        )

        if not adk_session:
            raise HTTPException(status_code=404, detail="Conversation not found or access denied")

        # Check for existing active share
        share_repo = ConversationShareRepository(db)
        existing_shares = share_repo.get_conversation_shares_by_session(session_id)

        # Filter for non-expired shares owned by the current user
        active_shares = [
            share for share in existing_shares
            if not share.is_expired() and share.shared_by_user_id == username
        ]

        if not active_shares:
            raise HTTPException(status_code=404, detail="No active share link found")

        # Return the most recent active share
        latest_share = active_shares[0]  # Already sorted by created_at desc in repository
        share_url = f"/shared/chat/{latest_share.share_token}"

        return ShareConversationResponse(
            share_token=str(latest_share.share_token),
            share_url=share_url,
            conversation_title=latest_share.conversation_title,
            expires_at=latest_share.expires_at.isoformat(),
            created_at=latest_share.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking existing share for conversation {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to check existing share link")


@conversation_router.post("/conversations/{session_id}/share")
async def share_conversation(
    session_id: str,
    request: ShareConversationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
) -> ShareConversationResponse:
    """
    Create or update a shareable link for a conversation.
    If an active share already exists, it will be updated with new parameters.
    Otherwise, a new share link will be created.
    """
    username, _ = user_info

    try:
        # Verify the session exists and user owns it
        adk_session = (
            db.query(ADKSession)
            .filter(ADKSession.session_id == session_id, ADKSession.user_id == username)
            .first()
        )

        if not adk_session:
            raise HTTPException(status_code=404, detail="Conversation not found or access denied")

        share_repo = ConversationShareRepository(db)

        # Check for existing active share by this user
        existing_shares = share_repo.get_conversation_shares_by_session(session_id)
        active_user_shares = [
            share for share in existing_shares
            if not share.is_expired() and share.shared_by_user_id == username
        ]

        if active_user_shares:
            # Update existing share instead of creating a new one
            latest_share = active_user_shares[0]
            updated_share = share_repo.update_conversation_share(
                share_token=str(latest_share.share_token),
                conversation_title=request.conversation_title or adk_session.app_name,
                share_description=request.share_description,
                expires_in_hours=request.expires_in_hours
            )

            if not updated_share:
                raise HTTPException(status_code=500, detail="Failed to update existing share link")

            conversation_share = updated_share
            logger.info(f"Updated existing share for session {session_id} by user {username}")

            # Clean up any OTHER active shares for this conversation by this user (orphaned shares)
            # This ensures we only ever have ONE active share per user per conversation
            for other_share in active_user_shares[1:]:  # Skip the first one we just updated
                share_repo.delete_conversation_share(str(other_share.share_token), user_id=username)
                logger.info(f"Cleaned up orphaned share {other_share.share_token} for session {session_id}")
        else:
            # Create a new share
            conversation_share = share_repo.create_conversation_share(
                session_id=session_id,
                shared_by_user_id=username,
                conversation_title=request.conversation_title or adk_session.app_name,
                expires_in_hours=request.expires_in_hours,
                share_description=request.share_description
            )
            logger.info(f"Created new share for session {session_id} by user {username}")

        # Generate shareable URL
        share_url = f"/shared/chat/{conversation_share.share_token}"

        return ShareConversationResponse(
            share_token=str(conversation_share.share_token),
            share_url=share_url,
            conversation_title=conversation_share.conversation_title,
            expires_at=conversation_share.expires_at.isoformat(),
            created_at=conversation_share.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sharing conversation {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to create share link")


@conversation_router.get("/conversations/shared/{share_token}")
async def get_shared_conversation(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)],
    response: Response
) -> SharedConversationResponse:
    """Get a shared conversation (requires authentication)"""
    username, groups = user_info

    # Prevent caching of shared conversation responses
    # This ensures deleted shares return 404 immediately
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    try:
        share_repo = ConversationShareRepository(db)
        conversation_share = share_repo.get_conversation_share_by_token(share_token)

        if not conversation_share:
            raise HTTPException(status_code=404, detail="Shared conversation not found or has been deleted")

        if conversation_share.is_expired():
            raise HTTPException(status_code=410, detail="This shared conversation has expired")

        # Get the ADK session to retrieve app info (needed for permission checks)
        adk_session = (
            db.query(ADKSession)
            .filter(ADKSession.session_id == conversation_share.session_id)
            .first()
        )
        app_name = adk_session.app_name if adk_session else None
        # Use 'app' field (the ID) if available, otherwise fall back to app_name
        tile_id = adk_session.app if adk_session and adk_session.app else app_name

        # Validate tile permissions
        _validate_tile_access_permissions(
            username=username,
            groups=groups,
            tile_id=tile_id,
            conversation_share=conversation_share,
            share_token=share_token,
            action="access"
        )

        # Get the conversation messages
        messages = ConversationService.get_conversation_messages(conversation_share.session_id)

        if not messages:
            raise HTTPException(status_code=404, detail="No conversation content found")

        # Record viewer and increment access count
        share_repo.record_viewer(
            share_token=share_token,
            viewer_user_id=username,
            tile_id=tile_id
        )

        # Get viewer information
        from app.storage.share_view_events_repository import ShareViewEventsRepository
        view_events_repo = ShareViewEventsRepository(db)
        viewer_count = view_events_repo.get_unique_viewer_count(share_token)
        recent_viewers = view_events_repo.get_recent_viewers(share_token, limit=3)
        viewer_summary = share_repo.get_viewer_summary(share_token)

        # Format messages
        formatted_messages = []
        for msg in messages:
            formatted_messages.append(ConversationMessage(
                role=msg.role,
                content=msg.content,
                timestamp=msg.timestamp,
                formatted_time=datetime.fromtimestamp(msg.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                token_count=msg.token_count,
                message_type=msg.message_type,
                sender=msg.user_id,
                is_invoker=_extract_is_invoker(msg),
            ))

        return SharedConversationResponse(
            session_id=conversation_share.session_id,
            conversation_title=conversation_share.conversation_title,
            shared_by_user_id=conversation_share.shared_by_user_id,
            share_description=conversation_share.share_description,
            messages=formatted_messages,
            created_at=conversation_share.created_at.isoformat(),
            access_count=conversation_share.access_count,
            app_name=app_name,
            viewer_count=viewer_count,
            recent_viewers=recent_viewers,
            viewer_summary=viewer_summary
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting shared conversation {share_token}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve shared conversation")


@conversation_router.get("/conversations/my-shares")
async def get_my_shared_conversations(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)],
    include_expired: bool = False,
    limit: int = 50
) -> MySharedConversationsResponse:
    """Get all conversations shared by the current user"""
    username, _ = user_info

    try:
        share_repo = ConversationShareRepository(db)
        shares = share_repo.get_conversation_shares_by_user(
            user_id=username,
            limit=limit,
            include_expired=include_expired
        )

        # Get statistics
        stats = share_repo.get_share_statistics(username)

        # Format response
        shared_conversations = []
        for share in shares:
            shared_conversations.append({
                "share_token": str(share.share_token),
                "session_id": share.session_id,
                "conversation_title": share.conversation_title,
                "share_description": share.share_description,
                "share_url": f"/shared/chat/{share.share_token}",
                "created_at": share.created_at.isoformat(),
                "expires_at": share.expires_at.isoformat(),
                "access_count": share.access_count,
                "is_expired": share.is_expired(),
                "allow_public_access": share.allow_public_access
            })

        return MySharedConversationsResponse(
            shared_conversations=shared_conversations,
            total_count=len(shared_conversations),
            statistics=stats
        )

    except Exception as e:
        logger.error(f"Error getting shared conversations for user {username}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve shared conversations")


@conversation_router.delete("/conversations/shared/{share_token}")
async def revoke_shared_conversation(
    share_token: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
) -> dict[str, str]:
    """
    Revoke a shared conversation (owner only).
    This will delete ALL active shares for the conversation by this user to prevent orphaned shares.
    """
    username, _ = user_info

    try:
        share_repo = ConversationShareRepository(db)

        # First, verify the share exists and user owns it
        share = share_repo.get_conversation_share_by_token(share_token)
        if not share or share.shared_by_user_id != username:
            raise HTTPException(status_code=404, detail="Shared conversation not found or access denied")

        session_id = share.session_id

        # Delete the specified share
        success = share_repo.delete_conversation_share(share_token, user_id=username)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete share")

        # Clean up any other active shares for this conversation by this user
        # This prevents orphaned shares from appearing after deletion
        all_shares = share_repo.get_conversation_shares_by_session(session_id)
        deleted_count = 1  # We already deleted one

        for other_share in all_shares:
            if (other_share.shared_by_user_id == username and
                str(other_share.share_token) != share_token and
                not other_share.is_expired()):
                share_repo.delete_conversation_share(str(other_share.share_token), user_id=username)
                deleted_count += 1
                logger.info(f"Cleaned up orphaned share {other_share.share_token} for session {session_id}")

        logger.info(f"Deleted {deleted_count} share(s) for session {session_id} by user {username}")
        return {"message": "Shared conversation revoked successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error revoking shared conversation {share_token}: {e}")
        raise HTTPException(status_code=500, detail="Failed to revoke shared conversation")


@conversation_router.put("/conversations/shared/{share_token}")
async def update_shared_conversation(
    share_token: str,
    request: ShareConversationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Annotated[Session, Depends(get_session)]
) -> ShareConversationResponse:
    """Update a shared conversation (owner only)"""
    username, _ = user_info

    try:
        share_repo = ConversationShareRepository(db)

        # First verify ownership
        existing_share = share_repo.get_conversation_share_by_token(share_token)
        if not existing_share or existing_share.shared_by_user_id != username:
            raise HTTPException(status_code=404, detail="Shared conversation not found or access denied")

        # Update the share
        updated_share = share_repo.update_conversation_share(
            share_token=share_token,
            conversation_title=request.conversation_title,
            share_description=request.share_description,
            expires_in_hours=request.expires_in_hours
        )

        if not updated_share:
            raise HTTPException(status_code=500, detail="Failed to update shared conversation")

        return ShareConversationResponse(
            share_token=str(updated_share.share_token),
            share_url=f"/shared/chat/{updated_share.share_token}",
            conversation_title=updated_share.conversation_title,
            expires_at=updated_share.expires_at.isoformat(),
            created_at=updated_share.created_at.isoformat()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating shared conversation {share_token}: {e}")
        raise HTTPException(status_code=500, detail="Failed to update shared conversation")


# ================================
# CONVERSATION CLONING ENDPOINT
# ================================

def _validate_tile_access_permissions(
    username: str,
    groups: list[str],
    tile_id: str | None,
    conversation_share: ConversationShare,
    share_token: str,
    action: str = "access"  # "access" or "clone"
) -> None:
    """
    Validate that a user has permission to access/clone a shared conversation from a specific tile.
    
    This function enforces two levels of security:
    1. If allow_public_access=False: Only users with tile permissions can access
    2. If tile is restricted/hidden: Only authorized users can access (even if publicly shared)
    
    Args:
        username: The user's username
        groups: The user's OIDC groups
        tile_id: The tile/agent ID (e.g., "Finsight", "Insights Lab")
        conversation_share: The ConversationShare object
        share_token: The share token (for logging)
        action: Either "access" or "clone" (for error messages)
        
    Raises:
        HTTPException: 403 if user lacks required permissions
    """
    from app.agents.config.permissions import can_view_agent
    from app.apps.registry import portal_registry

    has_tile_permission = False
    tile_id_lower = tile_id.lower() if tile_id else None
    is_tile_restricted = False

    if tile_id_lower:
        has_tile_permission = can_view_agent(username, groups, tile_id_lower)

        # Check if this is a restricted tile (requires explicit permission)
        # Note: Hidden tiles are NOT restricted - they're just not shown on dashboard
        # but can still have public shared links
        app = portal_registry.get_app(tile_id_lower)
        if app:
            is_tile_restricted = app.is_restricted()

    # If allow_public_access is False, only users with explicit tile permissions can access
    if not conversation_share.allow_public_access:
        if not has_tile_permission:
            logger.warning(
                f"User {username} attempted to {action} non-public shared conversation "
                f"from tile '{tile_id_lower}' without permissions (share_token={share_token})"
            )
            raise HTTPException(
                status_code=403,
                detail="This conversation is not publicly accessible. "
                       "Please contact the tile administrator for access."
            )

    # For restricted tiles, verify the viewer has permission (even if publicly shared)
    if is_tile_restricted and not has_tile_permission:
        logger.warning(
            f"User {username} attempted to {action} shared conversation from "
            f"restricted tile '{tile_id_lower}' (share_token={share_token})"
        )
        raise HTTPException(
            status_code=403,
            detail=f"You do not have permission to {action} conversations from this tile. "
                   "Please contact the tile administrator for access."
        )


@conversation_router.post("/conversations/shared/{share_token}/clone")
async def clone_shared_conversation(
    share_token: str,
    request: CloneConversationRequest = CloneConversationRequest(),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    db: Annotated[Session, Depends(get_session)] = None
) -> CloneConversationResponse:
    """
    Clone a shared conversation into a new session owned by the current user.

    Creates a complete independent copy including:
    - All conversation messages
    - LangGraph agent state (checkpoints)
    - Session configuration (app_name, agent_type)

    Optionally accepts a custom conversation_title in the request body.
    """
    username, groups = user_info

    try:
        # Validate share token exists
        share_repo = ConversationShareRepository(db)
        conversation_share = share_repo.get_conversation_share_by_token(share_token)

        if not conversation_share:
            raise HTTPException(status_code=404, detail="Shared conversation not found")

        if conversation_share.is_expired():
            raise HTTPException(status_code=410, detail="This shared conversation has expired")

        # Get source session info (needed for permission checks)
        adk_session = db.query(ADKSession).filter(
            ADKSession.session_id == conversation_share.session_id
        ).first()

        if not adk_session:
            raise HTTPException(status_code=404, detail="Original session not found")

        # Get tile ID for permission checks
        tile_id = adk_session.app or adk_session.app_name

        # Validate tile permissions
        _validate_tile_access_permissions(
            username=username,
            groups=groups,
            tile_id=tile_id,
            conversation_share=conversation_share,
            share_token=share_token,
            action="clone"
        )

        # Clone the conversation (service handles transaction & commit)
        try:
            new_session_id, message_count = ConversationService.clone_shared_conversation(
                source_session_id=conversation_share.session_id,
                source_user_id=conversation_share.shared_by_user_id,
                target_user_id=username,
                source_session_info={
                    "app_name": adk_session.app_name,
                    "agent_type": adk_session.app,
                    "cumulative_token_count": adk_session.cumulative_token_count or 0,
                    "summarization_count": adk_session.summarization_count or 0
                },
                conversation_title=request.conversation_title,
                db=db
            )
        except ValueError as e:
            # Validation error (no checkpoints) - already rolled back
            logger.warning(f"Clone validation failed: {e}")
            raise HTTPException(status_code=400, detail=str(e))

        # Get the actual title used (custom if provided, otherwise original)
        final_title = request.conversation_title or adk_session.conversation_title

        # Record analytics (non-fatal, after successful clone)
        # Note: Clone transaction already committed, analytics in new transaction
        try:
            share_repo = ConversationShareRepository(db)
            share_repo.record_viewer(
                share_token=share_token,
                viewer_user_id=username,
                tile_id=adk_session.app or adk_session.app_name,
                increment_counter=True
            )
            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning(f"Failed to record clone analytics: {e}")

        # Return success
        return CloneConversationResponse(
            new_session_id=new_session_id,
            original_session_id=conversation_share.session_id,
            message_count=message_count,
            app_name=adk_session.app_name,
            conversation_title=final_title
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Clone endpoint failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clone conversation: {e!s}"
        )


