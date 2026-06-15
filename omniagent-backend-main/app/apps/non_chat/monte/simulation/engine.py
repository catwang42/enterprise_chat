"""Vectorized Monte Carlo simulation engine.

All N iterations are computed simultaneously as NumPy column vectors,
making 10,000-iteration runs typically complete in < 1 second.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import stats as scipy_stats

from app.apps.non_chat.monte.simulation.distributions import sample, DIST_MAP
from app.apps.non_chat.monte.simulation.evaluator import evaluate
from app.apps.non_chat.monte.simulation.topology import topological_order, validate


@dataclass
class NodeResult:
    node_id: str
    label: str
    mean: float
    std: float
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float
    min: float
    max: float
    histogram: list[dict]
    samples: list[float] = field(default_factory=list)


@dataclass
class SimulationResult:
    run_id: str
    n_iterations: int
    elapsed_seconds: float
    results: dict[str, NodeResult]
    sensitivity: dict[str, dict[str, float]]


def _histogram(arr: np.ndarray, bins: int = 50) -> list[dict]:
    counts, edges = np.histogram(arr, bins=bins)
    return [
        {"x": float((edges[i] + edges[i + 1]) / 2), "y": int(counts[i])}
        for i in range(len(counts))
    ]


def run(
    graph: dict,
    n_iterations: int = 10_000,
    seed: int | None = None,
    bootstrap_data: dict[str, list[float]] | None = None,
) -> SimulationResult:
    """Run Monte Carlo simulation on the graph.

    Args:
        graph: dict with keys 'nodes' and 'edges' (raw API format)
        n_iterations: number of samples per variable
        seed: optional RNG seed for reproducibility
        bootstrap_data: node_id → list of observed values (for DataSourceNodes)
    """
    nodes: list[dict] = graph.get("nodes", [])
    edges: list[dict] = graph.get("edges", [])

    errors = validate(nodes, edges)
    if errors:
        raise ValueError(f"Invalid graph: {'; '.join(errors)}")

    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()

    order = topological_order(nodes, edges)
    node_map = {n["id"]: n for n in nodes}

    upstream: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    for edge in edges:
        upstream[edge["target"]].append(edge["source"])

    columns: dict[str, np.ndarray] = {}

    for node_id in order:
        node = node_map[node_id]
        data = node.get("data", {})
        ntype = data.get("type", "distribution")
        label = data.get("label", node_id)

        if ntype == "distribution":
            dist_cfg = data.get("distribution", {})
            dist_name = dist_cfg.get("name", "norm")
            params = {k: v for k, v in dist_cfg.items() if k != "name"}
            columns[node_id] = sample(dist_name, params, n_iterations, rng)

        elif ntype == "formula":
            formula = data.get("formula", "0")
            upstream_labels = {
                node_map[uid]["data"]["label"].replace(" ", "_").replace("-", "_"): columns[uid]
                for uid in upstream[node_id]
                if uid in columns
            }
            try:
                columns[node_id] = evaluate(formula, upstream_labels, rng=rng, n_iterations=n_iterations)
            except Exception as exc:
                raise ValueError(f"Formula error in node '{label}': {exc}") from exc

        elif ntype == "data_source":
            sim_mode = data.get("simulationMode", "bootstrap")
            if sim_mode == "fit":
                fit_dist = data.get("fitDistribution", {})
                dist_name = fit_dist.get("name", "norm") if fit_dist else "norm"
                params = {k: v for k, v in fit_dist.items() if k != "name"} if fit_dist else {}
                try:
                    columns[node_id] = sample(dist_name, params, n_iterations, rng)
                except Exception:
                    columns[node_id] = np.zeros(n_iterations)
            else:
                boot_vals = (bootstrap_data or {}).get(node_id)
                if boot_vals:
                    idx = rng.integers(0, len(boot_vals), size=n_iterations)
                    columns[node_id] = np.array(boot_vals)[idx].astype(float)
                else:
                    raise ValueError(
                        f"Data source node '{label}' has no data. "
                        "Please connect and apply a data source before running the simulation."
                    )

        elif ntype == "output":
            if upstream[node_id]:
                columns[node_id] = columns[upstream[node_id][0]].copy()
            else:
                columns[node_id] = np.zeros(n_iterations)

        else:
            columns[node_id] = np.zeros(n_iterations)

    results: dict[str, NodeResult] = {}
    for node in nodes:
        nid = node["id"]
        node_label = node.get("data", {}).get("label", nid)
        arr = columns.get(nid, np.zeros(n_iterations))
        arr_f = arr.astype(float)
        non_finite = int(np.sum(~np.isfinite(arr_f)))
        if non_finite > 0:
            raise ValueError(
                f"Node '{node_label}' produced {non_finite} non-finite values (NaN or inf). "
                "Check formulas for division by zero or log of non-positive values."
            )
        p10, p25, p50, p75, p90 = np.percentile(arr_f, [10, 25, 50, 75, 90])
        results[nid] = NodeResult(
            node_id=nid,
            label=node.get("data", {}).get("label", nid),
            mean=float(np.mean(arr_f)),
            std=float(np.std(arr_f)),
            p10=float(p10),
            p25=float(p25),
            p50=float(p50),
            p75=float(p75),
            p90=float(p90),
            min=float(np.min(arr_f)),
            max=float(np.max(arr_f)),
            histogram=_histogram(arr_f),
            samples=arr_f[:1000].tolist(),
        )

    sensitivity: dict[str, dict[str, float]] = {}
    output_nodes = [n for n in nodes if n.get("data", {}).get("type") == "output"]
    input_nodes = [n for n in nodes if n.get("data", {}).get("type") in ("distribution", "data_source")]

    for out in output_nodes:
        out_arr = columns.get(out["id"], np.zeros(n_iterations)).astype(float)
        sensitivity[out["id"]] = {}
        for inp in input_nodes:
            inp_arr = columns.get(inp["id"], np.zeros(n_iterations)).astype(float)
            if np.std(inp_arr) > 0 and np.std(out_arr) > 0:
                rho, _ = scipy_stats.spearmanr(inp_arr, out_arr)
                sensitivity[out["id"]][inp["id"]] = float(rho)

    elapsed = time.perf_counter() - t0

    return SimulationResult(
        run_id="",
        n_iterations=n_iterations,
        elapsed_seconds=elapsed,
        results=results,
        sensitivity=sensitivity,
    )


def result_to_dict(r: SimulationResult) -> dict:
    return {
        "n_iterations": r.n_iterations,
        "elapsed_seconds": r.elapsed_seconds,
        "nodes": {
            nid: {
                "node_id": nr.node_id,
                "label": nr.label,
                "mean": nr.mean,
                "std": nr.std,
                "p10": nr.p10,
                "p25": nr.p25,
                "p50": nr.p50,
                "p75": nr.p75,
                "p90": nr.p90,
                "min": nr.min,
                "max": nr.max,
                "histogram": nr.histogram,
                "samples": nr.samples,
            }
            for nid, nr in r.results.items()
        },
        "sensitivity": r.sensitivity,
    }
