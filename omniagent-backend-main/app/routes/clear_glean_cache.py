"""
Utility route to clear cached Glean OAuth data (DEV ONLY)
"""

import logging
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.config import app_config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/glean", tags=["Glean OAuth"])


@router.get("/clear-cache")
async def clear_glean_cache(request: Request):
    """Clear cached Glean OAuth client registration (DEV ONLY)"""
    # Only allow in development environment
    if not app_config.is_dev():
        raise HTTPException(status_code=404, detail="Not found")
    
    try:
        from app.routes.oidc import oidc_auth_manager
        
        session_id = request.cookies.get("auth-session")
        
        if not session_id:
            return JSONResponse(content={
                "success": False,
                "message": "Not logged in"
            })
        
        # Clear cached client info by setting to None
        # (RedisSessionStore doesn't have delete_session_token, only get/set)
        oidc_auth_manager.session_store.set_session_token(session_id, "glean_oauth_client_id", "")
        oidc_auth_manager.session_store.set_session_token(session_id, "glean_oauth_config", "")
        oidc_auth_manager.session_store.set_session_token(session_id, "glean_access_token", "")
        
        # Also clear session-based OAuth flow data
        request.session.pop("glean_oauth_state", None)
        request.session.pop("glean_oauth_code_verifier", None)
        request.session.pop("glean_oauth_client_id", None)
        request.session.pop("glean_oauth_popup", None)
        request.session.pop("glean_token_expires_in", None)
        
        logger.info(f"✅ Cleared Glean OAuth cache for session {session_id}")
        
        return JSONResponse(content={
            "success": True,
            "message": "Glean OAuth cache cleared. Try logging in again."
        })
        
    except Exception as e:
        logger.error(f"❌ Error clearing Glean cache: {e}")
        return JSONResponse(content={
            "success": False,
            "message": f"Error: {str(e)}"
        })

