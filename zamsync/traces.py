"""Connectivity traces: what the network looked like, minute by minute.

A trace is a list of contiguous segments. Each segment has a state:
  up        the phone is connected and data flows
  degraded  the phone shows a connection, but data barely flows
            (for example a tower on generator with a congested backhaul)
  down      no usable connection

Two ways to get a trace:
  1. from_probes(): convert the JSONL written by logger/probe.py (real data).
  2. synthesize(): generate a synthetic trace from the assumptions below.

Synthetic traces are a stand-in until you have real ones. Every number marked
ASSUMPTION is a placeholder for you to replace with your own measurements.

Command line:
  python -m zamsync.traces synth --kind loadshedding --days 14 --seed 1 --out data/synthetic
  python -m zamsync.traces convert --probes my_mtn.jsonl --out data/real/mtn.csv
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import random
import statistics
from dataclasses import dataclass, field
from pathlib import Path

DAY = 86_400.0
MINUTE = 60.0
STATES = ("up", "degraded", "down")


@dataclass(slots=True)
class Segment:
    start: float
    end: float
    state: str
    rtt_ms: float
    down_kbps: float
    up_kbps: float
    loss: float


@dataclass
class Trace:
    segments: list[Segment]
    label: str = ""
    _starts: list[float] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        self.segments.sort(key=lambda s: s.start)
        self._starts = [s.start for s in self.segments]

    @property
    def duration(self) -> float:
        return self.segments[-1].end if self.segments else 0.0

    def index_at(self, t: float) -> int:
        i = bisect.bisect_right(self._starts, t) - 1
        return max(0, min(i, len(self.segments) - 1))

    def at(self, t: float) -> Segment:
        return self.segments[self.index_at(t)]

    def connected(self, t: float) -> bool:
        """What the phone's OS reports: true for 'up' and for 'degraded'."""
        if t >= self.duration:
            return False
        return self.at(t).state != "down"

    def share(self, state: str) -> float:
        total = sum(s.end - s.start for s in self.segments if s.state == state)
        return total / self.duration if self.duration else 0.0

    # ----------------------------------------------------------- persistence
    def save_csv(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["start_s", "end_s", "state", "rtt_ms", "down_kbps", "up_kbps", "loss"])
            for s in self.segments:
                w.writerow([f"{s.start:.0f}", f"{s.end:.0f}", s.state, f"{s.rtt_ms:.0f}",
                            f"{s.down_kbps:.0f}", f"{s.up_kbps:.0f}", f"{s.loss:.4f}"])

    @classmethod
    def load_csv(cls, path: str | Path) -> "Trace":
        segs = []
        with Path(path).open() as fh:
            for row in csv.DictReader(fh):
                segs.append(Segment(float(row["start_s"]), float(row["end_s"]), row["state"],
                                    float(row["rtt_ms"]), float(row["down_kbps"]),
                                    float(row["up_kbps"]), float(row["loss"])))
        return cls(segs, label=Path(path).stem)


def outage_stats(trace: Trace) -> dict:
    """How often the network drops and for how long.

    Two networks can both be down 10% of the time, one in short blips and one
    in day-long blackouts. Share alone hides that, so this counts outages.
    Back-to-back 'down' segments are one outage.
    """
    spans: list[list[float]] = []
    for s in trace.segments:
        if s.state != "down":
            continue
        if spans and s.start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], s.end)
        else:
            spans.append([s.start, s.end])
    minutes = [(end - start) / MINUTE for start, end in spans]
    days = trace.duration / DAY
    return {
        "outages": len(minutes),
        "per_day": len(minutes) / days if days else 0.0,
        "median_min": statistics.median(minutes) if minutes else 0.0,
        "longest_min": max(minutes, default=0.0),
        "down_share": trace.share("down"),
    }


def describe(trace: Trace) -> str:
    o = outage_stats(trace)
    return (f"{trace.label}: up {trace.share('up'):.0%}, degraded {trace.share('degraded'):.0%}, "
            f"down {o['down_share']:.0%}; {o['outages']} outages ({o['per_day']:.1f} per day), "
            f"median {o['median_min']:.0f} min, longest {o['longest_min']:.0f} min")


@dataclass
class Schedule:
    """Load-shedding blocks as the utility PUBLISHED them (not what happened)."""
    blocks: list[tuple[float, float]] = field(default_factory=list)
    backup_hours: float = 4.0
    source: str = "none"

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(
            {"blocks": self.blocks, "backup_hours": self.backup_hours, "source": self.source}, indent=1))

    @classmethod
    def load(cls, path: str | Path | None) -> "Schedule":
        if not path or not Path(path).exists():
            return cls()
        d = json.loads(Path(path).read_text())
        return cls([tuple(b) for b in d["blocks"]], d.get("backup_hours", 4.0), d.get("source", "file"))


# ---------------------------------------------------------------------------
# Synthetic traces
# ---------------------------------------------------------------------------

# ASSUMPTION: base network quality per area type. Replace with your logger data.
PROFILES = {
    "urban": dict(rtt=70, down=8000, up=2500, loss=0.002,
                  drop_p=0.002, drop_min=(1, 5), degr_p=0.001, degr_min=(3, 15)),
    "periurban": dict(rtt=140, down=2000, up=600, loss=0.01,
                      drop_p=0.006, drop_min=(2, 20), degr_p=0.004, degr_min=(5, 30)),
}
DEGRADED = dict(rtt=900, down=120, up=40, loss=0.12)   # ASSUMPTION


def _shedding_blocks(days: int, hours_per_day: float) -> list[tuple[float, float]]:
    """Two equal blocks a day, rotating start times, each kept inside its day.

    Mirrors the 2024 pattern of 'N hours a day, staggered in two periods'.
    """
    length = min(hours_per_day / 2.0, 10.0)
    offsets = [0.0, (12.0 - length) / 2.0, 12.0 - length]
    blocks = []
    for d in range(days):
        o = offsets[d % 3]
        for start_h in (o, o + 12.0):
            blocks.append((d * DAY + start_h * 3600.0, d * DAY + (start_h + length) * 3600.0))
    return blocks


def _merge_intervals(iv: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def synthesize(kind: str, days: int = 14, seed: int = 0, shedding_hours: float = 12.0,
               backup_hours: float = 4.0, generator_share: float = 0.3) -> tuple[Trace, Schedule]:
    """Generate a minute-resolution synthetic trace.

    kind: 'urban', 'periurban' or 'loadshedding' (periurban base plus grid outages).
    backup_hours: tower battery runtime. 4 h is the maximum GSMAZ reported for
        Zambian towers in July 2024; real sites may last less.
    generator_share: ASSUMPTION, share of outages where the tower falls back to
        a generator (shown as 'degraded') instead of going dark.
    """
    rng = random.Random(seed * 7919 + {"urban": 1, "periurban": 2, "loadshedding": 3}[kind])
    base = PROFILES["periurban" if kind == "loadshedding" else kind]
    n = int(days * DAY / MINUTE)

    # Grid power: published schedule, then what actually happened.
    published: list[tuple[float, float]] = []
    grid_off = [False] * n
    if kind == "loadshedding":
        published = _shedding_blocks(days, shedding_hours)
        actual = []
        for a, b in published:
            # ASSUMPTION: real start/end drift from the published times.
            actual.append((a + rng.gauss(0, 15 * MINUTE), b + rng.gauss(0, 20 * MINUTE)))
        for d in range(days):
            if rng.random() < 0.15:  # ASSUMPTION: unscheduled outage on 15% of days
                s = d * DAY + rng.uniform(0, DAY)
                actual.append((s, s + rng.uniform(1, 3) * 3600))
        for a, b in _merge_intervals(actual):
            for m in range(max(0, int(a // MINUTE)), min(n, int(b // MINUTE))):
                grid_off[m] = True

    segs: list[Segment] = []
    battery = 1.0
    recharge_hours = backup_hours * 1.5          # ASSUMPTION: charging is slower than draining
    on_generator = False
    drop_left = degr_left = 0
    for m in range(n):
        t = m * MINUTE
        hour = (t % DAY) / 3600.0
        diurnal = 0.55 if 19 <= hour < 22 else (1.3 if hour < 6 else 1.0)  # ASSUMPTION: evening congestion

        # Tower power (only matters for 'loadshedding').
        tower = "grid"
        if grid_off[m]:
            if m == 0 or not grid_off[m - 1]:
                on_generator = rng.random() < generator_share
            battery = max(0.0, battery - 1.0 / (backup_hours * 60.0))
            tower = "battery" if battery > 0 else ("generator" if on_generator else "dead")
        else:
            battery = min(1.0, battery + 1.0 / (recharge_hours * 60.0))

        # Random short failures that happen regardless of power.
        if drop_left == 0 and rng.random() < base["drop_p"]:
            drop_left = rng.randint(*base["drop_min"])
        if degr_left == 0 and rng.random() < base["degr_p"]:
            degr_left = rng.randint(*base["degr_min"])

        if tower == "dead" or drop_left > 0:
            state = "down"
        elif tower == "generator" or degr_left > 0:
            state = "degraded"
        else:
            state = "up"
        drop_left = max(0, drop_left - 1)
        degr_left = max(0, degr_left - 1)

        if state == "degraded":
            p = DEGRADED
            rtt, down, up, loss = p["rtt"], p["down"], p["up"], p["loss"]
        else:
            congest = 0.6 if tower == "battery" else 1.0  # neighbours down, load shifts here
            rtt = base["rtt"] * math.exp(rng.gauss(0, 0.25)) / congest ** 0.5
            down = base["down"] * diurnal * congest * math.exp(rng.gauss(0, 0.45))
            up = base["up"] * diurnal * congest * math.exp(rng.gauss(0, 0.45))
            loss = base["loss"] + (0.005 if tower == "battery" else 0.0)

        if segs and state == "down" and segs[-1].state == "down":
            segs[-1].end = t + MINUTE
            continue
        segs.append(Segment(t, t + MINUTE, state, rtt, down, up, loss))

    schedule = Schedule(published, backup_hours, f"synthetic seed={seed}")
    return Trace(segs, label=f"{kind}-s{seed}"), schedule


# ---------------------------------------------------------------------------
# Real traces from logger/probe.py
# ---------------------------------------------------------------------------

def classify_probe(p: dict) -> str:
    """Thresholds are a first guess; tune them once you see real data."""
    if not p.get("ok"):
        return "down"
    rtt = p.get("rtt_ms") or 1e9
    down = p.get("down_kbps") or 0.0
    up = p.get("up_kbps") or 0.0
    if rtt > 1500 or down < 100 or up < 32:
        return "degraded"
    return "up"


def from_probes(path: str | Path, interval_s: float = 300.0) -> Trace:
    """Turn probe records into segments: each probe holds until the next one.

    A gap longer than 2x the interval (phone off, logger killed) becomes 'down'
    and is flagged in the label so you can exclude it if needed.
    """
    probes = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    probes.sort(key=lambda p: p["ts"])
    if not probes:
        raise ValueError(f"no probes in {path}")
    t0 = probes[0]["ts"]
    segs: list[Segment] = []
    gaps = 0
    for i, p in enumerate(probes):
        start = p["ts"] - t0
        nxt = probes[i + 1]["ts"] - t0 if i + 1 < len(probes) else start + interval_s
        end = min(nxt, start + 2 * interval_s)
        if end <= start:          # duplicate timestamps
            continue
        state = classify_probe(p)
        segs.append(Segment(start, end, state, p.get("rtt_ms") or 0.0, p.get("down_kbps") or 0.0,
                            p.get("up_kbps") or 0.0, 0.01 if state == "up" else 0.1))
        if end < nxt:
            gaps += 1
            segs.append(Segment(end, nxt, "down", 0, 0, 0, 1.0))
    label = Path(path).stem + (f" ({gaps} logging gaps)" if gaps else "")
    return Trace(segs, label=label)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synth", help="generate a synthetic trace")
    s.add_argument("--kind", choices=["urban", "periurban", "loadshedding"], required=True)
    s.add_argument("--days", type=int, default=14)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--shedding-hours", type=float, default=12.0)
    s.add_argument("--backup-hours", type=float, default=4.0)
    s.add_argument("--out", default="data/synthetic")
    c = sub.add_parser("convert", help="convert logger JSONL into a trace CSV")
    c.add_argument("--probes", required=True)
    c.add_argument("--interval", type=float, default=300.0)
    c.add_argument("--out", required=True)
    i = sub.add_parser("stats", help="describe an existing trace CSV")
    i.add_argument("trace")
    args = ap.parse_args()

    if args.cmd == "stats":
        print(describe(Trace.load_csv(args.trace)))
    elif args.cmd == "synth":
        trace, sched = synthesize(args.kind, args.days, args.seed, args.shedding_hours, args.backup_hours)
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        trace.save_csv(out / f"{trace.label}.csv")
        sched.save(out / f"{trace.label}.schedule.json")
        print(f"{describe(trace)} -> {out}")
    else:
        trace = from_probes(args.probes, args.interval)
        trace.save_csv(args.out)
        print(f"{describe(trace)} -> {args.out}")


if __name__ == "__main__":
    main()
