"""Synthetic field work: two community health workers sharing a household register.

Both phones start with the same register of households. During working hours
each worker registers new households and updates visit fields on existing
ones. Popular households get edited by both workers, so the two phones
sometimes change the same record while offline, which is where sync designs
differ in correctness.

All rates are ASSUMPTIONS; interview someone who runs field data collection
and set them from what they tell you.
"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, field

from .crdt import Entry

DAY = 86_400.0

FIELDS = [
    "head_name", "village", "gps", "household_size", "visit_date", "visit_type",
    "bp", "temp_c", "weight_kg", "referral", "notes", "next_visit",
]


@dataclass(frozen=True, slots=True)
class Write:
    t: float
    dev: str
    record: str
    values: tuple[tuple[str, str], ...]   # (field, value) pairs written together
    kind: str                             # "create" or "edit"

    def entries(self) -> list[Entry]:
        return [Entry(self.record, f, v, self.t, self.dev) for f, v in self.values]


@dataclass(frozen=True, slots=True)
class Photo:
    t: float
    dev: str
    id: str
    size: int      # bytes


@dataclass
class Workload:
    seed_entries: list[Entry]
    writes: list[Write]
    devices: tuple[str, ...]
    photos: list[Photo] = field(default_factory=list)

    @property
    def field_writes(self) -> int:
        return sum(len(w.values) for w in self.writes)


def _value(rng: random.Random, field: str) -> str:
    if field == "head_name":
        return rng.choice(["Mwansa", "Chanda", "Banda", "Phiri", "Mulenga", "Zulu", "Tembo", "Lungu"]) + \
            " " + rng.choice(["Esther", "John", "Grace", "Peter", "Mary", "Joseph", "Ruth", "Moses"])
    if field == "village":
        return rng.choice(["Kanyama", "Chawama", "Matero", "Mtendere", "Garden", "Chipata", "Bauleni"])
    if field == "gps":
        return f"{-15.3 - rng.random() * 0.2:.5f},{28.2 + rng.random() * 0.3:.5f}"
    if field == "household_size":
        return str(rng.randint(1, 12))
    if field in ("visit_date", "next_visit"):
        return f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    if field == "visit_type":
        return rng.choice(["routine", "antenatal", "child_growth", "tb_followup", "referral_check"])
    if field == "bp":
        return f"{rng.randint(95, 160)}/{rng.randint(60, 100)}"
    if field == "temp_c":
        return f"{rng.uniform(35.8, 39.5):.1f}"
    if field == "weight_kg":
        return f"{rng.uniform(3, 95):.1f}"
    if field == "referral":
        return rng.choice(["none", "clinic", "hospital"])
    # notes: free text, sometimes long
    n = rng.choice([0, 0, 20, 40, 120])
    return "".join(rng.choice(string.ascii_lowercase + "     ") for _ in range(n)).strip()


def generate(days: int = 14, seed: int = 0, devices: tuple[str, ...] = ("A", "B"),
             shared_records: int = 300, creates_per_day: float = 15.0, edits_per_day: float = 30.0,
             work_start_h: float = 7.5, work_end_h: float = 17.5,
             photos_per_day: float = 0.0) -> Workload:
    rng = random.Random(seed)

    seed_entries = []
    for i in range(shared_records):
        rid = f"HH-{i:05d}"
        for f in FIELDS:
            seed_entries.append(Entry(rid, f, _value(rng, f), 0.0, "seed"))

    # Popularity of shared households: a few are visited a lot (Zipf-like).
    shared_ids = [f"HH-{i:05d}" for i in range(shared_records)]
    weights = [1.0 / (rank + 1) ** 1.1 for rank in range(shared_records)]
    rng.shuffle(shared_ids)

    writes: list[Write] = []
    for dev in devices:
        created: list[tuple[float, str]] = []
        counter = 0
        for d in range(days):
            if d % 7 == 6:          # ASSUMPTION: no field work on Sundays
                continue
            start = d * DAY + work_start_h * 3600
            end = d * DAY + work_end_h * 3600
            events = [(rng.uniform(start, end), "create") for _ in range(_poisson(rng, creates_per_day))]
            events += [(rng.uniform(start, end), "edit") for _ in range(_poisson(rng, edits_per_day))]
            for t, kind in sorted(events):
                if kind == "create":
                    rid = f"{dev}-{counter:05d}"
                    counter += 1
                    created.append((t, rid))
                    writes.append(Write(t, dev, rid, tuple((f, _value(rng, f)) for f in FIELDS), "create"))
                else:
                    own = [r for (tc, r) in created if tc < t]
                    if own and rng.random() < 0.25:
                        rid = rng.choice(own)
                    else:
                        rid = rng.choices(shared_ids, weights)[0]
                    fields = rng.sample(FIELDS[4:], k=rng.randint(1, 3))   # visit fields change most
                    writes.append(Write(t, dev, rid, tuple((f, _value(rng, f)) for f in fields), "edit"))
    writes.sort(key=lambda w: (w.t, w.dev))
    photos = _photos(days, seed, devices, photos_per_day, work_start_h, work_end_h)
    return Workload(seed_entries, writes, devices, photos)


def _photos(days: int, seed: int, devices: tuple[str, ...], per_day: float,
            work_start_h: float, work_end_h: float) -> list[Photo]:
    """Uses its own random stream, so adding photos never changes the form writes."""
    rng = random.Random(f"photos-{seed}")
    out: list[Photo] = []
    for dev in devices:
        for d in range(days):
            if per_day <= 0 or d % 7 == 6:
                continue
            for _ in range(_poisson(rng, per_day)):
                t = d * DAY + rng.uniform(work_start_h, work_end_h) * 3600
                # ASSUMPTION: photos compressed by the app to 150-400 kB.
                out.append(Photo(t, dev, f"{dev}-P{len(out):05d}", rng.randint(150_000, 400_000)))
    return sorted(out, key=lambda p: (p.t, p.dev))


def _poisson(rng: random.Random, lam: float) -> int:
    # Knuth's method; fine for the small rates used here.
    import math
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def expected_final(workload: Workload) -> dict[tuple[str, str], tuple[float, str, str]]:
    """Ground truth under field-level LWW: the highest-version write for every key."""
    best: dict[tuple[str, str], tuple[float, str, str]] = {}
    for e in workload.seed_entries:
        best[e.key] = (e.ts, e.dev, e.value)
    for w in workload.writes:
        for e in w.entries():
            cur = best.get(e.key)
            if cur is None or (e.ts, e.dev) > (cur[0], cur[1]):
                best[e.key] = (e.ts, e.dev, e.value)
    return best
