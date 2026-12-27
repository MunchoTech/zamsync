"""Do resumable uploads help? Same photos and networks, whole files against chunks.

  python -m zamsync.photo_experiment --photos-per-day 10 --seeds 5
"""

from __future__ import annotations

import argparse
import os
import statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .experiment import _job
from .network import CostModel
from .schedulers import SCHEDULERS


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photos-per-day", type=float, default=10.0)
    ap.add_argument("--chunk-kb", type=int, default=32)
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--out", default="results/photos.md")
    args = ap.parse_args()

    cases = [(kind, sched, chunk) for kind in ("urban", "periurban", "loadshedding")
             for sched in SCHEDULERS for chunk in (None, args.chunk_kb * 1000)]
    jobs = [(kind, seed, args.days, None, "delta", sched, CostModel.price_per_gb,
             args.photos_per_day, chunk)
            for kind, sched, chunk in cases for seed in range(1, args.seeds + 1)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(_job, jobs, chunksize=3))

    lines = ["# Whole-photo against resumable uploads", "",
             "> **Synthetic data**, with assumed photo sizes and network behaviour. Not a finding about "
             "real Zambian networks.", "",
             f"Delta sync, {args.photos_per_day:g} photos per phone per working day, {args.days} days, "
             f"medians over {args.seeds} seeds. Overhead is billed data beyond the photos delivered: "
             "failed attempts, retransmissions, headers and handshakes.", "",
             "| Network | When | Upload | Delivered % | Median wait (min) | Overhead % | Battery (mAh/day) |",
             "|---|---|---|---:|---:|---:|---:|"]
    for i, (kind, sched, chunk) in enumerate(cases):
        rs = rows[i * args.seeds:(i + 1) * args.seeds]

        def med(f):
            return statistics.median(f(r) for r in rs)
        lines.append(
            f"| {kind} | {SCHEDULERS[sched].label} | {f'{args.chunk_kb} kB chunks' if chunk else 'whole'} "
            f"| {med(lambda r: 100 * r['photos_delivered'] / r['photos_taken']):.1f} "
            f"| {med(lambda r: r['photo_wait_median_min']):.1f} "
            f"| {med(lambda r: 100 * (r['photo_mb_billed'] / r['photo_mb_delivered'] - 1)):.1f} "
            f"| {med(lambda r: r['battery_mah_per_day']):.1f} |")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
