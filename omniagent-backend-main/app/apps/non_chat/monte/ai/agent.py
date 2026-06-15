"""Claude AI agent orchestrator for Monte simulation assistant.

Uses EnterpriseGPT's OpenAI-compatible unified endpoint to call Anthropic models.
"""
from __future__ import annotations

import copy
import json
import logging
import uuid
from typing import AsyncGenerator

from openai import BadRequestError

logger = logging.getLogger(__name__)

from app.apps.non_chat.monte.ai.prompts import SYSTEM_PROMPT, INTERPRET_PROMPT
from app.apps.non_chat.monte.ai.tools import TOOLS
from app.apps.non_chat.monte.simulation import engine as sim_engine
from app.apps.non_chat.monte.simulation.engine import result_to_dict

DEFAULT_MODEL = "aws/global.anthropic.claude-sonnet-4-6"

# Grid layout for AI-created nodes (avoids stacking when many tools run in one turn).
_LAYOUT_COLS = 4
_LAYOUT_CELL_W = 260
_LAYOUT_CELL_H = 170
_LAYOUT_ORIGIN_X = 40
_LAYOUT_ORIGIN_Y = 40
_MAX_TOOL_ROUNDS = 10


def _copy_working_graph(graph: dict) -> dict:
    return {
        "nodes": copy.deepcopy(graph.get("nodes") or []),
        "edges": copy.deepcopy(graph.get("edges") or []),
    }


def _grid_position(node_index: int) -> dict[str, float]:
    col = node_index % _LAYOUT_COLS
    row = node_index // _LAYOUT_COLS
    return {
        "x": float(_LAYOUT_ORIGIN_X + col * _LAYOUT_CELL_W),
        "y": float(_LAYOUT_ORIGIN_Y + row * _LAYOUT_CELL_H),
    }


def _client():
    """Build AsyncOpenAI client pointing at EnterpriseGPT's unified endpoint."""
    from openai import AsyncOpenAI
    from app.core.config import app_config

    base_url = app_config.enterprisegpt_private_endpoint.rstrip("/") + "/unified/v1/"
    api_key = app_config.enterprisegpt_private_api_key_non_tracking or app_config.enterprisegpt_private_api_key

    if not api_key:
        raise RuntimeError(
            "No EnterpriseGPT credentials configured for Monte AI. "
            "Ensure ENTERPRISEGPT_PRIVATE_API_KEY is set in configs/secret.ini."
        )

    return AsyncOpenAI(base_url=base_url, api_key=api_key)


def _openai_tools() -> list[dict]:
    """Convert Anthropic-format tool defs to OpenAI function-calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in TOOLS
    ]


def _is_tools_unsupported_error(exc: BadRequestError) -> bool:
    """Detect whether a BadRequestError is caused by the model not supporting tools."""
    msg = str(exc).lower()
    return "tools" in msg and ("name" in msg or "unsupported" in msg or "not support" in msg)


async def stream_chat(
    message: str,
    conversation_history: list[dict],
    graph: dict,
    last_results: dict | None = None,
) -> AsyncGenerator[str, None]:
    """Stream chat response as Server-Sent Events.

    Gracefully falls back to tool-free mode when the selected model does not
    support function calling (e.g. some GPT-5 / Gemini variants via litellm).
    All exceptions are caught and surfaced as SSE `error` events so the ASGI
    response stays clean (no 500 crashes).
    """
    try:
        async for chunk in _stream_chat_inner(
            message=message,
            conversation_history=conversation_history,
            graph=graph,
            last_results=last_results,
            use_tools=True,
        ):
            yield chunk
    except BadRequestError as exc:
        if _is_tools_unsupported_error(exc):
            logger.warning(
                "Monte AI: model does not support tools — retrying without function calling. Error: %s",
                exc,
            )
            yield _sse("token", {
                "text": "_Note: graph-editing tools are unavailable. Responding in text-only mode._\n\n",
            })
            try:
                async for chunk in _stream_chat_inner(
                    message=message,
                    conversation_history=conversation_history,
                    graph=graph,
                    last_results=last_results,
                    use_tools=False,
                ):
                    yield chunk
            except Exception as fallback_exc:
                logger.exception("Monte AI fallback (no-tools) also failed: %s", fallback_exc)
                yield _sse("error", {"message": str(fallback_exc)})
                yield _sse("done", {})
        else:
            logger.exception("Monte AI BadRequestError: %s", exc)
            yield _sse("error", {"message": str(exc)})
            yield _sse("done", {})
    except Exception as exc:
        logger.exception("Monte AI stream_chat unexpected error: %s", exc)
        yield _sse("error", {"message": str(exc)})
        yield _sse("done", {})


async def _stream_chat_inner(
    message: str,
    conversation_history: list[dict],
    graph: dict,
    last_results: dict | None,
    use_tools: bool,
) -> AsyncGenerator[str, None]:
    """Inner streaming implementation — separated so the outer function can retry."""
    client = _client()
    tools = _openai_tools() if use_tools else []

    context_parts = [f"Current graph has {len(graph.get('nodes', []))} nodes and {len(graph.get('edges', []))} edges."]
    if graph.get("nodes"):
        node_summary = ", ".join(n.get("data", {}).get("label", n["id"]) for n in graph["nodes"])
        context_parts.append(f"Nodes: {node_summary}")
    if last_results:
        context_parts.append("A simulation has been run. Results are available via get_results.")

    context = " ".join(context_parts)

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *conversation_history,
        {"role": "user", "content": f"[Context: {context}]\n\n{message}"},
    ]

    if not use_tools:
        create_kwargs: dict = {
            "model": DEFAULT_MODEL,
            "max_tokens": 4096,
            "messages": messages,
            "stream": True,
        }
        response = await client.chat.completions.create(**create_kwargs)
        async for chunk in response:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield _sse("token", {"text": delta.content})
        yield _sse("done", {})
        return

    working_graph = _copy_working_graph(graph)

    for _round in range(_MAX_TOOL_ROUNDS):
        create_kwargs = {
            "model": DEFAULT_MODEL,
            "max_tokens": 4096,
            "messages": messages,
            "stream": True,
            "tools": tools,
        }
        response = await client.chat.completions.create(**create_kwargs)

        full_text = ""
        tool_calls_acc: dict[int, dict] = {}

        async for chunk in response:
            delta = chunk.choices[0].delta if chunk.choices else None
            if not delta:
                continue

            if delta.content:
                full_text += delta.content
                yield _sse("token", {"text": delta.content})

            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_acc:
                        tool_calls_acc[idx] = {"id": tc.id or "", "name": "", "arguments": ""}
                    if tc.id:
                        tool_calls_acc[idx]["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            tool_calls_acc[idx]["name"] = tc.function.name
                            yield _sse(
                                "tool_start",
                                {"tool": tc.function.name, "id": tc.id or tool_calls_acc[idx]["id"]},
                            )
                        if tc.function.arguments:
                            tool_calls_acc[idx]["arguments"] += tc.function.arguments

        if not tool_calls_acc:
            yield _sse("done", {})
            return

        assistant_msg: dict = {"role": "assistant", "content": full_text or None, "tool_calls": []}
        tool_result_msgs: list[dict] = []
        round_graph_ops: list[dict] = []

        for idx in sorted(tool_calls_acc):
            tc = tool_calls_acc[idx]
            try:
                tool_input = json.loads(tc["arguments"]) if tc["arguments"] else {}
            except json.JSONDecodeError:
                tool_input = {}

            result = _handle_tool(tc["name"], tool_input, working_graph, last_results)
            if result.get("graph_op"):
                round_graph_ops.append(result["graph_op"])

            yield _sse("tool_result", {"tool": tc["name"], "result": result.get("data", {})})

            assistant_msg["tool_calls"].append({
                "id": tc["id"],
                "type": "function",
                "function": {"name": tc["name"], "arguments": tc["arguments"]},
            })
            tool_result_msgs.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(result.get("data", {})),
            })

        if round_graph_ops:
            yield _sse("graph_ops", {"ops": round_graph_ops})

        messages = messages + [assistant_msg] + tool_result_msgs

    yield _sse("done", {})


def _handle_tool(tool_name: str, tool_input: dict, working_graph: dict, last_results: dict | None) -> dict:
    if tool_name == "get_graph_summary":
        nodes = working_graph.get("nodes") or []
        edges = working_graph.get("edges") or []
        return {
            "data": {
                "nodes": len(nodes),
                "edges": len(edges),
                "node_summaries": [
                    {
                        "label": n.get("data", {}).get("label", n.get("id")),
                        "type": n.get("data", {}).get("type"),
                    }
                    for n in nodes
                ],
            }
        }

    elif tool_name == "add_node":
        node_type = tool_input["node_type"]
        label = tool_input["label"]

        if node_type == "formula":
            formula = (tool_input.get("formula") or "").strip()
            if not formula:
                return {
                    "data": {
                        "error": (
                            "Formula nodes require a non-empty 'formula'. "
                            "Use upstream node labels as variables; replace spaces/hyphens in labels with underscores "
                            "(e.g. label 'Unit cost' → variable Unit_cost in the formula)."
                        )
                    },
                }

        dist = tool_input.get("distribution")
        if node_type == "distribution":
            if not dist or not isinstance(dist, dict) or not dist.get("name"):
                dist = {"name": "norm", "loc": 0, "scale": 1}

        idx = len(working_graph.get("nodes") or [])
        pos = _grid_position(idx)
        new_node = {
            "id": f"node-{uuid.uuid4().hex[:8]}",
            "type": "custom",
            "position": pos,
            "data": {
                "label": label,
                "type": node_type,
                "description": tool_input.get("description", ""),
            },
        }
        if node_type == "distribution":
            new_node["data"]["distribution"] = dist
        elif node_type == "formula":
            new_node["data"]["formula"] = (tool_input.get("formula") or "").strip()
        elif node_type == "output":
            pass

        working_graph.setdefault("nodes", []).append(new_node)
        return {
            "data": {"node_id": new_node["id"], "label": label, "position": pos},
            "graph_op": {"op": "add_node", "node": new_node},
        }

    elif tool_name == "add_edge":
        source = _find_node_by_label(working_graph, tool_input["source_label"])
        target = _find_node_by_label(working_graph, tool_input["target_label"])
        if not source or not target:
            missing = tool_input["source_label"] if not source else tool_input["target_label"]
            return {"data": {"error": f"Node '{missing}' not found"}}
        edges = working_graph.setdefault("edges", [])
        if any(
            e.get("source") == source["id"] and e.get("target") == target["id"] for e in edges
        ):
            return {"data": {"info": "Edge already exists (skipped)"}}

        new_edge = {
            "id": f"edge-{uuid.uuid4().hex[:8]}",
            "source": source["id"],
            "target": target["id"],
        }
        edges.append(new_edge)
        return {
            "data": {"edge_id": new_edge["id"]},
            "graph_op": {"op": "add_edge", "edge": new_edge},
        }

    elif tool_name == "update_node":
        node = _find_node_by_label(working_graph, tool_input["label"])
        if not node:
            return {"data": {"error": f"Node '{tool_input['label']}' not found"}}
        updates: dict = {}
        data = node.setdefault("data", {})
        if "distribution" in tool_input and tool_input["distribution"] is not None:
            updates["distribution"] = tool_input["distribution"]
            prev = data.get("distribution") if isinstance(data.get("distribution"), dict) else {}
            merged = {**prev, **tool_input["distribution"]}
            data["distribution"] = merged
        if "formula" in tool_input and tool_input["formula"] is not None:
            updates["formula"] = tool_input["formula"]
            data["formula"] = tool_input["formula"]
        if not updates:
            return {"data": {"error": "No distribution or formula provided to update"}}
        return {
            "data": {"node_id": node["id"], "updated": list(updates.keys())},
            "graph_op": {"op": "update_node", "node_id": node["id"], "updates": updates},
        }

    elif tool_name == "run_simulation":
        try:
            result = sim_engine.run(working_graph, n_iterations=tool_input.get("n_iterations", 10_000))
            return {"data": result_to_dict(result)}
        except Exception as e:
            return {"data": {"error": str(e)}}

    elif tool_name == "get_results":
        if not last_results:
            return {"data": {"error": "No simulation has been run yet."}}
        label = tool_input["node_label"]
        for nid, nr in last_results.get("nodes", {}).items():
            if nr.get("label", "").lower() == label.lower():
                return {"data": {k: v for k, v in nr.items() if k != "samples"}}
        return {"data": {"error": f"No results for node '{label}'"}}

    return {"data": {"error": f"Unknown tool: {tool_name}"}}


def _find_node_by_label(graph: dict, label: str) -> dict | None:
    for node in graph.get("nodes", []):
        if node.get("data", {}).get("label", "").lower() == label.lower():
            return node
    return None


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def interpret_results(question: str, results: dict, graph: dict) -> str:
    """Ask Claude to interpret simulation results in plain English."""
    client = _client()

    summary = []
    for nid, nr in results.get("nodes", {}).items():
        summary.append(
            f"- {nr['label']}: mean={nr['mean']:.2f}, P10={nr['p10']:.2f}, P50={nr['p50']:.2f}, P90={nr['p90']:.2f}"
        )

    prompt = f"""User question: {question}

Simulation results ({results.get('n_iterations', 0):,} iterations):
{chr(10).join(summary)}

{INTERPRET_PROMPT}"""

    response = await client.chat.completions.create(
        model=DEFAULT_MODEL,
        max_tokens=1024,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content or ""
