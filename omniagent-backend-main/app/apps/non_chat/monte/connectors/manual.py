"""Manual data entry connector: accepts a list of values directly."""
from __future__ import annotations


def fetch(config: dict) -> dict:
    """config: {values: [1.2, 3.4, ...], column: 'optional label'}"""
    values = config.get("values", [])
    if not values:
        return {"column": [], "stats": {}}

    import numpy as np
    arr = [float(v) for v in values if v is not None]
    return {
        "column": arr,
        "stats": {
            "count": len(arr),
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "min": float(np.min(arr)),
            "max": float(np.max(arr)),
        },
    }
