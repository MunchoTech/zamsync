from zamsync.report import summarize, write_summary
from zamsync.schedulers import SCHEDULERS
from zamsync.sim import run
from zamsync.sync import METHODS
from zamsync.traces import synthesize
from zamsync.workload import generate


def small_rows():
    rows = []
    for seed in (1, 2):
        trace, schedule = synthesize("urban", days=1, seed=seed)
        wl = generate(days=1, seed=seed, shared_records=20)
        for sched in SCHEDULERS.values():
            row = run(trace, schedule, wl, METHODS["delta"], sched, seed=seed)
            rows.append({**row, "source": "urban", "seed": seed})
    return rows


def test_summary_reports_battery_with_matching_columns(tmp_path):
    rows = small_rows()
    assert all(r["battery_mah_per_day"] > 0 for r in rows)
    out = tmp_path / "summary.md"
    write_summary(summarize(rows), out, synthetic=True, seeds=2, days=1, rows=rows)
    main, comparison = out.read_text().split("## Forecast compared")
    assert "| urban | On connect |" in comparison
    table = [line for line in main.splitlines() if line.startswith("|")]
    assert "Battery" in table[0]
    assert len({line.count("|") for line in table}) == 1
