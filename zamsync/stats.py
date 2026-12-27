"""Uncertainty for the comparisons: how sure are we that one design beats another?"""

from __future__ import annotations

import random
import statistics
from typing import Sequence


def bootstrap_ci(values: Sequence[float], confidence: float = 0.95, resamples: int = 2000,
                 seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap interval for the median.

    Draw a same-sized sample with replacement, take its median, repeat, and
    keep the middle `confidence` share of those medians. With only a handful
    of values the interval is rough, so use more seeds for final results.
    """
    if not values:
        raise ValueError("need at least one value")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    rng = random.Random(seed)
    medians = sorted(statistics.median(rng.choices(values, k=len(values))) for _ in range(resamples))
    tail = (1 - confidence) / 2
    return medians[int(tail * (resamples - 1))], medians[int((1 - tail) * (resamples - 1))]


def paired_differences(rows: list[dict], source: str, method: str, sched_a: str, sched_b: str,
                       metric: str) -> list[float]:
    """metric(sched_a) - metric(sched_b), matched by seed.

    Both schedules saw the same trace and workload for a given seed, so
    subtracting within a seed removes the luck of an easy or hard trace.
    """
    def by_seed(sched: str) -> dict:
        return {r["seed"]: r[metric] for r in rows
                if (r["source"], r["method"], r["scheduler"]) == (source, method, sched)}
    a, b = by_seed(sched_a), by_seed(sched_b)
    return [a[s] - b[s] for s in sorted(a.keys() & b.keys())]
