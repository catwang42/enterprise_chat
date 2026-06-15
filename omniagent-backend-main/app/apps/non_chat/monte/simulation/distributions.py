"""Registry of probability distributions backed by scipy.stats."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import stats


@dataclass
class DistributionParam:
    name: str
    label: str
    description: str
    default: float
    min: float | None = None
    max: float | None = None
    hint: str = ""


@dataclass
class DistributionDef:
    name: str
    label: str
    family: str
    description: str
    params: list[DistributionParam]
    scipy_name: str


def _p(name, label, desc, default, min=None, max=None, hint="") -> DistributionParam:
    return DistributionParam(name, label, desc, default, min, max, hint)


DISTRIBUTIONS: list[DistributionDef] = [
    # ── Continuous ────────────────────────────────────────────────────────────
    DistributionDef("norm", "Normal", "Continuous",
                    "Bell curve. Defined by mean and standard deviation.",
                    [_p("loc", "Mean (μ)", "Central value", 0,
                        hint="Your best estimate — the centre of the bell curve"),
                     _p("scale", "Std Dev (σ)", "Spread", 1, min=0.0001,
                        hint="How spread out values are. ~68% fall within ±1σ of the mean")],
                    "norm"),
    DistributionDef("t", "Student's t", "Continuous",
                    "Like Normal but with heavier tails. Useful for small samples.",
                    [_p("df", "Degrees of freedom", "Shape parameter", 10, min=1,
                        hint="Lower = heavier tails. Use ~(sample size − 1) if calibrating from data"),
                     _p("loc", "Location", "Shift", 0,
                        hint="Centre of the distribution"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Controls the width — similar to standard deviation")],
                    "t"),
    DistributionDef("laplace", "Laplace", "Continuous",
                    "Double exponential. Heavier tails than Normal.",
                    [_p("loc", "Location", "Peak", 0,
                        hint="The most likely value — the sharp peak of the curve"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Larger = wider spread with heavier tails than Normal")],
                    "laplace"),
    DistributionDef("cauchy", "Cauchy", "Continuous",
                    "Extremely heavy tails; mean/variance undefined.",
                    [_p("loc", "Location", "Peak", 0,
                        hint="The peak of the curve — but the mean is mathematically undefined"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Half-width at half-maximum. Larger = much wider tails")],
                    "cauchy"),
    DistributionDef("lognorm", "Log-Normal", "Continuous",
                    "Multiplicative process. Always positive; right-skewed.",
                    [_p("s", "Sigma (σ)", "Shape (log scale std dev)", 0.5, min=0.0001,
                        hint="Spread in log-space. 0.5 = moderate skew, >1 = very heavy right tail"),
                     _p("loc", "Shift", "Minimum bound", 0,
                        hint="Shifts the entire distribution right. Usually leave at 0"),
                     _p("scale", "Scale (eˢ⁻μ)", "Geometric mean", 1, min=0.0001,
                        hint="The median of the distribution in real-world units")],
                    "lognorm"),
    DistributionDef("expon", "Exponential", "Continuous",
                    "Time between Poisson events. Memoryless.",
                    [_p("loc", "Start", "Minimum value", 0,
                        hint="The earliest possible value. Usually 0 for wait times"),
                     _p("scale", "Mean (1/λ)", "Average gap", 1, min=0.0001,
                        hint="Average time between events. e.g. 5 = one event every 5 units")],
                    "expon"),
    DistributionDef("gamma", "Gamma", "Continuous",
                    "Generalises Exponential. Sum of k exponentials.",
                    [_p("a", "Shape (k)", "Number of events", 2, min=0.0001,
                        hint="How many stages/events. k=1 is Exponential; higher = more bell-shaped"),
                     _p("loc", "Shift", "Minimum value", 0,
                        hint="Shifts the distribution right. Usually leave at 0"),
                     _p("scale", "Scale (θ)", "Rate inverse", 1, min=0.0001,
                        hint="Average duration of each stage. Mean = shape × scale")],
                    "gamma"),
    DistributionDef("weibull_min", "Weibull", "Continuous",
                    "Reliability/failure analysis. Flexible shape.",
                    [_p("c", "Shape (k)", "Controls tail", 1.5, min=0.0001,
                        hint="<1 = early failures, 1 = constant rate (Exponential), >1 = wear-out"),
                     _p("loc", "Shift", "Minimum", 0,
                        hint="Minimum possible lifetime. Usually 0"),
                     _p("scale", "Scale (λ)", "Characteristic life", 1, min=0.0001,
                        hint="~63% of items fail by this time")],
                    "weibull_min"),
    DistributionDef("pareto", "Pareto", "Continuous",
                    "Power law. Models 80/20 effects.",
                    [_p("b", "Shape (α)", "Tail index", 2, min=0.0001,
                        hint="Lower = heavier tail. α≤2 means infinite variance (extreme outliers)"),
                     _p("loc", "Shift", "Minimum - 1", 0,
                        hint="Usually leave at 0 — adjusts the starting point"),
                     _p("scale", "Scale", "Minimum value", 1, min=0.0001,
                        hint="The smallest possible value in the distribution")],
                    "pareto"),
    DistributionDef("chi2", "Chi-Squared", "Continuous",
                    "Sum of squared normal variables.",
                    [_p("df", "Degrees of freedom", "Shape", 5, min=1,
                        hint="More df = more symmetric and bell-shaped. Mean = df"),
                     _p("loc", "Shift", "Location", 0,
                        hint="Shifts the whole distribution. Usually 0"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Multiplies all values. Usually 1")],
                    "chi2"),
    DistributionDef("f", "F-Distribution", "Continuous",
                    "Ratio of chi-squared variables. Used in ANOVA.",
                    [_p("dfn", "df numerator", "Shape 1", 5, min=1,
                        hint="Degrees of freedom for the numerator chi-squared"),
                     _p("dfd", "df denominator", "Shape 2", 10, min=1,
                        hint="Degrees of freedom for the denominator. Larger = tighter peak")],
                    "f"),
    # ── Bounded ───────────────────────────────────────────────────────────────
    DistributionDef("uniform", "Uniform", "Bounded",
                    "Equal probability in [min, max].",
                    [_p("loc", "Min", "Lower bound", 0,
                        hint="The lowest possible value — every value above this is equally likely"),
                     _p("scale", "Width (max − min)", "Range width", 10, min=0.0001,
                        hint="How wide the range is. Max = Min + Width")],
                    "uniform"),
    DistributionDef("triang", "Triangular", "Bounded",
                    "Expert estimates: min, most likely, max. Classic PERT input.",
                    [_p("c", "Mode fraction", "(mode−min)/(max−min)", 0.5, min=0, max=1,
                        hint="Where the peak sits as a fraction of the range. 0.5 = centred"),
                     _p("loc", "Min", "Lower bound", 0,
                        hint="The absolute lowest possible value"),
                     _p("scale", "Width", "max − min", 10, min=0.0001,
                        hint="Range width. Max = Min + Width")],
                    "triang"),
    DistributionDef("beta", "Beta", "Bounded",
                    "Flexible [0,1] distribution. Models proportions/probabilities.",
                    [_p("a", "Alpha (α)", "Shape 1", 2, min=0.0001,
                        hint="Higher α pulls the peak toward 1. Think of it as 'successes + 1'"),
                     _p("b", "Beta (β)", "Shape 2", 5, min=0.0001,
                        hint="Higher β pulls the peak toward 0. Think of it as 'failures + 1'"),
                     _p("loc", "Min", "Lower bound", 0,
                        hint="Shifts the range. 0 for a standard 0-to-1 proportion"),
                     _p("scale", "Width", "max − min", 1, min=0.0001,
                        hint="Range width. 1 for 0-to-1; use 100 for percentages")],
                    "beta"),
    DistributionDef("betaprime", "Beta Prime", "Bounded",
                    "Ratio of Beta variables. Positive support.",
                    [_p("a", "Alpha", "Shape 1", 2, min=0.0001,
                        hint="Controls the left side of the curve"),
                     _p("b", "Beta", "Shape 2", 5, min=0.0001,
                        hint="Higher = thinner right tail")],
                    "betaprime"),
    DistributionDef("arcsine", "Arcsine", "Bounded",
                    "U-shaped on [0,1]. Models proportions near 0 or 1.",
                    [_p("loc", "Min", "Lower bound", 0,
                        hint="Left edge of the U-shape"),
                     _p("scale", "Width", "Range", 1, min=0.0001,
                        hint="Span of the distribution. Values cluster near the edges")],
                    "arcsine"),
    DistributionDef("pert", "PERT", "Bounded",
                    "Project management staple. min, most likely, max + lambda shape.",
                    [_p("min", "Min", "Lower bound", 0,
                        hint="Best-case scenario — the absolute lowest possible value"),
                     _p("mode", "Most Likely", "Peak value", 5,
                        hint="Your best guess — the value you would bet on"),
                     _p("max", "Max", "Upper bound", 10,
                        hint="Worst-case scenario — the absolute highest possible value"),
                     _p("lam", "Lambda (λ)", "Shape (4 = standard PERT)", 4, min=0.0001,
                        hint="How confident you are in 'Most Likely'. Higher = tighter peak. 4 is standard")],
                    "_pert"),
    # ── Discrete ──────────────────────────────────────────────────────────────
    DistributionDef("poisson", "Poisson", "Discrete",
                    "Count of events in fixed interval.",
                    [_p("mu", "Rate (λ)", "Average rate", 5, min=0,
                        hint="Average number of events per interval. e.g. 5 tickets/day"),
                     _p("loc", "Shift", "Offset", 0,
                        hint="Shifts all counts. Usually 0")],
                    "poisson"),
    DistributionDef("binom", "Binomial", "Discrete",
                    "Number of successes in n trials.",
                    [_p("n", "Trials (n)", "Number of trials", 10, min=1,
                        hint="Total number of independent attempts. e.g. 100 users"),
                     _p("p", "Probability (p)", "Success chance", 0.5, min=0, max=1,
                        hint="Chance of success on each trial. 0.5 = coin flip")],
                    "binom"),
    DistributionDef("nbinom", "Negative Binomial", "Discrete",
                    "Trials until r successes. Models overdispersed counts.",
                    [_p("n", "Successes (r)", "Target count", 5, min=1,
                        hint="How many successes you need before stopping"),
                     _p("p", "Probability (p)", "Success chance", 0.5, min=0.0001, max=0.9999,
                        hint="Chance of success per trial. Lower p = more trials needed")],
                    "nbinom"),
    DistributionDef("geom", "Geometric", "Discrete",
                    "Trials until first success.",
                    [_p("p", "Probability (p)", "Success chance", 0.3, min=0.0001, max=1,
                        hint="Chance of success each try. Mean trials = 1/p")],
                    "geom"),
    DistributionDef("hypergeom", "Hypergeometric", "Discrete",
                    "Sampling without replacement.",
                    [_p("M", "Population (N)", "Total population", 100, min=1,
                        hint="Total number of items in the pool"),
                     _p("n", "Sample size (n)", "Draws", 20, min=1,
                        hint="How many items you draw from the pool"),
                     _p("N", "Success states (K)", "Successes in population", 30, min=0,
                        hint="How many 'good' items exist in the total population")],
                    "hypergeom"),
    # ── Extreme Value ─────────────────────────────────────────────────────────
    DistributionDef("gumbel_r", "Gumbel (right)", "Extreme Value",
                    "Maximum of many samples. Right-skewed.",
                    [_p("loc", "Location", "Mode", 0,
                        hint="The most likely maximum value"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="How spread out the extremes are")],
                    "gumbel_r"),
    DistributionDef("gumbel_l", "Gumbel (left)", "Extreme Value",
                    "Minimum of many samples. Left-skewed.",
                    [_p("loc", "Location", "Mode", 0,
                        hint="The most likely minimum value"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="How spread out the extremes are")],
                    "gumbel_l"),
    DistributionDef("genextreme", "GEV", "Extreme Value",
                    "Generalised Extreme Value. Unifies Gumbel, Fréchet, Weibull.",
                    [_p("c", "Shape (ξ)", "Tail index", 0,
                        hint="0 = Gumbel, >0 = heavier tail (Fréchet), <0 = bounded tail (Weibull)"),
                     _p("loc", "Location", "Shift", 0,
                        hint="Centre of the distribution"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Width of the distribution")],
                    "genextreme"),
    # ── Finance / Other ───────────────────────────────────────────────────────
    DistributionDef("levy", "Lévy", "Finance",
                    "Stable distribution with α=0.5. Extremely heavy tail.",
                    [_p("loc", "Location", "Shift", 0,
                        hint="Minimum possible value"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Controls how far the heavy tail extends")],
                    "levy"),
    DistributionDef("loguniform", "Log-Uniform", "Finance",
                    "Uniform on log scale. Orders-of-magnitude uncertainty.",
                    [_p("a", "Low (log₁₀)", "Log of minimum", 0,
                        hint="Lower bound as a power of 10. e.g. 0 = values start at 1"),
                     _p("b", "High (log₁₀)", "Log of maximum", 2,
                        hint="Upper bound as a power of 10. e.g. 2 = values up to 100")],
                    "loguniform"),
    DistributionDef("halfnorm", "Half-Normal", "Finance",
                    "Positive half of a Normal.",
                    [_p("loc", "Shift", "Location", 0,
                        hint="Minimum possible value. Usually 0"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Controls spread — like standard deviation but only the positive side")],
                    "halfnorm"),
    DistributionDef("logistic", "Logistic", "Finance",
                    "Similar to Normal but heavier tails. CDF is sigmoid.",
                    [_p("loc", "Mean", "Location", 0,
                        hint="Centre of the S-curve — the 50th percentile"),
                     _p("scale", "Scale", "Spread", 1, min=0.0001,
                        hint="Larger = heavier tails. Variance = (π² × scale²) / 3")],
                    "logistic"),
]

DIST_MAP: dict[str, DistributionDef] = {d.name: d for d in DISTRIBUTIONS}


_PARAM_ALIASES: dict[str, dict[str, str]] = {
    "poisson": {"lam": "mu", "lambda": "mu", "rate": "mu"},
    "expon": {"lam": "scale", "lambda": "scale", "rate": "scale"},
    "binom": {"prob": "p"},
    "nbinom": {"prob": "p"},
    "geom": {"prob": "p"},
    "norm": {"mean": "loc", "std": "scale", "mu": "loc", "sigma": "scale"},
    "lognorm": {"sigma": "s"},
    "gamma": {"shape": "a", "k": "a", "theta": "scale"},
    "beta": {"alpha": "a", "beta": "b"},
}


def _normalise_params(dist_name: str, params: dict[str, float]) -> dict[str, float]:
    aliases = _PARAM_ALIASES.get(dist_name, {})
    if not aliases:
        return params
    result: dict[str, float] = {}
    for k, v in params.items():
        canonical = aliases.get(k, k)
        if canonical not in result:
            result[canonical] = v
    return result


def sample(dist_name: str, params: dict[str, float], size: int, rng: np.random.Generator) -> np.ndarray:
    """Draw `size` samples from the named distribution."""
    raw = {k: v for k, v in params.items() if k != "name"}

    if dist_name == "pert":
        return _sample_pert(raw, size, rng)

    dist_def = DIST_MAP.get(dist_name)
    if not dist_def:
        raise ValueError(f"Unknown distribution: {dist_name}")

    clean = _normalise_params(dist_name, raw)
    valid_names = {p.name for p in dist_def.params}
    filtered = {k: v for k, v in clean.items() if k in valid_names}

    scipy_dist = getattr(stats, dist_def.scipy_name)
    return scipy_dist.rvs(**filtered, size=size, random_state=rng)


def _sample_pert(params: dict[str, float], size: int, rng: np.random.Generator) -> np.ndarray:
    """PERT via Beta transformation: Beta(α, β) scaled to [min, max]."""
    a = float(params.get("min", 0))
    b_val = float(params.get("max", 10))
    c = float(params.get("mode", (a + b_val) / 2))
    lam = float(params.get("lam", params.get("lambda", 4)))

    if b_val <= a:
        return np.full(size, a)

    c = np.clip(c, a, b_val)

    mu = (a + lam * c + b_val) / (lam + 2)

    denom = (c - mu) * (b_val - a)
    if abs(denom) < 1e-12 or abs(mu - a) < 1e-12:
        alpha = 1.0 + lam / 2
        beta_param = alpha
    else:
        alpha = (mu - a) * (2 * c - a - b_val) / denom
        beta_param = alpha * (b_val - mu) / (mu - a)

    alpha = max(alpha, 0.0001)
    beta_param = max(beta_param, 0.0001)
    raw = stats.beta.rvs(alpha, beta_param, size=size, random_state=rng)
    return a + raw * (b_val - a)


def list_distributions() -> list[dict]:
    """Serialise all distributions for the API."""
    result = []
    for d in DISTRIBUTIONS:
        result.append({
            "name": d.name,
            "label": d.label,
            "family": d.family,
            "description": d.description,
            "params": [
                {
                    "name": p.name,
                    "label": p.label,
                    "description": p.description,
                    "default": p.default,
                    "min": p.min,
                    "max": p.max,
                    "hint": p.hint,
                }
                for p in d.params
            ],
        })
    return result
