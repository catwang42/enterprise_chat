"""DAG validation and topological ordering."""
from __future__ import annotations

import networkx as nx


def build_graph(nodes: list[dict], edges: list[dict]) -> nx.DiGraph:
    G = nx.DiGraph()
    for node in nodes:
        G.add_node(node["id"], **node)
    for edge in edges:
        G.add_edge(edge["source"], edge["target"], **edge)
    return G


def validate(nodes: list[dict], edges: list[dict]) -> list[str]:
    errors: list[str] = []
    if not nodes:
        errors.append("Graph has no nodes.")
        return errors

    G = build_graph(nodes, edges)

    if not nx.is_directed_acyclic_graph(G):
        cycles = list(nx.simple_cycles(G))
        errors.append(f"Graph contains cycles: {cycles}")

    node_ids = {n["id"] for n in nodes}
    for edge in edges:
        if edge["source"] not in node_ids:
            errors.append(f"Edge references unknown source node: {edge['source']}")
        if edge["target"] not in node_ids:
            errors.append(f"Edge references unknown target node: {edge['target']}")

    for node in nodes:
        ntype = node.get("data", {}).get("type")
        if ntype == "distribution":
            dist = node.get("data", {}).get("distribution")
            if not dist or not dist.get("name"):
                errors.append(f"Node '{node.get('data', {}).get('label', node['id'])}' has no distribution selected.")
        elif ntype == "formula":
            formula = node.get("data", {}).get("formula", "")
            if not formula.strip():
                errors.append(f"Formula node '{node.get('data', {}).get('label', node['id'])}' has no formula.")

    return errors


def topological_order(nodes: list[dict], edges: list[dict]) -> list[str]:
    G = build_graph(nodes, edges)
    return list(nx.topological_sort(G))
