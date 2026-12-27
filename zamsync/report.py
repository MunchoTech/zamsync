"""Summaries and the trade-off chart."""

from __future__ import annotations

import statistics
from collections import defaultdict
from pathlib import Path

from .schedulers import SCHEDULERS
from .stats import bootstrap_ci, paired_differences
from .sync import METHODS

METRICS = ["cost_per_1k_writes", "risk_per_1k_writes", "wait_median_min", "wait_p95_min",
           "failed_pct", "mb_total", "lost_updates", "round_trips", "sessions",
           "battery_mah_per_day"]


def _q(values, q):
    values = sorted(values)
    if not values:
        return None
    i = q * (len(values) - 1)
    lo, hi = int(i), min(int(i) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (i - lo)


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["source"], r["method"], r["scheduler"])].append(r)
    out = []
    for (src, m, s), rs in groups.items():
        row = {"source": src, "method": m, "scheduler": s, "runs": len(rs),
               "converged_all": all(r["converged"] for r in rs)}
        for k in METRICS:
            vals = [r[k] for r in rs if r[k] is not None]
            row[k] = statistics.median(vals) if vals else None
        for k in ("cost_per_1k_writes", "risk_per_1k_writes"):
            vals = [r[k] for r in rs]
            row[k + "_q1"], row[k + "_q3"] = _q(vals, 0.25), _q(vals, 0.75)
        out.append(row)
    # Pareto front per source: nothing else is at least as cheap AND at least as safe.
    by_src = defaultdict(list)
    for r in out:
        by_src[r["source"]].append(r)
    for rs in by_src.values():
        for r in rs:
            r["pareto"] = not any(
                o is not r
                and o["cost_per_1k_writes"] <= r["cost_per_1k_writes"]
                and o["risk_per_1k_writes"] <= r["risk_per_1k_writes"]
                and (o["cost_per_1k_writes"] < r["cost_per_1k_writes"]
                     or o["risk_per_1k_writes"] < r["risk_per_1k_writes"])
                for o in rs)
    return out


def _fmt(v, digits=1):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _comparison_lines(rows: list[dict]) -> list[str]:
    """Forecast against the other schedules, delta sync, paired by seed."""
    body = []
    for src in dict.fromkeys(r["source"] for r in rows):
        for other in ("on_connect", "periodic"):
            cells = []
            for metric, digits in (("risk_per_1k_writes", 1), ("battery_mah_per_day", 1),
                                   ("cost_per_1k_writes", 4)):
                diffs = paired_differences(rows, src, "delta", "forecast", other, metric)
                if len(diffs) < 2:
                    break
                low, high = bootstrap_ci(diffs)
                cells.append(f"{statistics.median(diffs):+.{digits}f} [{low:+.{digits}f}, {high:+.{digits}f}]")
            else:
                body.append(f"| {src} | {SCHEDULERS[other].label} | " + " | ".join(cells) + " |")
    if not body:
        return []
    return ["## Forecast compared with the other schedules", "",
            "Delta sync only. Median difference (forecast minus the other schedule) within each seed, "
            "with a 95% bootstrap interval. Negative means forecast is lower, which is better. "
            "An interval that crosses zero is inconclusive; with few seeds the intervals are rough.", "",
            "| Network | Compared with | At risk | Battery (mAh/day) | Cost |",
            "|---|---|---:|---:|---:|", *body, ""]


def write_summary(summary: list[dict], path: Path, synthetic: bool, seeds: int, days: int,
                  rows: list[dict] | None = None) -> None:
    lines = ["# ZamSync results", ""]
    if synthetic:
        lines += [
            "> **Synthetic data.** These numbers come from generated traces and assumed costs "
            "(see `ASSUMPTION` comments in the code). They show the test bench works; they are "
            "not findings about Zambian networks until you rerun on your own traces.",
            "",
        ]
    lines += [
        f"Medians over {seeds} seeds of {days} days each, two phones, one server.",
        "",
        "- **Cost**: data cost per 1,000 field writes, in the configured currency.",
        "- **At risk**: field-hours per 1,000 writes that existed only on a phone "
        "(lower is safer). The range is the middle half of the runs.",
        "- **Wait**: minutes from a change to the server holding it (median / 95th percentile).",
        "- **Battery**: estimated radio charge per phone per day, in mAh (assumed current draw).",
        "- **Lost**: field updates the final server copy is missing compared with field-level "
        "last-writer-wins.",
        "- **Best trade-off**: no other design is both cheaper and safer on this trace.",
        "",
    ]
    by_src = defaultdict(list)
    for r in summary:
        by_src[r["source"]].append(r)
    for src, rs in by_src.items():
        rs.sort(key=lambda r: (r["risk_per_1k_writes"], r["cost_per_1k_writes"]))
        lines += [f"## {src}", "",
                  "| Method | When | Cost | At risk (range) | Wait med / p95 | Failed % | MB | Battery | Lost | Converged | Best trade-off |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for r in rs:
            lines.append(
                f"| {METHODS[r['method']].label} | {SCHEDULERS[r['scheduler']].label} "
                f"| {_fmt(r['cost_per_1k_writes'], 3)} "
                f"| {_fmt(r['risk_per_1k_writes'])} ({_fmt(r['risk_per_1k_writes_q1'], 0)}-{_fmt(r['risk_per_1k_writes_q3'], 0)}) "
                f"| {_fmt(r['wait_median_min'])} / {_fmt(r['wait_p95_min'])} "
                f"| {_fmt(r['failed_pct'])} | {_fmt(r['mb_total'])} | {_fmt(r['battery_mah_per_day'])} "
                f"| {_fmt(r['lost_updates'], 0)} "
                f"| {'yes' if r['converged_all'] else 'NO'} | {'yes' if r['pareto'] else ''} |")
        lines.append("")
    lines += _comparison_lines(rows or [])
    Path(path).write_text("\n".join(lines))


# Colour = scheduler (three categorical slots, validated for scatter use);
# marker shape = sync method, so identity never rests on colour alone.
SCHED_COLORS = {"periodic": "#2a78d6", "on_connect": "#eb6834", "forecast": "#1baf7a"}
METHOD_MARKERS = {"batch": "o", "full_state": "s", "delta": "^", "digest": "D"}
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"


def plot(summary: list[dict], path: Path, currency: str = "USD") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FuncFormatter

    sources = list(dict.fromkeys(r["source"] for r in summary))
    fig, axes = plt.subplots(1, len(sources), figsize=(4.6 * len(sources), 4.4), squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    for ax, src in zip(axes[0], sources):
        rs = [r for r in summary if r["source"] == src]
        ax.set_facecolor(SURFACE)
        for r in rs:
            x, y = r["cost_per_1k_writes"], r["risk_per_1k_writes"]
            ax.errorbar(x, y, yerr=[[y - r["risk_per_1k_writes_q1"]], [r["risk_per_1k_writes_q3"] - y]],
                        fmt="none", ecolor=SCHED_COLORS[r["scheduler"]], alpha=0.45, lw=1.2, zorder=2)
            ax.scatter(x, y, s=70, marker=METHOD_MARKERS[r["method"]], color=SCHED_COLORS[r["scheduler"]],
                       edgecolor=SURFACE, linewidth=1.6, zorder=3)
        ax.set_xscale("log")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.set_ylim(bottom=0)
        ax.set_title(src, loc="left", fontsize=11, color=INK, fontweight="bold")
        ax.set_xlabel(f"Data cost per 1,000 writes ({currency}, log scale)", fontsize=9, color=INK_2)
        ax.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.tick_params(colors=INK_2, labelsize=8)
    axes[0][0].set_ylabel("Field-hours at risk per 1,000 writes", fontsize=9, color=INK_2)

    handles = [Line2D([], [], ls="", marker="o", color=c, markersize=8, label=SCHEDULERS[s].label)
               for s, c in SCHED_COLORS.items()]
    handles += [Line2D([], [], ls="", marker=mk, color=INK_2, markerfacecolor="none", markersize=8,
                       label=METHODS[m].label) for m, mk in METHOD_MARKERS.items()]
    fig.legend(handles=handles, loc="lower center", ncol=7, frameon=False, fontsize=8.5,
               labelcolor=INK_2, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Cost against data at risk: lower left is better", x=0.01, y=0.97, ha="left",
                 fontsize=13, color=INK, fontweight="bold")
    fig.text(0.01, 0.89, "Medians across seeds; whiskers span the middle half of runs. "
             "Synthetic traces unless you supplied your own.", fontsize=8.5, color=INK_2)
    fig.subplots_adjust(left=0.06, right=0.99, top=0.79, bottom=0.22, wspace=0.18)
    fig.savefig(path, dpi=160, facecolor=SURFACE)
    plt.close(fig)
