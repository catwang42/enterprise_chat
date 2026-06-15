"""Claude tool definitions for graph manipulation."""

TOOLS = [
    {
        "name": "add_node",
        "description": (
            "Add a variable node. For business models, add distribution inputs, **formula nodes for each "
            "intermediate calculation** (not only the final KPI), then an output node. Formula variables must "
            "match upstream labels with spaces/hyphens replaced by underscores."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "label": {
                    "type": "string",
                    "description": "Short unique name, e.g. 'Unit price', 'Monthly units'",
                },
                "node_type": {
                    "type": "string",
                    "enum": ["distribution", "formula", "output"],
                    "description": "distribution=uncertain input; formula=computed from upstream nodes; output=KPI to measure",
                },
                "distribution": {
                    "type": "object",
                    "description": (
                        "Required for distribution nodes. Include 'name' plus the exact param names below:\n"
                        "  norm: loc (mean), scale (std). Example: {\"name\":\"norm\",\"loc\":100,\"scale\":15}\n"
                        "  lognorm: s (sigma), loc, scale. Example: {\"name\":\"lognorm\",\"s\":0.5,\"scale\":100}\n"
                        "  uniform: loc (min), scale (width=max-min). Example: {\"name\":\"uniform\",\"loc\":0,\"scale\":10}\n"
                        "  triang: c (mode fraction 0-1), loc (min), scale (width). Example: {\"name\":\"triang\",\"c\":0.5,\"loc\":80,\"scale\":40}\n"
                        "  beta: a (alpha), b (beta), loc, scale. Example: {\"name\":\"beta\",\"a\":2,\"b\":5}\n"
                        "  pert: min, mode, max, lam (default 4). Example: {\"name\":\"pert\",\"min\":80,\"mode\":100,\"max\":130,\"lam\":4}\n"
                        "  poisson: mu (rate). Example: {\"name\":\"poisson\",\"mu\":5}\n"
                        "  binom: n (trials), p (probability). Example: {\"name\":\"binom\",\"n\":100,\"p\":0.3}\n"
                        "  expon: loc (start), scale (mean=1/λ). Example: {\"name\":\"expon\",\"loc\":0,\"scale\":2}\n"
                        "  gamma: a (shape k), loc, scale (θ). Example: {\"name\":\"gamma\",\"a\":2,\"scale\":3}"
                    ),
                    "properties": {
                        "name": {"type": "string"},
                    },
                },
                "formula": {
                    "type": "string",
                    "description": (
                        "Required for formula nodes: expression using upstream label names as variables "
                        "(replace spaces/hyphens with _). Example: if labels are 'Units' and 'Price', "
                        "use 'Units * Price' or 'Units * Price * (1 - Discount_rate)'."
                    ),
                },
                "description": {"type": "string", "description": "Optional tooltip for the node"},
            },
            "required": ["label", "node_type"],
        },
    },
    {
        "name": "add_edge",
        "description": "Connect two nodes with a causal edge (source drives target).",
        "input_schema": {
            "type": "object",
            "properties": {
                "source_label": {"type": "string", "description": "Label of the source (upstream) node"},
                "target_label": {"type": "string", "description": "Label of the target (downstream) node"},
            },
            "required": ["source_label", "target_label"],
        },
    },
    {
        "name": "update_node",
        "description": "Update an existing node's distribution or formula.",
        "input_schema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Label of the node to update"},
                "distribution": {"type": "object"},
                "formula": {"type": "string"},
            },
            "required": ["label"],
        },
    },
    {
        "name": "get_graph_summary",
        "description": (
            "Returns counts plus each node's label and type (reflects nodes you added this session). "
            "Use before wiring edges or formulas to confirm exact labels."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "run_simulation",
        "description": "Run a Monte Carlo simulation on the current graph.",
        "input_schema": {
            "type": "object",
            "properties": {
                "n_iterations": {
                    "type": "integer",
                    "description": "Number of iterations (default 10000)",
                    "default": 10000,
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_results",
        "description": "Get simulation results for a specific node (P10/P50/P90, mean, std).",
        "input_schema": {
            "type": "object",
            "properties": {
                "node_label": {"type": "string", "description": "Label of the node to get results for"},
            },
            "required": ["node_label"],
        },
    },
]
