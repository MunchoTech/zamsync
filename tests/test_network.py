import pytest

from zamsync.network import CostModel, Link
from zamsync.traces import Segment, Trace


def trace(*states, minutes=1, kbps=800):
    segs = [Segment(i * 60 * minutes, (i + 1) * 60 * minutes, s, 100, kbps, kbps, 0.0)
            for i, s in enumerate(states)]
    return Trace(segs)


def test_cannot_start_when_down():
    link = Link(trace("down", "up"), CostModel())
    assert not link.upload(10, 1000, True).ok


def test_transfer_cut_off_by_outage_is_billed_partly():
    # 100 kB at 8 kbps takes ~100 s but the link dies after 60 s.
    link = Link(trace("up", "down", kbps=8), CostModel(timeout_s=1000))
    leg = link.upload(0, 100_000, False)
    assert not leg.ok
    assert 0 < leg.up_bytes < 100_000


def test_new_connection_costs_handshake_bytes_and_time():
    cost = CostModel()
    link = Link(trace("up", "up"), cost)
    warm = link.upload(0, 1000, False)
    cold = link.upload(0, 1000, True)
    assert cold.ok and warm.ok
    assert cold.down_bytes >= cost.handshake_down
    assert cold.t_end > warm.t_end


def test_timeout_on_slow_link():
    link = Link(trace("up", "up", "up", kbps=1), CostModel(timeout_s=30))
    leg = link.upload(0, 50_000, False)
    assert not leg.ok and leg.t_end <= 30 + 1e-6


def test_degraded_links_sometimes_stall():
    cost = CostModel(degraded_stall_p=1.0)
    link = Link(trace("degraded", "degraded"), cost)
    assert not link.upload(0, 100, True).ok
    cost.degraded_stall_p = 0.0
    assert Link(trace("degraded", "degraded"), cost).upload(0, 100, True).ok


def test_battery_is_current_times_hours():
    cost = CostModel(radio_ma=200)
    assert cost.battery_mah(3600) == pytest.approx(200)
    assert cost.battery_mah(1800) == pytest.approx(100)
    assert cost.battery_mah(0) == 0


def test_battery_rejects_negative_time():
    with pytest.raises(ValueError):
        CostModel().battery_mah(-1)
