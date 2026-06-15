"""
Comms Compass API Routes

API endpoints for push notification content generation and performance reporting.
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.apps.non_chat.comms_compass.config import (
    ContentGeneratorConfig,
    DataAgentConfig,
)
from app.apps.non_chat.comms_compass.processor import CommsCompassProcessor
from app.routes.system_prompts import get_current_user_info

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/comms-compass", tags=["Comms Compass"])


def _expand_llm_error(err_msg: str) -> str:
    """Add diagnostic hints to LLM errors (401, connection, etc.). No secrets exposed."""
    err_lower = err_msg.lower()
    is_auth = "401" in err_msg or "api key" in err_lower or "revoked" in err_lower
    is_conn = (
        "connection" in err_lower or "connect" in err_lower or "refused" in err_lower
        or "timeout" in err_lower or "unreachable" in err_lower or "network" in err_lower
        or "connectionerror" in err_lower or "connection reset" in err_lower
    )
    if not is_auth and not is_conn:
        return err_msg
    try:
        from urllib.parse import urlparse

        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_api_key,
        )
        from app.core.config import app_config

        key = get_comms_compass_api_key() or app_config.enterprisegpt_api_key
        endpoint = app_config.enterprisegpt_endpoint
        host = "unknown"
        if endpoint:
            host = urlparse(endpoint).netloc or (endpoint.split("/")[2] if "/" in endpoint else endpoint)
        lines = [err_msg, "", f"Diagnostics: endpoint host={host}, api_key configured={bool(key)}"]
        if is_conn:
            lines.append("")
            lines.append(
                "Connection error: prod (example.net) may not be reachable from local dev. "
                "Try staging in dev.ini: ENTERPRISEGPT_ENDPOINT=https://public-api.enterprisegpt.managed.catwalk-k8s.stg-example.com, "
                "ENTERPRISEGPT_PRIVATE_ENDPOINT=https://private-api.enterprisegpt.managed.catwalk-k8s.stg-example.com. "
                "Or connect to VPN if prod requires internal access."
            )
        if is_auth:
            lines.append("")
            lines.append(
                "Auth: Configure ENTERPRISEGPT_API_KEY in secret.ini. "
                "Keys are environment-specific: prod key works with example.net, staging with stg-example.com."
            )
        return "\n".join(lines)
    except Exception:
        return err_msg


class CommsCompassService:
    """Service class to handle Comms Compass operations using MCP Hubble."""

    @staticmethod
    async def get_hubble_token(session_id: str | None) -> str | None:
        """Get Hubble authentication token for MCP access."""
        try:
            from app.agents.services.mcp_auth_service import MCPAuthService

            return await MCPAuthService.get_hubble_token(session_id)
        except Exception as e:
            logger.error("⚡ [Marketing AI - Energon] Failed to get Hubble token: %s", e)
            return None


async def execute_presto_query_via_hubble(
    query: str, session_id: str, limit: int = DataAgentConfig.PRESTO_ROW_LIMIT
) -> dict[str, Any]:
    """
    Execute Presto query via MCP Hubble run_presto_query (OAuth session only).
    Same pattern as FunnelyticsService.execute_presto_query.
    """
    from app.agents.services.mcp_connection_service import MCPConnectionService
    from app.core.config import app_config

    hubble_token = await CommsCompassService.get_hubble_token(session_id)
    if not hubble_token:
        return {"success": False, "message": "Unable to authenticate with Hubble service"}

    if not app_config.mcp_hubble_url:
        return {"success": False, "message": "MCP Hubble URL not configured"}

    server_config = {
        "url": f"{app_config.mcp_hubble_url}/mcp/",
        "transport": "streamable_http",
        "headers": {"Authorization": f"Bearer {hubble_token}"},
    }

    try:
        client, tools = await MCPConnectionService.try_connect_to_mcp_server(
            "hubble", server_config
        )
        if not client:
            return {"success": False, "message": "Unable to connect to Hubble MCP service"}

        presto_tool = None
        for tool in tools:
            if hasattr(tool, "name") and tool.name == "run_presto_query":
                presto_tool = tool
                break

        if not presto_tool:
            await MCPConnectionService.close_mcp_clients([client])
            return {"success": False, "message": "run_presto_query tool not available"}

        result = await asyncio.wait_for(
            presto_tool.ainvoke({"query": query, "limit": limit}),
            timeout=DataAgentConfig.PRESTO_QUERY_TIMEOUT,
        )
        await MCPConnectionService.close_mcp_clients([client])

        if isinstance(result, str) and (
            result.startswith("Error executing query:")
            or "does not exist" in result
            or "TABLE_NOT_FOUND" in result
        ):
            return {
                "success": False,
                "message": "Query failed",
                "details": result,
            }

        return {"success": True, "result": result}
    except asyncio.TimeoutError:
        return {"success": False, "message": "Query timed out"}
    except Exception as e:
        msg = str(e)
        return {"success": False, "message": msg, "details": msg}


def _parse_mcp_result_to_rows(result: Any) -> list:
    """Parse MCP Hubble markdown/JSON result to list of dicts."""
    if not result:
        return []
    if isinstance(result, list) and result and isinstance(result[0], dict):
        return result
    if isinstance(result, str):
        if "Error executing query:" in result or "does not exist" in result:
            return []
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                return parsed
            if isinstance(parsed, dict) and "data" in parsed:
                return parsed["data"]
        except json.JSONDecodeError:
            pass
        if result.strip().startswith("|") and "| --- |" in result:
            lines = [l.strip() for l in result.strip().split("\n") if l.strip()]
            if len(lines) >= 3:
                headers = [c.strip() for c in lines[0][1:-1].split("|")]
                rows = []
                for line in lines[2:]:
                    vals = [v.strip() for v in line[1:-1].split("|")]
                    if len(vals) == len(headers):
                        row = {}
                        for h, v in zip(headers, vals):
                            try:
                                row[h] = int(v)
                            except ValueError:
                                try:
                                    row[h] = float(v)
                                except ValueError:
                                    row[h] = v
                        rows.append(row)
                return rows
    return []


async def execute_presto_query_for_data(
    query: str, session_id: str | None, limit: int = DataAgentConfig.PRESTO_ROW_LIMIT
) -> "pd.DataFrame":
    """
    Execute Presto via Hubble (OAuth session only). Returns DataFrame.
    Guardrail: returns empty DataFrame on no session or failure (avoids crashing UI).
    """
    import pandas as pd

    if not session_id:
        return pd.DataFrame()

    result = await execute_presto_query_via_hubble(
        query.strip().removesuffix(";"), session_id, limit=limit
    )
    if not result.get("success"):
        logger.warning("⚡ [Marketing AI - Energon] Presto query failed: %s", result.get("message", "unknown"))
        return pd.DataFrame()

    raw = result.get("result")
    rows = _parse_mcp_result_to_rows(raw)
    return pd.DataFrame(rows)


async def _fetch_label_definitions(session_id: str | None) -> dict[str, dict[str, str]]:
    """
    Fetch primary tone and value proposition label definitions from Presto.
    Returns {label_type: {label: description}} or {} on failure/no session.
    Uses COALESCE(updatedat, createdat) to pick the latest definition per label.
    """
    if not session_id:
        return {}
    _query = """
    SELECT labels, label_descriptions
    FROM (
        SELECT labels, label_descriptions,
               ROW_NUMBER() OVER (
                   PARTITION BY labels
                   ORDER BY COALESCE(updatedat, createdat) DESC
               ) AS rn
        FROM {table}
    ) WHERE rn = 1
    """
    try:
        import asyncio
        tone_df, value_df = await asyncio.gather(
            execute_presto_query_for_data(
                _query.format(table="stone_monkey.content360_primary_tone"), session_id
            ),
            execute_presto_query_for_data(
                _query.format(table="stone_monkey.content360_value_proposition"), session_id
            ),
        )
        result = {
            "primary_tone": dict(zip(tone_df["labels"], tone_df["label_descriptions"])) if not tone_df.empty else {},
            "value_proposition": dict(zip(value_df["labels"], value_df["label_descriptions"])) if not value_df.empty else {},
        }
        logger.info(
            "⚡ [Marketing AI - Energon] [Comms Compass] label definitions loaded from Presto: primary_tone=%d labels, value_proposition=%d labels",
            len(result["primary_tone"]),
            len(result["value_proposition"]),
        )
        return result
    except Exception:
        logger.warning("⚡ [Marketing AI - Energon] Failed to fetch label definitions from Presto; falling back to markdown files")
        return {}


async def _fetch_product_offerings_from_presto(session_id: str | None) -> dict[str, Any]:
    """
    Fetch product offering mapping from Presto via Hubble (commstf.grab_product_offering_mapping).
    Returns {} when no session or on failure.
    """
    if not session_id:
        return {}
    try:
        query = """
        SELECT DISTINCT
              dc.country_name
            , CASE WHEN vertical IN ('transport', 'transport4w', 'transport2w') THEN 'Transport'
                    WHEN vertical = 'food' THEN 'Food'
                    WHEN vertical = 'express' THEN 'Express'
                    WHEN vertical = 'mart' THEN 'Mart'
                    WHEN vertical = 'omnicommerce' THEN 'Omnicommerce'
                    WHEN vertical = 'brand' THEN 'Brand'
                    WHEN vertical = 'finance' THEN 'Finance'
                    WHEN vertical = 'grabUnlimited' THEN 'ServiceUnlimited'
                    WHEN vertical = 'digitalGoods' THEN 'Digital Goods'
                    WHEN vertical = 'oneEnterprise' THEN 'OneEnterprise'
                    WHEN vertical = 'challenges' THEN 'Challenges'
                    WHEN vertical = 'payment' THEN 'Payment'
                    WHEN vertical = 'subscription' THEN 'Subscription'
                    WHEN vertical = 'rewards' THEN 'Rewards'
                    WHEN vertical = 'gfb' THEN 'GFB'
                    END AS vertical
            , cvp_display_name
        FROM commstf.grab_product_offering_mapping po
        LEFT JOIN ocd_adw.d_country dc ON po.country_id = dc.country_id
        ORDER BY 1, 2, 3
        """
        df = await execute_presto_query_for_data(query, session_id)
        if df is None or df.empty:
            return {}
        mapping: dict[str, Any] = {}
        cols = list(df.columns)
        for _, row in df.iterrows():
            country = row["country_name"] if "country_name" in cols else None
            vertical = row["vertical"] if "vertical" in cols else None
            product_offering = row["cvp_display_name"] if "cvp_display_name" in cols else None
            if not country or not vertical or not product_offering:
                continue
            if country not in mapping:
                mapping[country] = {}
            if vertical not in mapping[country]:
                mapping[country][vertical] = {"Product Offerings": []}
            if product_offering not in mapping[country][vertical]["Product Offerings"]:
                mapping[country][vertical]["Product Offerings"].append(product_offering)
        return mapping
    except Exception as e:
        logger.warning("⚡ [Marketing AI - Energon] Failed to fetch product offerings from Presto: %s", e)
        return {}


def _get_product_offerings_fallback() -> dict[str, Any]:
    return {
        "Indonesia": {
            "Digital Goods": {"Product Offerings": ["Billpay", "Game Voucher", "Pulsa & Paket Data", "Token Listrik"]},
            "Express": {"Product Offerings": ["EnterpriseExpress Car", "EnterpriseExpress Instant", "EnterpriseExpress Instant Hemat", "EnterpriseExpress Same Day", "EnterpriseJastip", "EnterpriseShop", "Klub Juragan EnterpriseExpress (Boss Club)", "Ongkir Unlimited Subscription"]},
            "Finance": {"Product Offerings": ["OVO Cashless Payment", "OVO PayLater"]},
            "Food": {"Product Offerings": ["Enterprise Dine Out Deals", "ServiceFood Group Order", "ServiceFood Saver Delivery", "LaaS"]},
            "ServiceUnlimited": {"Product Offerings": ["ServiceUnlimited"]},
            "Mart": {"Product Offerings": ["EnterpriseMart"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["Enterprise Advance Booking", "Enterprise Multi-Stop Rides", "Enterprise Priority Booking", "ServiceBike XL", "ServiceBike or PremiumRide Hemat", "PremiumRide Plus or PremiumRide XL", "ServiceNow"]},
        },
        "Malaysia": {
            "Brand": {"Product Offerings": ["EnterpriseForGood"]},
            "Finance": {"Product Offerings": ["DAX Cash Financing-i (CFi)", "DAX Personal Accident Plus (PA+)", "Enterprise PayLater", "PLOA", "Shop Now Pay Later (SNPL)"]},
            "Food": {"Product Offerings": ["Enterprise Signatures", "ServiceFood 5-Star", "ServiceFood For One", "ServiceFood Group Order", "ServiceFood Hungry Deals", "ServiceFood Saver Delivery", "ServiceFood Saver Meals 9.90"]},
            "ServiceUnlimited": {"Product Offerings": ["ServiceUnlimited"]},
            "Mart": {"Product Offerings": ["EnterpriseMart"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["Enterprise Advance Booking", "Enterprise For Family", "PremiumRide Saver"]},
        },
        "Philippines": {
            "Food": {"Product Offerings": ["Enterprise Signatures", "ServiceFood Group Order", "ServiceFood Indie Eats", "ServiceFood Saver Delivery"]},
            "Mart": {"Product Offerings": ["EnterpriseMart"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["Enterprise Advance Booking", "Enterprise RideSaver", "PremiumRide Group Rides", "PremiumRide Saver", "ServiceShare", "ServiceUnlimited"]},
        },
        "Singapore": {
            "Brand": {"Product Offerings": ["Humans of Enterprise"]},
            "Finance": {"Product Offerings": ["DAX Partner Cash Advance", "DAX Shop Now Pay Later", "Double Digit Days", "PayLater by Enterprise", "Travel Cover"]},
            "Food": {"Product Offerings": ["Dine out discounts", "Dine out vouchers", "Enterprise Dine Out Deals", "Enterprise Signatures", "ServiceFood 5-Star", "ServiceFood Group Order", "ServiceFood Saver Delivery", "ServiceFood Tea Time", "ServiceUnlimited"]},
            "Mart": {"Product Offerings": ["EnterpriseMart Grocer", "EnterpriseMart Key Categories", "ServiceUnlimited Free Delivery"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["Enterprise Advance Booking", "Enterprise Family Account", "PremiumRide Premium", "ServiceShare"]},
        },
        "Thailand": {
            "Express": {"Product Offerings": ["EnterpriseExpress", "EnterpriseExpress Sellers Club"]},
            "Finance": {"Product Offerings": ["EnterprisePay Wallet"]},
            "Food": {"Product Offerings": ["Enterprise Thumbs Up", "ServiceFood Group Order", "ServiceFood Habitual Hot Deals", "ServiceFood Saver Delivery"]},
            "ServiceUnlimited": {"Product Offerings": ["ServiceUnlimited"]},
            "Mart": {"Product Offerings": ["EnterpriseMart"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["ServiceBike Saver", "PremiumRide Saver", "Reliability"]},
        },
        "Vietnam": {
            "Brand": {"Product Offerings": ["EnterpriseExpress"]},
            "Express": {"Product Offerings": ["Boss Club"]},
            "Food": {"Product Offerings": ["ServiceFood Group Order", "ServiceFood Priority Delivery", "ServiceFood Saver Delivery"]},
            "ServiceUnlimited": {"Product Offerings": ["ServiceUnlimited"]},
            "Mart": {"Product Offerings": ["EnterpriseMart"]},
            "Omnicommerce": {"Product Offerings": ["Enterprise Dine Out Deals", "LaaS"]},
            "Transport": {"Product Offerings": ["Enterprise Multi-Stop Rides", "Enterprise Schedule Ride", "ServiceBike Plus", "ServiceBike Standard", "ServiceBike Tiết Kiệm", "PremiumRide Plus", "PremiumRide Standard", "PremiumRide Tiết Kiệm"]},
        },
    }


def _resolve_product_offering_for_db(
    display_name: str, country: str, vertical: str
) -> str:
    """
    Resolve display name to system name for commstf DB queries.
    commstf.campaign_product_offering uses system names (e.g. grabFood5Star), not display names.
    Returns system name if found, else display_name (fallback).
    """
    try:
        from app.apps.non_chat.comms_compass.content_generation.config import (
            PRODUCT_OFFERINGS_MAPPING_PATH,
        )

        mapping_path = Path(PRODUCT_OFFERINGS_MAPPING_PATH)
        with open(mapping_path, encoding="utf-8") as f:
            data = json.load(f)
        logger.info(
            "⚡ [Marketing AI - Energon] Read product offerings mapping for DB resolution file=%s path=%s",
            mapping_path.name,
            mapping_path,
        )
        raw = data.get("mappings", data)
        v_data = raw.get(country, {}).get(vertical, {})
        if isinstance(v_data, dict) and display_name in v_data:
            sys = v_data[display_name].get("systemName") if isinstance(v_data[display_name], dict) else None
            if sys:
                logger.info(
                    "⚡ [Marketing AI - Energon] Resolved campaign_product_offering from mapping: display_name=%r -> systemName=%r "
                    "(country=%r vertical=%r)",
                    display_name,
                    sys,
                    country,
                    vertical,
                )
                return sys
        logger.debug(
            "⚡ [Marketing AI - Energon] No systemName in mapping for display_name=%r country=%r vertical=%r; using display as DB value",
            display_name,
            country,
            vertical,
        )
    except FileNotFoundError:
        logger.warning(
            "⚡ [Marketing AI - Energon] Cannot read product_offerings_mapping_20260225.json (file missing); "
            "using display name for campaign_product_offering resolution. path=%s",
            PRODUCT_OFFERINGS_MAPPING_PATH,
        )
    except Exception as e:
        logger.debug("⚡ [Marketing AI - Energon] Could not resolve product offering system name: %s", e)
    return display_name


@router.post("/test-gpt")
async def test_gpt_api(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> dict[str, Any]:
    """
    Test EnterpriseGPT/LLM API connectivity. Uses same client as content generation (public endpoint, gpt-4o).
    """
    username, _ = user_info
    logger.info("⚡ [Marketing AI - Energon] GPT API test request from user: %s", username)
    try:
        from app.apps.non_chat.comms_compass.content_generation.llm_client import (
            get_comms_compass_llm,
        )

        llm = get_comms_compass_llm(temperature=0, max_tokens=10, timeout=30)
        response = llm.invoke([{"role": "user", "content": "Reply with exactly: OK"}])
        content = getattr(response, "content", "")
        if isinstance(content, list) and content:
            text = "".join(c.get("text", str(c)) for c in content if isinstance(c, dict)) or str(content)
        else:
            text = str(content) if content else ""
        if "OK" in text or "ok" in text.lower():
            return {"success": True, "message": "EnterpriseGPT API connected successfully"}
        return {"success": True, "message": f"API responded: {text[:80]}"}
    except Exception as e:
        err_msg = str(e)
        logger.warning("⚡ [Marketing AI - Energon] GPT API test failed: %s", err_msg)
        expanded = _expand_llm_error(err_msg)
        return {"success": False, "error": expanded}



ALLOWED_COUNTRIES = frozenset({"Singapore", "Malaysia", "Philippines", "Thailand", "Indonesia", "Vietnam"})

# Rows must match Presto / mapping display strings exactly (country_name, vertical, cvp_display_name).
_SIGNED_OFF_UI_PRODUCT_OFFERINGS: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("Indonesia", "Digital Goods", "Token Listrik"),
        ("Indonesia", "Food", "Enterprise Dine Out Deals"),
        ("Indonesia", "Mart", "EnterpriseMart"),
        ("Indonesia", "Transport", "Enterprise Advance Booking"),
        ("Malaysia", "Food", "Enterprise Signatures"),
        ("Malaysia", "Food", "ServiceFood 5-Star"),
        ("Malaysia", "Food", "ServiceFood Group Order"),
        ("Malaysia", "Omnicommerce", "Enterprise Dine Out Deals"),
        ("Philippines", "Food", "ServiceFood Saver Delivery"),
        ("Philippines", "Mart", "EnterpriseMart"),
        ("Philippines", "Transport", "Enterprise Advance Booking"),
        ("Philippines", "Transport", "PremiumRide Saver"),
        ("Singapore", "Food", "ServiceFood 5-Star"),
        ("Singapore", "Food", "ServiceFood Group Order"),
        ("Singapore", "Food", "ServiceFood Saver Delivery"),
        ("Singapore", "Food", "ServiceUnlimited"),
        ("Singapore", "Mart", "EnterpriseMart Grocer"),
        ("Singapore", "Omnicommerce", "Enterprise Dine Out Deals"),
        ("Singapore", "Transport", "Enterprise Advance Booking"),
        ("Singapore", "Transport", "Enterprise Family Account"),
        ("Singapore", "Transport", "PremiumRide Premium"),
        ("Thailand", "Food", "ServiceFood Habitual Hot Deals"),
        ("Thailand", "ServiceUnlimited", "ServiceUnlimited"),
        ("Thailand", "Transport", "ServiceBike Saver"),
        ("Thailand", "Transport", "PremiumRide Saver"),
        ("Vietnam", "ServiceUnlimited", "ServiceUnlimited"),
        ("Vietnam", "Mart", "EnterpriseMart"),
        ("Vietnam", "Transport", "PremiumRide Standard"),
    }
)


def _filter_mapping_to_signed_off_ui_allowlist(mapping: dict[str, Any]) -> dict[str, Any]:
    """Keep only Product Offerings that appear in _SIGNED_OFF_UI_PRODUCT_OFFERINGS for that country/vertical."""
    result: dict[str, Any] = {}
    for country, verticals_data in mapping.items():
        out_verticals: dict[str, Any] = {}
        for vertical, block in verticals_data.items():
            if not isinstance(block, dict):
                continue
            offerings = block.get("Product Offerings")
            if not isinstance(offerings, list):
                continue
            kept = [
                p
                for p in offerings
                if isinstance(p, str) and (country, vertical, p) in _SIGNED_OFF_UI_PRODUCT_OFFERINGS
            ]
            if kept:
                out_verticals[vertical] = {"Product Offerings": kept}
        if out_verticals:
            result[country] = out_verticals
    return result


def _merge_signed_off_ui_products_into_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    """
    Ensure every signed-off (country, vertical, product) appears in the mapping.

    Presto may omit rows (e.g. unmapped vertical -> NULL in CASE, or different cvp_display_name),
    which would drop approved products from the UI after _filter_mapping_to_signed_off_ui_allowlist.
    """
    for country, vertical, product in _SIGNED_OFF_UI_PRODUCT_OFFERINGS:
        if country not in ALLOWED_COUNTRIES:
            continue
        if country not in mapping:
            mapping[country] = {}
        if vertical not in mapping[country]:
            mapping[country][vertical] = {"Product Offerings": []}
        block = mapping[country][vertical]
        if not isinstance(block, dict):
            mapping[country][vertical] = {"Product Offerings": []}
            block = mapping[country][vertical]
        offerings = block.get("Product Offerings")
        if not isinstance(offerings, list):
            offerings = []
            block["Product Offerings"] = offerings
        if product not in offerings:
            offerings.append(product)
    return mapping


def _filter_mapping_to_allowed_countries(mapping: dict[str, Any]) -> dict[str, Any]:
    """Restrict mapping to allowed countries only."""
    return {k: v for k, v in mapping.items() if k in ALLOWED_COUNTRIES}


_PRODUCT_OFFERINGS_CACHE_PREFIX = "comms_compass:product_offerings:"
_PRODUCT_OFFERINGS_CACHE_TTL = 3600


def _get_product_offerings_from_cache(cache_key: str) -> dict[str, Any] | None:
    """Load product offerings config from Redis. Returns None on miss."""
    try:
        from app.utils.session_manager import _get_redis_client

        client = _get_redis_client()
        if not client:
            return None
        raw = client.get(f"{_PRODUCT_OFFERINGS_CACHE_PREFIX}{cache_key}")
        if not raw:
            return None
        return json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
    except Exception as e:
        logger.debug("⚡ [Marketing AI - Energon] Product offerings cache read failed: %s", e)
        return None


def _save_product_offerings_to_cache(cache_key: str, payload: dict[str, Any]) -> bool:
    """Save product offerings config to Redis. Returns True on success."""
    try:
        from app.utils.session_manager import _get_redis_client

        client = _get_redis_client()
        if not client:
            return False
        key = f"{_PRODUCT_OFFERINGS_CACHE_PREFIX}{cache_key}"
        client.setex(
            key,
            _PRODUCT_OFFERINGS_CACHE_TTL,
            json.dumps(payload, ensure_ascii=False),
        )
        return True
    except Exception as e:
        logger.debug("⚡ [Marketing AI - Energon] Product offerings cache write failed: %s", e)
        return False


def _clear_product_offerings_cache() -> int:
    """Delete all product offerings cache keys from Redis. Returns count of keys deleted."""
    try:
        from app.utils.session_manager import _get_redis_client

        client = _get_redis_client()
        if not client:
            return 0
        pattern = f"{_PRODUCT_OFFERINGS_CACHE_PREFIX}*"
        deleted = 0
        cursor = 0
        while True:
            cursor, keys = client.scan(cursor, match=pattern, count=100)
            for key in keys:
                k = key.decode("utf-8") if isinstance(key, bytes) else key
                client.delete(k)
                deleted += 1
            if cursor == 0:
                break
        return deleted
    except Exception as e:
        logger.debug("⚡ [Marketing AI - Energon] Product offerings cache clear failed: %s", e)
        return 0


@router.post("/config/clear-cache")
async def clear_product_offerings_cache() -> dict[str, Any]:
    """
    Clear product offerings cache from Redis. Use after updating hardcoded fallback
    so the next /config request fetches fresh data. No restart required.
    """
    deleted = _clear_product_offerings_cache()
    logger.info("⚡ [Marketing AI - Energon] Cleared %d product offerings cache entries", deleted)
    return {"success": True, "cleared": deleted}


@router.get("/config")
async def get_comms_compass_config(request: Request) -> dict[str, Any]:
    """
    Get Comms Compass config: country/vertical/product offering mapping for cascading dropdowns.

    Cached per session in Redis (1h TTL). First load: Presto via Hubble (when logged in),
    then hardcoded fallback. Subsequent loads return from cache instantly.

    Countries limited to Indonesia, Malaysia, Philippines, Singapore, Thailand, Vietnam (excludes Cambodia, Myanmar).
    Product lists are restricted to signed-off (country, vertical, display name) triples; missing
    signed-off rows are merged in so the UI always shows approved products even when Presto omits them.

    Returns structure: { available_countries: [...], mapping: { country: { vertical: { "Product Offerings": [...] } } } }
    """
    session_id = request.cookies.get("auth-session") if request else None
    cache_key = session_id or "anon"

    cached = _get_product_offerings_from_cache(cache_key)
    if cached:
        logger.debug("⚡ [Marketing AI - Energon] Product offering mapping from cache")
        return cached

    mapping = await _fetch_product_offerings_from_presto(session_id)
    if mapping:
        mapping = _filter_mapping_to_allowed_countries(mapping)
        mapping = _filter_mapping_to_signed_off_ui_allowlist(mapping)
        mapping = _merge_signed_off_ui_products_into_mapping(mapping)
        logger.info("⚡ [Marketing AI - Energon] Loaded product offering mapping from Presto: %d countries", len(mapping))
        payload = {
            "available_countries": sorted(mapping.keys()),
            "mapping": mapping,
        }
        _save_product_offerings_to_cache(cache_key, payload)
        return payload

    mapping = _get_product_offerings_fallback()
    mapping = _filter_mapping_to_allowed_countries(mapping)
    mapping = _filter_mapping_to_signed_off_ui_allowlist(mapping)
    mapping = _merge_signed_off_ui_products_into_mapping(mapping)
    logger.info("⚡ [Marketing AI - Energon] Using hardcoded product offering fallback")
    payload = {
        "available_countries": sorted(mapping.keys()),
        "mapping": mapping,
    }
    _save_product_offerings_to_cache(cache_key, payload)
    return payload


class GenerateContentRequest(BaseModel):
    """Request model for content generation. Accepts snake_case from frontend."""

    model_config = ConfigDict(populate_by_name=True)

    mode: str = Field(default="manual", description="Generation mode: 'manual' or 'performance_based'")
    country: str = Field(..., description="Country name (e.g., 'Singapore', 'Thailand')")
    vertical: str = Field(..., description="Vertical name (e.g., 'Food', 'Ride-hailing')")
    product_offering: str = Field(..., description="Product name (e.g., 'ServiceFood', 'PremiumRide')")
    campaign_objective: str = Field(..., description="Campaign objective")
    additional_context: str = Field(..., description="Additional context about the campaign")

    value_proposition: str | None = Field(None, description="Value proposition (required for manual mode)")
    primary_tone: str | None = Field(None, description="Primary tone (required for manual mode)")
    user_segment_type: str = Field(default="All Users", description="Target user segment")
    num_variants: int = Field(default=ContentGeneratorConfig.NUM_VARIANTS, description="Number of variants to generate (0-10)")
    contains_promo: bool = Field(default=False, description="Whether content includes promotion")
    promo_type: str | None = Field(None, description="Type of promotion (required if containsPromo is True)")
    promo_mechanics: str | None = Field(None, description="Detailed promo mechanics/instructions")

    selected_recommendations: list[dict[str, Any]] | None = Field(
        None, description="List of recommendations (required for performance_based mode)"
    )

    insights: dict[str, Any] | None = Field(None, description="Historical performance insights")


class VariantResponse(BaseModel):
    """Single variant response model."""

    push_title: str
    push_message: str
    explanation: str
    recommendation: dict[str, Any] | None = None


class GenerateContentResponse(BaseModel):
    """Response model for content generation."""

    success: bool
    variants: list[VariantResponse]
    metadata: dict[str, Any]
    error: str | None = None


@router.post("/generate", response_model=GenerateContentResponse)
async def generate_content(
    request: GenerateContentRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> GenerateContentResponse:
    """
    Generate push notification content variants using Comms Compass.

    Supports two modes:
    1. "performance_based": Generate content based on historical performance recommendations
    2. "manual": Generate content from manually specified labels

    Required fields (both modes):
    - country: Country name (e.g., "Singapore", "Thailand")
    - vertical: Vertical name (e.g., "Food", "Ride-hailing")
    - productOffering: Product name (e.g., "ServiceFood", "PremiumRide")
    - campaignObjective: Campaign objective (free text)
    - additionalContext: Free text describing the campaign/context

    For "performance_based" mode:
    - selectedRecommendations: List of recommendation objects (max 3), each with:
      - valueProposition, primaryTone, promoType, userSegmentType, numVariants (0-5)

    For "manual" mode:
    - valueProposition: Value proposition to emphasize (required)
    - primaryTone: Tone for the content (required)
    - userSegmentType: Target user segment (required)
    - numVariants: Total variants to generate (0-10)
    - containsPromo: Whether content includes promotion (optional)
    - promoType: Type of promotion (required if containsPromo is True)
    - promoMechanics: Optional detailed promo mechanics/instructions
    """
    username, groups = user_info
    logger.info("⚡ [Marketing AI - Energon] content generation request: user=%s mode=%s", username, request.mode)
    print(f"[Comms Compass] generate request: user={username} mode={request.mode} country={request.country} vertical={request.vertical} product={request.product_offering}", flush=True)
    print(f"[Comms Compass] selected_recommendations count: {len(request.selected_recommendations or [])}", flush=True)

    session_id = http_request.cookies.get("auth-session")
    label_definitions = await _fetch_label_definitions(session_id)

    try:
        processor = CommsCompassProcessor()

        if request.mode == "performance_based":
            if not request.selected_recommendations or len(request.selected_recommendations) == 0:
                raise HTTPException(
                    status_code=400, detail="selected_recommendations is required for performance_based mode"
                )

            if len(request.selected_recommendations) > 3:
                raise HTTPException(status_code=400, detail="Maximum 3 recommendations allowed")

            all_variants = []
            errors: list[str] = []
            for rec in request.selected_recommendations:
                result = await processor.generate_content(
                    country=request.country,
                    vertical=request.vertical,
                    product_offering=request.product_offering,
                    additional_context=request.additional_context,
                    campaign_objective=request.campaign_objective,
                    value_proposition=rec.get("valueProposition") or rec.get("value_proposition"),
                    primary_tone=rec.get("primaryTone") or rec.get("primary_tone"),
                    user_segment_type=rec.get("userSegmentType") or rec.get("user_segment_type", "All Users"),
                    num_variants=rec.get("numVariants") or rec.get("num_variants", ContentGeneratorConfig.NUM_VARIANTS),
                    contains_promo=(rec.get("promoType") or rec.get("promo_type", "no_promo")) != "no_promo",
                    promo_type=rec.get("promoType") or rec.get("promo_type", ""),
                    promo_mechanics=request.promo_mechanics,
                    insights=request.insights,
                    label_definitions=label_definitions,
                )

                if result["success"]:
                    n = len(result.get("variants", []))
                    print(f"[Comms Compass] rec generated {n} variants", flush=True)
                    for variant in result.get("variants", []):
                        variant["recommendation"] = {
                            "value_proposition": rec.get("valueProposition"),
                            "primary_tone": rec.get("primaryTone"),
                            "promo_type": rec.get("promoType"),
                            "user_segment_type": rec.get("userSegmentType", "All Users"),
                            "num_variants": rec.get("numVariants", ContentGeneratorConfig.NUM_VARIANTS),
                            "open_rate": rec.get("openRate") or rec.get("open_rate"),
                            "sent_count": rec.get("sentCount") or rec.get("sent_count"),
                        }
                    all_variants.extend(result.get("variants", []))
                else:
                    err = result.get("error", "Unknown error")
                    errors.append(err)
                    print(f"[Comms Compass] rec failed: {err}", flush=True)

            await processor.cleanup()

            print(f"[Comms Compass] generate done: performance_based, variants={len(all_variants)}, errors={len(errors)}", flush=True)
            if not all_variants:
                err_msg = "Content generation failed: " + "; ".join(errors[:3]) if errors else "No content variants were generated. Check LLM config (anthropic_model, API keys) and server logs for details."
                return GenerateContentResponse(
                    success=False,
                    variants=[],
                    metadata={"errors": errors} if errors else {},
                    error=_expand_llm_error(err_msg),
                )
            return GenerateContentResponse(
                success=True,
                variants=[VariantResponse(**v) for v in all_variants],
                metadata={
                    "mode": "performance_based",
                    "num_recommendations": len(request.selected_recommendations),
                    "num_variants_generated": len(all_variants),
                },
            )

        if not request.value_proposition or not request.primary_tone:
            raise HTTPException(
                status_code=400, detail="value_proposition and primary_tone are required for manual mode"
            )

        result = await processor.generate_content(
            country=request.country,
            vertical=request.vertical,
            product_offering=request.product_offering,
            additional_context=request.additional_context,
            campaign_objective=request.campaign_objective,
            value_proposition=request.value_proposition,
            primary_tone=request.primary_tone,
            user_segment_type=request.user_segment_type,
            num_variants=request.num_variants,
            contains_promo=request.contains_promo,
            promo_type=request.promo_type or "",
            promo_mechanics=request.promo_mechanics,
            insights=request.insights,
            label_definitions=label_definitions,
        )

        await processor.cleanup()

        if result["success"]:
            result["metadata"]["mode"] = "manual"
            return GenerateContentResponse(
                success=True,
                variants=[VariantResponse(**v) for v in result.get("variants", [])],
                metadata=result.get("metadata", {}),
            )
        err = result.get("error", "Content generation failed")
        return GenerateContentResponse(
            success=False,
            variants=[],
            metadata={},
            error=_expand_llm_error(err),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("⚡ [Marketing AI - Energon] Content generation failed")
        return GenerateContentResponse(
            success=False,
            variants=[],
            metadata={},
            error=_expand_llm_error(f"Content generation failed: {e!s}"),
        )


class RecommendationRequest(BaseModel):
    """Request model for recommendations."""

    country: str = Field(..., description="Country name")
    vertical: str = Field(..., description="Vertical name")
    product_offering: str = Field(..., description="Product offering name")
    campaign_objective: str = Field(..., description="Campaign objective")
    promo_mechanics: str | None = Field(None, description="Promo mechanics")
    additional_context: str = Field(..., description="Additional context")


class RecommendationResponse(BaseModel):
    """Single recommendation response model."""

    id: str
    value_proposition: str
    primary_tone: str
    secondary_tone: str | None = None
    urgency: str | None = None
    emoji: str | None = None
    performance_score: float | None = None
    user_segment_type: str = "All Users"
    promo_type: str | None = None
    num_variants: int = ContentGeneratorConfig.NUM_VARIANTS


@router.post("/recommendations")
async def get_recommendations(
    recommendation_request: RecommendationRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> dict[str, Any]:
    """
    Get performance-based recommendations for content generation.

    Queries commstf data via MCP Hubble run_presto_query (user's Hubble token).
    Returns quadrant analysis results (Continue + Boost recommendations, plus insights).
    """
    username, groups = user_info
    print(f"[Comms Compass] Recommendations request: user={username} country={recommendation_request.country} vertical={recommendation_request.vertical} product={recommendation_request.product_offering}", flush=True)

    session_id = http_request.cookies.get("auth-session")
    logger.info("⚡ [Marketing AI - Energon] Recommendations session_id present: %s", session_id is not None)

    try:
        from app.apps.non_chat.comms_compass.recommendation import RecommendationService

        product_offering_for_db = _resolve_product_offering_for_db(
            recommendation_request.product_offering,
            recommendation_request.country,
            recommendation_request.vertical,
        )
        print(f"[Comms Compass] product_offering: {recommendation_request.product_offering!r} -> db={product_offering_for_db!r}", flush=True)
        service = RecommendationService()
        result = await service.get_recommendations(
            session_id=session_id,
            country=recommendation_request.country,
            vertical=recommendation_request.vertical,
            product_offering=product_offering_for_db,
        )

        if not result["success"]:
            logger.warning("⚡ [Marketing AI - Energon] Recommendations failed: %s", result.get("error"))
            return {
                "success": False,
                "recommendations": [],
                "metadata": {"country": recommendation_request.country, "vertical": recommendation_request.vertical, "product_offering": recommendation_request.product_offering},
                "error": result.get("error", "Failed to fetch recommendations"),
            }

        recommendations = []
        for i, rec in enumerate(result.get("recommendations", [])[:20]):
            open_rate = rec.get("open_rate")
            recommendations.append({
                "id": f"rec_{i + 1}",
                "value_proposition": rec.get("value_proposition", ""),
                "primary_tone": rec.get("primary_tone", ""),
                "secondary_tone": None,
                "urgency": None,
                "emoji": None,
                "performance_score": round(open_rate * 100, 1) if open_rate is not None else None,
                "open_rate": open_rate,
                "sent_count": rec.get("sent_count", 0),
                "opened_count": rec.get("opened_count", 0),
                "user_segment_type": rec.get("user_segment_type", "All Users"),
                "promo_type": rec.get("promo_type", "no_promo"),
                "num_variants": ContentGeneratorConfig.NUM_VARIANTS,
            })

        logger.info("⚡ [Marketing AI - Energon] Recommendations success: %d items", len(recommendations))
        response = {
            "success": True,
            "recommendations": recommendations,
            "insights": result.get("insights", {}),
            "metadata": {
                "country": recommendation_request.country,
                "vertical": recommendation_request.vertical,
                "product_offering": recommendation_request.product_offering,
            },
        }
        if len(recommendations) == 0:
            response["message"] = (
                "No recommendations found for this combination. "
                "Try different country, vertical, or product offering, or ensure Hubble is connected and has access to commstf data."
            )
        return response
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("⚡ [Marketing AI - Energon] Recommendations failed: %s", e)
        return {
            "success": False,
            "recommendations": [],
            "metadata": {"country": recommendation_request.country, "vertical": recommendation_request.vertical, "product_offering": recommendation_request.product_offering},
            "error": str(e),
        }


class ReportRequest(BaseModel):
    """Request model for Comms Report generation."""

    country: str = Field(..., description="Country name")
    vertical: str = Field(..., description="Vertical name")
    product_offering: str = Field(..., description="Product offering name")
    analysis_start_date: str | None = Field(None, description="Analysis start date (YYYY-MM-DD)")
    analysis_end_date: str | None = Field(None, description="Analysis end date (YYYY-MM-DD)")
    energon_report_id: str | None = Field(None, description="Pre-generated report ID from frontend (YYYYMMDD-HHMMSS-9hexchars)")


@router.post("/report")
async def generate_comms_report(
    report_request: ReportRequest,
    http_request: Request,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
) -> dict[str, Any]:
    """
    Generate Comms Report - automated insights on comms engagement and content effectiveness.

    Returns report_html (Content Deep-Dive), executive_summary, recommendations, insights.
    Uses same data source as recommendations (commstf via Hubble or direct Presto).
    """
    username, _ = user_info
    logger.info("⚡ [Marketing AI - Energon] Comms Report request: user=%s country=%s vertical=%s product=%s", username, report_request.country, report_request.vertical, report_request.product_offering)

    session_id = http_request.cookies.get("auth-session")
    product_offering_display = report_request.product_offering
    product_offering_for_db = _resolve_product_offering_for_db(
        product_offering_display,
        report_request.country,
        report_request.vertical,
    )

    try:
        from app.apps.non_chat.comms_compass.report import ReportService

        service = ReportService()
        result = await service.generate_report(
            session_id=session_id,
            country=report_request.country,
            vertical=report_request.vertical,
            product_offering=product_offering_display,
            product_offering_for_db=product_offering_for_db,
            analysis_start_date=report_request.analysis_start_date,
            analysis_end_date=report_request.analysis_end_date,
            user_id=username,
            energon_report_id=report_request.energon_report_id,
        )
        return result
    except Exception as e:
        logger.exception("⚡ [Marketing AI - Energon] Comms Report failed: %s", e)
        return {
            "report_meta": {
                "energon_report_id": report_request.energon_report_id or "",
                "country": report_request.country,
                "vertical": report_request.vertical,
                "product_offering": report_request.product_offering,
                "share_url": "",
                "analysis_period": {
                    "start": report_request.analysis_start_date or "",
                    "end": report_request.analysis_end_date or "",
                },
                "content_date_range": "",
                "content_count": 0,
                "content_data_status": "insufficient",
                "version": "energon_report_v1",
                "success": False,
            },
            "report_data": {
                "scatter_thresholds": {"sent_threshold": 0, "or_threshold": 0},
                "quadrants": {},
                "comms_engagement_insights": {},
                "benchmarking": None,
            },
            "report_ai_insights": {
                "executive_summary": {"start": [], "continue": [], "stop": []},
                "insights": {
                    "amplify": {},
                    "boost": {},
                    "continue": {},
                    "deprioritise": {},
                },
                "recommendations": [],
                "llm_usage": None,
            },
            "report_ai_content": {
                "generation_metadata": {
                    "feature_enabled": False,
                    "generated_at": None,
                    "model_used": None,
                    "generation_params": None,
                },
                "content": {},
                "llm_usage": None,
            },
        }
