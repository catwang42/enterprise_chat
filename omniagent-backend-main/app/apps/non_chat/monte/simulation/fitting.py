"""Distribution fitting: given an array of observed values, rank distributions by AIC."""
from __future__ import annotations

import numpy as np
from scipy import stats


CANDIDATE_DISTRIBUTIONS = [
    "norm", "lognorm", "expon", "gamma", "beta", "weibull_min",
    "triang", "uniform", "logistic", "pareto", "gumbel_r",
]


def fit(data: list[float], top_n: int = 5) -> list[dict]:
    """Fit distributions to data and return ranked results.

    Returns list of {name, params, aic, ks_statistic, ks_pvalue}.
    """
    arr = np.asarray(data, dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) < 3:
        return []

    results = []
    for dist_name in CANDIDATE_DISTRIBUTIONS:
        try:
            dist = getattr(stats, dist_name)
            fit_params = dist.fit(arr)
            log_lik = np.sum(dist.logpdf(arr, *fit_params))
            k = len(fit_params)
            aic = 2 * k - 2 * log_lik
            ks_stat, ks_p = stats.kstest(arr, dist_name, args=fit_params)
            results.append({
                "name": dist_name,
                "params": _params_to_dict(dist_name, fit_params),
                "aic": float(aic),
                "ks_statistic": float(ks_stat),
                "ks_pvalue": float(ks_p),
            })
        except Exception:
            continue

    results.sort(key=lambda x: x["aic"])
    return results[:top_n]


def _params_to_dict(dist_name: str, fit_params: tuple) -> dict:
    dist = getattr(stats, dist_name)
    shapes = dist.shapes.split(", ") if dist.shapes else []
    param_names = shapes + ["loc", "scale"]
    return {name: float(val) for name, val in zip(param_names, fit_params)}
