"""Metric 4: High-resolution monotonic wall-clock latency percentiles."""

from __future__ import annotations

import math
import statistics
from typing import Any


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def summarize_latencies(samples_ms: list[float]) -> dict[str, Any]:
    if not samples_ms:
        return {
            "sample_count": 0,
            "avg_ms": None,
            "median_ms": None,
            "p90_ms": None,
            "p95_ms": None,
            "min_ms": None,
            "max_ms": None,
        }
    vals = sorted(float(v) for v in samples_ms)
    return {
        "sample_count": len(vals),
        "avg_ms": round(statistics.fmean(vals), 2),
        "median_ms": round(statistics.median(vals), 2),
        "p90_ms": round(_percentile(vals, 90), 2),
        "p95_ms": round(_percentile(vals, 95), 2),
        "min_ms": round(vals[0], 2),
        "max_ms": round(vals[-1], 2),
    }
