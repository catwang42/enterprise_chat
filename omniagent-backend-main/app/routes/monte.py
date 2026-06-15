"""
Monte — non-chat simulation API.

Provides endpoints for:
- Graph CRUD (DAG editor save/load)
- Distribution utilities (list, preview samples, fit)
- Data connectors (Google Sheets, Hubble, CSV)
- Simulation runs (using the real vectorized engine)
- AI chat assistant (streaming SSE)
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.apps.non_chat.monte.simulation.distributions import list_distributions, sample, DIST_MAP
from app.apps.non_chat.monte.simulation.engine import run as sim_run, result_to_dict
from app.apps.non_chat.monte.simulation.fitting import fit
from app.apps.non_chat.monte.simulation.topology import validate
from app.routes.system_prompts import get_current_user_info
from app.storage.connection import get_session
from app.storage.models import MonteAIConversation, MonteGraph, MonteSimulationRun, MonteDataConnector

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/monte", tags=["monte"])


# ─── Status ──────────────────────────────────────────────────────────────────

@router.get("/status")
async def get_status():
    """Health check for the Monte router (no auth)."""
    return {"status": "healthy", "app": "monte"}


# ─── Graph CRUD ──────────────────────────────────────────────────────────────

class GraphCreate(BaseModel):
    name: str = "Untitled Model"
    description: str = ""
    nodes: list = []
    edges: list = []


class GraphUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    nodes: list | None = None
    edges: list | None = None


def _graph_to_dict(g: MonteGraph) -> dict:
    return {
        "id": str(g.id),
        "name": g.name,
        "description": g.description,
        "nodes": g.nodes or [],
        "edges": g.edges or [],
        "created_at": g.created_at.isoformat() if g.created_at else None,
        "updated_at": g.updated_at.isoformat() if g.updated_at else None,
    }


@router.get("/graphs")
async def list_graphs(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    graphs = (
        db.query(MonteGraph)
        .filter(MonteGraph.user_id == username)
        .order_by(MonteGraph.updated_at.desc())
        .all()
    )
    return [_graph_to_dict(g) for g in graphs]


@router.post("/graphs", status_code=201)
async def create_graph(
    body: GraphCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = MonteGraph(
        user_id=username,
        name=body.name,
        description=body.description,
        nodes=body.nodes,
        edges=body.edges,
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return _graph_to_dict(g)


@router.get("/graphs/{graph_id}")
async def get_graph(
    graph_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(graph_id, username, db)
    return _graph_to_dict(g)


@router.put("/graphs/{graph_id}")
async def update_graph(
    graph_id: str,
    body: GraphUpdate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(graph_id, username, db)
    if body.name is not None:
        g.name = body.name
    if body.description is not None:
        g.description = body.description
    if body.nodes is not None:
        g.nodes = body.nodes
    if body.edges is not None:
        g.edges = body.edges
    g.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(g)
    return _graph_to_dict(g)


@router.delete("/graphs/{graph_id}", status_code=204)
async def delete_graph(
    graph_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(graph_id, username, db)
    db.delete(g)
    db.commit()


@router.get("/graphs/{graph_id}/validate")
async def validate_graph(
    graph_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(graph_id, username, db)
    errors = validate(g.nodes or [], g.edges or [])
    return {"valid": len(errors) == 0, "errors": errors}


@router.post("/graphs/{graph_id}/duplicate", status_code=201)
async def duplicate_graph(
    graph_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(graph_id, username, db)
    copy = MonteGraph(
        user_id=username,
        name=f"{g.name} (copy)",
        description=g.description,
        nodes=g.nodes,
        edges=g.edges,
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return _graph_to_dict(copy)


def _get_graph_or_404(graph_id: str, user_id: str, db: Session) -> MonteGraph:
    try:
        gid = uuid.UUID(graph_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid graph ID format")
    g = db.query(MonteGraph).filter(MonteGraph.id == gid, MonteGraph.user_id == user_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Graph not found")
    return g


# ─── Simulation Runs (graph-based) ───────────────────────────────────────────

class SimulationRequest(BaseModel):
    graph_id: str
    n_iterations: int = Field(10_000, ge=100, le=500_000)
    seed: int | None = None


def _run_to_dict(run: MonteSimulationRun) -> dict:
    return {
        "run_id": str(run.id),
        "graph_id": str(run.graph_id),
        "status": run.status,
        "n_iterations": run.n_iterations,
        "results": run.results,
        "error": run.error,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


@router.post("/runs", status_code=202)
async def enqueue_simulation(
    body: SimulationRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(body.graph_id, username, db)
    graph = {"nodes": g.nodes or [], "edges": g.edges or []}

    # Load bootstrap data for data_source nodes from saved connectors
    bootstrap_data: dict[str, list[float]] = {}
    connectors = db.query(MonteDataConnector).filter(MonteDataConnector.graph_id == g.id).all()
    connector_by_id = {str(c.id): c for c in connectors}
    connector_by_node = {c.node_id: c for c in connectors}
    for node in graph["nodes"]:
        if node.get("data", {}).get("type") == "data_source":
            active_cid = node.get("data", {}).get("connectorId")
            c = connector_by_id.get(active_cid) if active_cid else connector_by_node.get(node["id"])
            if c and c.sample_data:
                col = c.sample_data.get("column", [])
                if col:
                    bootstrap_data[node["id"]] = [float(v) for v in col]

    run = MonteSimulationRun(
        graph_id=g.id,
        user_id=username,
        n_iterations=body.n_iterations,
        seed=body.seed,
        graph_snapshot=graph,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        logger.info("Monte simulation starting: graph_id=%s, nodes=%d, edges=%d, iterations=%d",
                     body.graph_id, len(graph["nodes"]), len(graph["edges"]), body.n_iterations)
        sim_result = sim_run(
            graph,
            n_iterations=body.n_iterations,
            seed=body.seed,
            bootstrap_data=bootstrap_data or None,
        )
        run.results = result_to_dict(sim_result)
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        logger.info("Monte simulation completed: run_id=%s", run.id)
    except Exception as exc:
        run.status = "failed"
        run.error = str(exc)[:2000]
        logger.exception("Monte simulation FAILED: run_id=%s, error=%s", run.id, str(exc)[:500])

    db.commit()
    db.refresh(run)
    return _run_to_dict(run)


@router.get("/runs/{run_id}")
async def get_simulation_run(
    run_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    run = _get_run_or_404(run_id, username, db)
    return _run_to_dict(run)


@router.get("/runs/{run_id}/sensitivity")
async def get_sensitivity(
    run_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    run = _get_run_or_404(run_id, username, db)
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Simulation not completed yet")
    return run.results.get("sensitivity", {}) if run.results else {}


def _get_run_or_404(run_id: str, user_id: str, db: Session) -> MonteSimulationRun:
    try:
        rid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run ID format")
    run = db.query(MonteSimulationRun).filter(
        MonteSimulationRun.id == rid,
        MonteSimulationRun.user_id == user_id,
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    return run


# ─── Distributions ───────────────────────────────────────────────────────────

@router.get("/distributions")
async def get_distributions():
    return list_distributions()


class SampleRequest(BaseModel):
    name: str
    params: dict
    n: int = 1000
    seed: int | None = None


@router.post("/distributions/sample")
async def preview_samples(body: SampleRequest):
    if body.name not in DIST_MAP and body.name != "pert":
        raise HTTPException(status_code=400, detail=f"Unknown distribution: {body.name}")
    rng = np.random.default_rng(body.seed)
    try:
        samples_arr = sample(body.name, body.params, body.n, rng).tolist()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    arr = np.array(samples_arr)
    counts, edges = np.histogram(arr, bins=30)
    histogram = [
        {"x": float((edges[i] + edges[i + 1]) / 2), "y": int(counts[i])}
        for i in range(len(counts))
    ]
    return {
        "samples": samples_arr[:200],
        "histogram": histogram,
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr)),
        "p10": float(np.percentile(arr, 10)),
        "p50": float(np.percentile(arr, 50)),
        "p90": float(np.percentile(arr, 90)),
    }


class FitRequest(BaseModel):
    data: list[float]
    top_n: int = 5


@router.post("/distributions/fit")
async def fit_distribution(body: FitRequest):
    if len(body.data) < 3:
        raise HTTPException(status_code=400, detail="Need at least 3 data points")
    return fit(body.data, top_n=body.top_n)


# ─── Connectors ──────────────────────────────────────────────────────────────

class ConnectorCreate(BaseModel):
    graph_id: str
    node_id: str
    connector_type: str
    config: dict


class InspectRequest(BaseModel):
    csv_url: str = ""
    google_access_token: str = ""


class HubbleQueryRequest(BaseModel):
    query: str


class HubbleSchemaListResponse(BaseModel):
    schemas: list[str]


class HubbleTableListResponse(BaseModel):
    schema: str
    tables: list[str]


class HubbleTableDefinitionResponse(BaseModel):
    schema: str
    table: str
    columns: list[dict[str, str]]


@router.get("/connectors/sheets/{spreadsheet_id}/tabs")
async def list_sheet_tabs(
    spreadsheet_id: str,
    request: Request,
):
    """List all tabs (sheets) in a Google Spreadsheet using stored server-side OAuth tokens."""
    from app.core.google_oauth_service import google_oauth_service
    from app.storage.google_tokens_repository import google_tokens_repository

    # Resolve user
    user_id: str | None = None
    session_id = request.cookies.get("auth-session")
    if session_id:
        try:
            from app.routes.oidc import oidc_auth_manager
            user_id = oidc_auth_manager.session_store.get_session_token(session_id, "username")
        except Exception:
            pass
    if not user_id:
        user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    tokens = google_tokens_repository.get_tokens(user_id)
    if not tokens or not tokens.access_token:
        raise HTTPException(
            status_code=401,
            detail={"error": "google_auth_required", "message": "Google not connected.", "action": "connect"},
        )

    # Use the Sheets service which auto-refreshes via google-auth Credentials
    try:
        sheets_service = google_oauth_service.get_sheets_service(tokens.access_token, tokens.refresh_token)
        meta = sheets_service.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            fields="sheets.properties(sheetId,title,index)",
        ).execute()
        tabs = [
            {"gid": s["properties"]["sheetId"], "title": s["properties"]["title"], "index": s["properties"]["index"]}
            for s in meta.get("sheets", [])
        ]
        return {"spreadsheet_id": spreadsheet_id, "tabs": tabs}
    except Exception as exc:
        logger.error("Error listing sheet tabs for %s: %s", spreadsheet_id, exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _resolve_server_google_token(request: Request) -> str | None:
    """Retrieve the user's Google access token from server-side stored OAuth tokens.

    If the stored token is expired and a refresh_token exists, it is refreshed
    automatically and the new token is persisted back to the DB.
    """
    try:
        from app.storage.google_tokens_repository import google_tokens_repository
        from app.core.google_oauth_service import google_oauth_service

        user_id: str | None = None
        session_id = request.cookies.get("auth-session")
        if session_id:
            try:
                from app.routes.oidc import oidc_auth_manager
                user_id = oidc_auth_manager.session_store.get_session_token(session_id, "username")
            except Exception:
                pass
        if not user_id:
            user_id = request.session.get("user_id")
        if not user_id:
            return None

        tokens = google_tokens_repository.get_tokens(user_id)
        if not tokens or not tokens.access_token:
            return None

        from google.auth.transport.requests import Request as GoogleAuthRequest
        from google.oauth2.credentials import Credentials

        needs_refresh = False
        if tokens.expires_at:
            now = datetime.now(timezone.utc)
            expires = tokens.expires_at if tokens.expires_at.tzinfo else tokens.expires_at.replace(tzinfo=timezone.utc)
            needs_refresh = now >= expires

        if needs_refresh and tokens.refresh_token:
            logger.info("Google token expired for user %s, refreshing...", user_id)
            try:
                creds = Credentials(
                    token=tokens.access_token,
                    refresh_token=tokens.refresh_token,
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=google_oauth_service.client_id,
                    client_secret=google_oauth_service.client_secret,
                )
                creds.refresh(GoogleAuthRequest())
                # Persist the refreshed token
                google_tokens_repository.store_tokens(user_id, {
                    "access_token": creds.token,
                    "refresh_token": creds.refresh_token or tokens.refresh_token,
                    "expires_at": creds.expiry.timestamp() if creds.expiry else None,
                    "scopes": tokens.scopes,
                    "token_type": tokens.token_type,
                })
                logger.info("Google token refreshed for user %s", user_id)
                return creds.token
            except Exception as refresh_err:
                logger.warning("Failed to refresh Google token for %s: %s", user_id, refresh_err)
                return tokens.access_token  # try the stale token anyway

        return tokens.access_token
    except Exception:
        logger.exception("Error resolving server Google token")
        return None


@router.post("/connectors/inspect")
async def inspect_url(body: InspectRequest, request: Request):
    from app.utils.google_drive_utils import inspect_gsheet
    if not (body.csv_url or "").strip():
        raise HTTPException(status_code=400, detail="csv_url is required")
    token = (body.google_access_token or "").strip() or None

    # If no client-side token, try server-side stored Google tokens (from Drive picker OAuth)
    if not token:
        token = _resolve_server_google_token(request)

    try:
        return inspect_gsheet(body.csv_url, token)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/connectors/inspect/hubble")
async def inspect_hubble(body: HubbleQueryRequest, request: Request):
    """Run a SQL query via Hubble MCP and return column names + preview rows."""
    from app.utils.hubble_utils import inspect_query_via_hubble
    if not body.query.strip():
        raise HTTPException(status_code=400, detail="query is required")
    session_id = request.cookies.get("auth-session")
    try:
        return await inspect_query_via_hubble(body.query.strip(), session_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/connectors/hubble/schemas", response_model=HubbleSchemaListResponse)
async def list_hubble_schemas(
    request: Request,
    search: str | None = Query(default=None, description="Optional substring filter"),
    limit: int = Query(default=1000, ge=1, le=2000),
    refresh: bool = Query(default=False, description="Force refresh cache"),
):
    from app.utils.hubble_utils import list_schemas_via_hubble

    session_id = request.cookies.get("auth-session")
    try:
        schemas = await list_schemas_via_hubble(
            session_id,
            search=search,
            limit=limit,
            force_refresh=refresh,
        )
        return {"schemas": schemas}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/connectors/hubble/tables", response_model=HubbleTableListResponse)
async def list_hubble_tables(
    request: Request,
    schema: str = Query(..., description="Schema name"),
    search: str | None = Query(default=None, description="Optional substring filter"),
    limit: int = Query(default=500, ge=1, le=2000),
    refresh: bool = Query(default=False, description="Force refresh cache"),
):
    from app.utils.hubble_utils import list_tables_via_hubble

    session_id = request.cookies.get("auth-session")
    try:
        tables = await list_tables_via_hubble(
            schema=schema,
            session_id=session_id,
            search=search,
            limit=limit,
            force_refresh=refresh,
        )
        return {"schema": schema, "tables": tables}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/connectors/hubble/table-definition",
    response_model=HubbleTableDefinitionResponse,
)
async def get_hubble_table_definition(
    request: Request,
    schema: str = Query(..., description="Schema name"),
    table: str = Query(..., description="Table name"),
):
    from app.utils.hubble_utils import get_table_definition_via_hubble

    session_id = request.cookies.get("auth-session")
    try:
        return await get_table_definition_via_hubble(
            schema=schema,
            table=table,
            session_id=session_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/connectors", status_code=201)
async def create_connector(
    body: ConnectorCreate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    g = _get_graph_or_404(body.graph_id, username, db)
    connector = MonteDataConnector(
        graph_id=g.id,
        node_id=body.node_id,
        connector_type=body.connector_type,
        config=body.config,
    )
    db.add(connector)
    db.commit()
    db.refresh(connector)
    return {"id": str(connector.id), "connector_type": connector.connector_type}


@router.get("/connectors/{connector_id}")
async def get_connector(
    connector_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    connector = _get_connector_or_404(connector_id, username, db)
    return {
        "id": str(connector.id),
        "graph_id": str(connector.graph_id),
        "node_id": connector.node_id,
        "connector_type": connector.connector_type,
        "config": connector.config,
        "sample_data": connector.sample_data,
        "last_fetched": connector.last_fetched.isoformat() if connector.last_fetched else None,
    }


@router.get("/connectors/{connector_id}/preview")
async def preview_connector(
    connector_id: str,
    request: Request,
    x_google_oauth_access_token: str | None = Header(None, alias="X-Google-OAuth-Access-Token"),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    db: Session = Depends(get_session),
):
    username, _ = user_info
    connector = _get_connector_or_404(connector_id, username, db)
    tok = (x_google_oauth_access_token or "").strip() or None
    logger.info("[Monte] preview: header_token=%s", bool(x_google_oauth_access_token))
    if not tok:
        tok = _resolve_server_google_token(request)
        logger.info("[Monte] preview: server_token_resolved=%s", bool(tok))
    sid = request.cookies.get("auth-session")
    data = await _fetch_connector_data(connector, google_access_token=tok, session_id=sid)
    data = _with_histogram(data)
    connector.sample_data = {k: v for k, v in data.items() if k != "histogram"}
    connector.last_fetched = datetime.now(timezone.utc)
    db.commit()
    return data


@router.get("/connectors/{connector_id}/fit")
async def fit_connector(
    connector_id: str,
    request: Request,
    x_google_oauth_access_token: str | None = Header(None, alias="X-Google-OAuth-Access-Token"),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    db: Session = Depends(get_session),
):
    username, _ = user_info
    connector = _get_connector_or_404(connector_id, username, db)
    tok = (x_google_oauth_access_token or "").strip() or None
    logger.info("[Monte] fit: header_token=%s", bool(x_google_oauth_access_token))
    if not tok:
        tok = _resolve_server_google_token(request)
        logger.info("[Monte] fit: server_token_resolved=%s", bool(tok))
    sid = request.cookies.get("auth-session")
    data = await _fetch_connector_data(connector, google_access_token=tok, session_id=sid)
    if not data.get("column"):
        logger.warning("[Monte] fit: No data fetched. config=%s, auth_mode=%s", connector.config, connector.config.get("auth_mode"))
        raise HTTPException(status_code=400, detail="No data fetched from connector")
    fits = fit(data["column"])
    return {"fits": fits, "stats": data.get("stats", {})}


@router.post("/connectors/{connector_id}/refresh")
async def refresh_connector(
    connector_id: str,
    request: Request,
    x_google_oauth_access_token: str | None = Header(None, alias="X-Google-OAuth-Access-Token"),
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)] = None,
    db: Session = Depends(get_session),
):
    username, _ = user_info
    connector = _get_connector_or_404(connector_id, username, db)
    tok = (x_google_oauth_access_token or "").strip() or None
    if not tok:
        tok = _resolve_server_google_token(request)
    sid = request.cookies.get("auth-session")
    data = await _fetch_connector_data(connector, google_access_token=tok, session_id=sid)
    data = _with_histogram(data)
    connector.sample_data = {k: v for k, v in data.items() if k != "histogram"}
    connector.last_fetched = datetime.now(timezone.utc)
    db.commit()
    return data


async def _fetch_connector_data(
    connector: MonteDataConnector,
    google_access_token: str | None = None,
    session_id: str | None = None,
) -> dict:
    logger.info(
        "[Monte] _fetch_connector_data: type=%s, has_token=%s, config_keys=%s",
        connector.connector_type,
        bool(google_access_token),
        list(connector.config.keys()) if connector.config else None,
    )
    if connector.connector_type == "manual":
        from app.apps.non_chat.monte.connectors.manual import fetch
        return fetch(connector.config)
    elif connector.connector_type in ("gsheets", "csv_url"):
        from app.utils.google_drive_utils import fetch_gsheet_column_stats
        result = fetch_gsheet_column_stats(connector.config, google_access_token=google_access_token)
        logger.info(
            "[Monte] gsheets fetch result: column_len=%d, stats_keys=%s, columns=%s",
            len(result.get("column", [])),
            list(result.get("stats", {}).keys()),
            result.get("columns", []),
        )
        return result
    elif connector.connector_type == "csv_paste":
        from app.apps.non_chat.monte.connectors.manual import fetch
        return fetch(connector.config)
    elif connector.connector_type in ("presto", "hubble"):
        from app.utils.hubble_utils import fetch_column_via_hubble
        return await fetch_column_via_hubble(connector.config, session_id)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown connector type: {connector.connector_type}")


def _with_histogram(data: dict) -> dict:
    col = data.get("column", [])
    if not col:
        return {**data, "histogram": []}
    arr = np.array(col, dtype=float)
    bins = min(30, max(5, len(arr) // 5))
    counts, edges = np.histogram(arr, bins=bins)
    histogram = [
        {"x": float((edges[i] + edges[i + 1]) / 2), "y": int(counts[i])}
        for i in range(len(counts))
    ]
    return {**data, "histogram": histogram}


def _get_connector_or_404(connector_id: str, user_id: str, db: Session) -> MonteDataConnector:
    try:
        cid = uuid.UUID(connector_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid connector ID format")
    # Join through graph to verify ownership
    connector = (
        db.query(MonteDataConnector)
        .join(MonteGraph, MonteDataConnector.graph_id == MonteGraph.id)
        .filter(MonteDataConnector.id == cid, MonteGraph.user_id == user_id)
        .first()
    )
    if not connector:
        raise HTTPException(status_code=404, detail="Connector not found")
    return connector


# ─── AI Chat ─────────────────────────────────────────────────────────────────


def _conv_to_dict(conv: MonteAIConversation) -> dict:
    return {
        "id": str(conv.id),
        "user_id": conv.user_id,
        "graph_id": str(conv.graph_id) if conv.graph_id else None,
        "model": conv.model,
        "messages": conv.messages or [],
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
        "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
    }


@router.get("/ai/conversation")
async def get_or_create_conversation(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Return the latest AI conversation for this user, creating one if none exists.
    Conversations are user-level — graph context is passed per-request, not stored here.
    """
    username, _ = user_info

    conv = (
        db.query(MonteAIConversation)
        .filter(MonteAIConversation.user_id == username)
        .order_by(MonteAIConversation.updated_at.desc())
        .first()
    )
    if not conv:
        conv = MonteAIConversation(user_id=username)
        db.add(conv)
        db.commit()
        db.refresh(conv)

    return _conv_to_dict(conv)


@router.post("/ai/conversation/new", status_code=201)
async def new_conversation(
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Start a brand-new conversation for the user. Previous conversations are preserved in the DB."""
    username, _ = user_info
    conv = MonteAIConversation(user_id=username)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _conv_to_dict(conv)


class ConversationUpdate(BaseModel):
    messages: list[dict]


@router.put("/ai/conversation/{conversation_id}")
async def update_conversation(
    conversation_id: str,
    body: ConversationUpdate,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Persist updated messages for a conversation."""
    username, _ = user_info
    try:
        cid = uuid.UUID(conversation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid conversation ID format")

    conv = db.query(MonteAIConversation).filter(
        MonteAIConversation.id == cid,
        MonteAIConversation.user_id == username,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv.messages = body.messages
    conv.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(conv)
    return _conv_to_dict(conv)


@router.delete("/ai/conversation/{conversation_id}", status_code=204)
async def clear_conversation(
    conversation_id: str,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    """Delete all messages from a conversation (reset to empty)."""
    username, _ = user_info
    try:
        cid = uuid.UUID(conversation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid conversation ID format")

    conv = db.query(MonteAIConversation).filter(
        MonteAIConversation.id == cid,
        MonteAIConversation.user_id == username,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv.messages = []
    conv.updated_at = datetime.utcnow()
    db.commit()


class ChatRequest(BaseModel):
    graph_id: str | None = None
    message: str
    conversation_history: list[dict] = []
    last_run_id: str | None = None


@router.post("/ai/stream")
async def chat_stream(
    body: ChatRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    from app.apps.non_chat.monte.ai.agent import stream_chat

    graph: dict = {"nodes": [], "edges": []}
    if body.graph_id:
        try:
            g = _get_graph_or_404(body.graph_id, username, db)
            graph = {"nodes": g.nodes or [], "edges": g.edges or []}
        except HTTPException:
            pass

    last_results = None
    if body.last_run_id:
        try:
            run = _get_run_or_404(body.last_run_id, username, db)
            if run.results:
                last_results = run.results
        except HTTPException:
            pass

    async def generate():
        async for chunk in stream_chat(
            message=body.message,
            conversation_history=body.conversation_history,
            graph=graph,
            last_results=last_results,
        ):
            yield chunk

    return StreamingResponse(generate(), media_type="text/event-stream")


class InterpretRequest(BaseModel):
    question: str
    graph_id: str | None = None


@router.post("/ai/interpret/{run_id}")
async def interpret(
    run_id: str,
    body: InterpretRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
    db: Session = Depends(get_session),
):
    username, _ = user_info
    from app.apps.non_chat.monte.ai.agent import interpret_results

    run = _get_run_or_404(run_id, username, db)
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Simulation not completed")

    graph: dict = {}
    if body.graph_id:
        try:
            g = _get_graph_or_404(body.graph_id, username, db)
            graph = {"nodes": g.nodes or [], "edges": g.edges or []}
        except HTTPException:
            pass

    interpretation = await interpret_results(body.question, run.results or {}, graph)
    return {"interpretation": interpretation}


