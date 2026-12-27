"""Run the full comparison grid and write results.

Synthetic traces (the default):
  python -m zamsync.experiment --days 14 --seeds 5 --out results

Your own traces from the logger (after converting them with zamsync.traces):
  python -m zamsync.experiment --trace data/real/mtn.csv --schedule data/real/zesco.json --seeds 5

Writes runs.csv (one row per run), summary.md (medians across seeds) and,
if matplotlib is installed, tradeoff.png.
"""

from __future__ import annotations

import argparse
import csv
import os
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

from .bundles import bundle_cost, load_bundles
from .network import CostModel
from .schedulers import SCHEDULERS
from .sim import run
from .sync import METHODS
from .traces import Schedule, Trace, synthesize
from .workload import generate


@lru_cache(maxsize=None)
def _trace(source: str, seed: int, days: int, schedule_path: str | None):
    if source in ("urban", "periurban", "loadshedding"):
        return synthesize(source, days=days, seed=seed)
    return Trace.load_csv(source), Schedule.load(schedule_path)


@lru_cache(maxsize=None)
def _workload(seed: int, days: int, photos: float = 0.0):
    return generate(days=days, seed=seed, photos_per_day=photos)


def _job(args: tuple) -> dict:
    source, seed, days, schedule_path, method, scheduler, price, photos, chunk = args
    trace, schedule = _trace(source, seed, days, schedule_path)
    wl_days = max(1, int(trace.duration // 86_400))
    workload = _workload(seed, min(days, wl_days), photos)
    row = run(trace, schedule, workload, METHODS[method], SCHEDULERS[scheduler],
              cost=CostModel(price_per_gb=price), seed=seed, photo_chunk=chunk)
    row["source"] = source if source in ("urban", "periurban", "loadshedding") else Path(source).stem
    row["seed"] = seed
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kinds", nargs="+", default=["urban", "periurban", "loadshedding"])
    ap.add_argument("--trace", action="append", help="real trace CSV (repeatable); replaces --kinds")
    ap.add_argument("--schedule", help="published load-shedding schedule JSON for --trace")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--methods", nargs="+", default=list(METHODS))
    ap.add_argument("--schedulers", nargs="+", default=list(SCHEDULERS))
    ap.add_argument("--price-per-gb", type=float, default=CostModel.price_per_gb,
                    help="data price per GB (default: US$8.01, Cable.co.uk 2023 average for Zambia)")
    ap.add_argument("--photos-per-day", type=float, default=0.0,
                    help="average photos each phone takes per working day")
    ap.add_argument("--photo-chunk-kb", type=int, default=0,
                    help="send photos in resumable chunks of this size (0 = whole photo per request)")
    ap.add_argument("--bundles", help="prepaid bundle prices JSON; adds bundle cost columns to runs.csv")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    sources = args.trace or args.kinds
    jobs = [(src, seed, args.days, args.schedule, m, s, args.price_per_gb, args.photos_per_day,
             args.photo_chunk_kb * 1000 or None)
            for src in sources for seed in range(1, args.seeds + 1)
            for m in args.methods for s in args.schedulers]
    print(f"Running {len(jobs)} simulations on {args.workers} workers...")
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(_job, jobs, chunksize=4))
    print(f"Done in {time.time() - t0:.0f}s")

    if args.bundles:
        currency, bundles = load_bundles(args.bundles)
        for r in rows:
            price, bundle = bundle_cost(r["mb_total"] / r["phones"], r["days"], bundles)
            r[f"bundle_cost_per_phone_{currency}"] = price
            r["bundle"] = bundle.name

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fields = ["source", "seed"] + [k for k in rows[0] if k not in ("source", "seed")]
    with (out / "runs.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    from .report import plot, summarize, write_summary
    summary = summarize(rows)
    write_summary(summary, out / "summary.md", synthetic=not args.trace, seeds=args.seeds, days=args.days,
                  rows=rows)
    print(f"Wrote {out / 'runs.csv'} and {out / 'summary.md'}")
    try:
        plot(summary, out / "tradeoff.png", currency=CostModel.currency)
        print(f"Wrote {out / 'tradeoff.png'}")
    except ImportError:
        print("matplotlib not installed: skipped the chart (pip install matplotlib)")


if __name__ == "__main__":
    main()
