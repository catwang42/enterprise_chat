"""
Utility route to clear cached PDW Redshift OAuth data (DEV ONLY)
"""

import logging
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.config import app_config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/pdw-redshift", tags=["PDW Redshift OAuth"])


@router.get("/clear-cache")
async def clear_pdw_redshift_cache(request: Request):
    """Clear cached PDW Redshift OAuth data (DEV ONLY)"""
    if not app_config.is_dev():
        raise HTTPException(status_code=404, detail="Not found")
    try:
        from app.routes.oidc import oidc_auth_manager
        session_id = request.cookies.get("auth-session")
        if not session_id:
            return JSONResponse(content={"success": False, "message": "Not logged in"})
        
        oidc_auth_manager.session_store.set_session_token(session_id, "pdw_redshift_oauth_config", "")
        oidc_auth_manager.session_store.set_session_token(session_id, "pdw_redshift_access_token", "")
        
        request.session.pop("pdw_redshift_oauth_state", None)
        request.session.pop("pdw_redshift_oauth_code_verifier", None)
        request.session.pop("pdw_redshift_oauth_client_id", None)
        request.session.pop("pdw_redshift_oauth_popup", None)
        request.session.pop("pdw_redshift_token_expires_in", None)
        
        logger.info(f"✅ Cleared PDW Redshift OAuth cache for session {session_id}")
        return JSONResponse(content={"success": True, "message": "PDW Redshift OAuth cache cleared. Try logging in again."})
    except Exception as e:
        logger.error(f"❌ Error clearing PDW Redshift cache: {e}")
        return JSONResponse(content={"success": False, "message": f"Error: {str(e)}"})


