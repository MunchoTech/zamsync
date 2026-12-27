"""What the data costs when it is bought as prepaid bundles.

A flat price per GB assumes you pay only for what you use. Prepaid bundles
have a fixed size and an expiry, so a phone that syncs 5 MB in two weeks may
still have to buy many small bundles, or one large one it never finishes.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Bundle:
    name: str
    mb: float
    price: float
    valid_days: float

    def __post_init__(self) -> None:
        if self.mb <= 0 or self.valid_days <= 0 or self.price < 0:
            raise ValueError(f"bundle {self.name!r} needs a positive size and validity")


def load_bundles(path: str | Path) -> tuple[str, list[Bundle]]:
    """Read (currency, bundles) from JSON; see data/bundles.example.json."""
    d = json.loads(Path(path).read_text())
    return d["currency"], [Bundle(b["name"], b["mb"], b["price"], b["valid_days"]) for b in d["bundles"]]


def bundle_cost(mb: float, days: float, bundles: list[Bundle]) -> tuple[float, Bundle]:
    """Cheapest way for one phone to cover `mb` over `days` with one bundle type.

    You need enough bundles for the volume AND enough to stay covered until
    the end, so the count is whichever is larger. Assumes usage is spread
    evenly and that bundle types are not mixed.
    """
    if not bundles:
        raise ValueError("need at least one bundle")

    def total(b: Bundle) -> float:
        return max(math.ceil(mb / b.mb), math.ceil(days / b.valid_days)) * b.price

    best = min(bundles, key=total)
    return total(best), best
