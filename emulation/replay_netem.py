"""Replay a trace on a real network interface with Linux tc/netem.

This is the step after simulation: run a real client and server through the
recorded conditions, and check the simulator against it (the CellReplay lesson:
validate replay against live runs before trusting it).

  python emulation/replay_netem.py data/synthetic/loadshedding-s1.csv --dev veth-client --dry-run
  sudo python emulation/replay_netem.py data/synthetic/loadshedding-s1.csv --dev veth-client --speedup 60

--dry-run prints the tc commands instead of running them.
--speedup 60 plays one hour of trace per minute (only for quick checks;
timing-sensitive comparisons should run at --speedup 1).

Use a network namespace or VM, never your main interface. netem shapes
traffic leaving the interface, so apply it on the side that sends the traffic
you want to shape; shaping both directions needs an ifb device (see RESEARCH.md).
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zamsync.traces import Trace  # noqa: E402


def netem_args(seg, direction: str) -> list[str]:
    if seg.state == "down":
        return ["loss", "100%"]
    rate = seg.down_kbps if direction == "down" else seg.up_kbps
    return ["delay", f"{seg.rtt_ms / 2:.0f}ms", "rate", f"{max(rate, 1):.0f}kbit",
            "loss", f"{seg.loss * 100:.2f}%"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("trace")
    ap.add_argument("--dev", required=True, help="interface to shape, e.g. veth-client")
    ap.add_argument("--direction", choices=["down", "up"], default="down",
                    help="which column of the trace to apply on this interface")
    ap.add_argument("--speedup", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0, help="start offset in trace seconds")
    ap.add_argument("--limit", type=int, default=0, help="stop after N segments (0 = all)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    trace = Trace.load_csv(args.trace)
    segs = [s for s in trace.segments if s.end > args.start]
    if args.limit:
        segs = segs[: args.limit]
    for seg in segs:
        cmd = ["tc", "qdisc", "replace", "dev", args.dev, "root", "netem"] + netem_args(seg, args.direction)
        hold = (seg.end - max(seg.start, args.start)) / args.speedup
        if args.dry_run:
            print(f"{shlex.join(cmd)}    # hold {hold:.1f}s ({seg.state})")
            continue
        subprocess.run(cmd, check=True)
        time.sleep(hold)
    if not args.dry_run:
        subprocess.run(["tc", "qdisc", "del", "dev", args.dev, "root"], check=False)


if __name__ == "__main__":
    main()
