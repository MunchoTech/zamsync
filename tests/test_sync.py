"""End-to-end: every design converges; only batch upload loses concurrent edits."""

import pytest

from zamsync.crdt import Entry, Store
from zamsync.network import CostModel, IdealLink
from zamsync.schedulers import SCHEDULERS
from zamsync.sim import Device, Server, Sim, run
from zamsync.sync import METHODS
from zamsync.traces import Schedule, synthesize
from zamsync.workload import generate


@pytest.fixture(scope="module")
def setup():
    trace, schedule = synthesize("loadshedding", days=3, seed=4)
    return trace, schedule, generate(days=3, seed=4)


@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("scheduler", list(SCHEDULERS))
def test_all_designs_converge(setup, method, scheduler):
    trace, schedule, wl = setup
    r = run(trace, schedule, wl, METHODS[method], SCHEDULERS[scheduler], seed=1)
    assert r["converged"]
    if method != "batch":
        assert r["lost_updates"] == 0


def tiny_world():
    cost = CostModel()
    stores = {n: Store(n, fanout=4, depth=2) for n in ("server", "A", "B")}
    seed = [Entry("HH-1", f, "old", 0.0, "seed") for f in ("bp", "temp_c")]
    for s in stores.values():
        for e in seed:
            s.put(e)
    server = Server(stores["server"])
    devices = {d: Device(d, stores[d]) for d in ("A", "B")}
    return Sim(IdealLink(cost), cost, server, devices, Schedule())


def concurrent_edits(sim):
    a, b = sim.devices["A"], sim.devices["B"]
    a.store.merge(Entry("HH-1", "bp", "120/80", 10.0, "A"))
    a.unacked[("HH-1", "bp")] = 10.0
    b.store.merge(Entry("HH-1", "temp_c", "38.5", 20.0, "B"))
    b.unacked[("HH-1", "temp_c")] = 20.0


def sync_round(sim, method):
    for t, d in enumerate("BABA"):
        method.session(sim, sim.devices[d], 100.0 + t)


@pytest.mark.parametrize("method", ["full_state", "delta", "digest"])
def test_crdt_designs_keep_both_concurrent_edits(method):
    sim = tiny_world()
    concurrent_edits(sim)
    sync_round(sim, METHODS[method])
    rec = sim.server.store.record("HH-1")
    assert rec["bp"].value == "120/80" and rec["temp_c"].value == "38.5"


def test_batch_upload_loses_one_concurrent_edit():
    sim = tiny_world()
    concurrent_edits(sim)
    sync_round(sim, METHODS["batch"])
    rec = sim.server.store.record("HH-1")
    kept = {rec["bp"].value, rec["temp_c"].value}
    assert "old" in kept, "record-level LWW should overwrite one phone's field"
    snaps = [sim.server.store.snapshot()] + [d.store.snapshot() for d in sim.devices.values()]
    assert all(s == snaps[0] for s in snaps)
