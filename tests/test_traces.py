import json

from zamsync.traces import Schedule, Trace, classify_probe, from_probes, synthesize


def test_synthetic_trace_is_contiguous_and_reproducible():
    t1, s1 = synthesize("loadshedding", days=2, seed=7)
    t2, _ = synthesize("loadshedding", days=2, seed=7)
    assert [x.state for x in t1.segments] == [x.state for x in t2.segments]
    for a, b in zip(t1.segments, t1.segments[1:]):
        assert a.end == b.start
    assert t1.duration == 2 * 86_400
    assert s1.blocks and t1.share("down") > 0


def test_urban_is_mostly_up():
    t, s = synthesize("urban", days=2, seed=1)
    assert t.share("up") > 0.9 and not s.blocks


def test_csv_round_trip(tmp_path):
    t, s = synthesize("periurban", days=1, seed=2)
    t.save_csv(tmp_path / "x.csv")
    s.save(tmp_path / "x.json")
    t2 = Trace.load_csv(tmp_path / "x.csv")
    assert [x.state for x in t2.segments] == [x.state for x in t.segments]
    assert Schedule.load(tmp_path / "x.json").blocks == s.blocks


def test_probe_classification_and_gaps(tmp_path):
    probes = [
        {"ts": 0, "ok": True, "rtt_ms": 80, "down_kbps": 3000, "up_kbps": 900},
        {"ts": 300, "ok": True, "rtt_ms": 2400, "down_kbps": 50, "up_kbps": 10},
        {"ts": 600, "ok": False},
        {"ts": 3000, "ok": True, "rtt_ms": 90, "down_kbps": 2500, "up_kbps": 800},
    ]
    assert [classify_probe(p) for p in probes] == ["up", "degraded", "down", "up"]
    path = tmp_path / "p.jsonl"
    path.write_text("\n".join(json.dumps(p) for p in probes))
    tr = from_probes(path, interval_s=300)
    assert tr.segments[0].state == "up"
    assert any(s.state == "down" and s.start == 1200 for s in tr.segments)   # logging gap
    assert "gaps" in tr.label
