"""How long a request takes on a trace, whether it survives, and what it costs.

Every sync method talks to the server through upload() and download(). Both
walk the trace segment by segment, so a transfer that is still running when the
link drops fails part-way, and the bytes already sent are still billed. That is
the effect the project measures: a sync design that needs several round trips
is more exposed when connectivity windows are short.

All byte counts below marked ASSUMPTION are placeholders. Measure the real
ones with tcpdump or Wireshark against your own server and update them.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .traces import Segment, Trace


@dataclass
class CostModel:
    # ASSUMPTION: Cable.co.uk's 2023 average for Zambia, US$8.01 per GB.
    # Replace with current bundle prices in kwacha for the operators you study.
    price_per_gb: float = 8.01
    currency: str = "USD"
    # ASSUMPTION: new HTTPS connection (TCP + TLS 1.3 with a certificate chain).
    handshake_up: int = 700
    handshake_down: int = 4500
    handshake_rtts: float = 2.0
    # ASSUMPTION: HTTP headers per request and response, plus a JSON envelope.
    request_header: int = 450
    response_header: int = 250
    envelope: int = 60
    hash_wire: int = 15           # one 8-byte hash, base64 in JSON, with quotes and comma
    timeout_s: float = 30.0       # request gives up after this long
    keepalive_s: float = 30.0     # idle connection is reused within this window
    tail_s: float = 8.0           # ASSUMPTION: radio stays in high power after the last byte
    # ASSUMPTION: average extra current while the radio is active. Measure on a real phone.
    radio_ma: float = 200.0
    # ASSUMPTION: on a 'degraded' link the phone shows bars but some requests
    # simply hang until the timeout (DNS, congested backhaul, captive states).
    degraded_stall_p: float = 0.3
    mss_bytes: int = 1460         # TCP segment size, for the loss-limited throughput cap

    def cost(self, nbytes: float) -> float:
        return nbytes / 1e9 * self.price_per_gb

    def battery_mah(self, radio_seconds: float) -> float:
        """Battery charge used by the radio: current (mA) x time (hours)."""
        if radio_seconds < 0:
            raise ValueError("radio_seconds cannot be negative")
        return radio_seconds / 3600.0 * self.radio_ma


@dataclass
class Leg:
    ok: bool
    t_end: float
    up_bytes: float = 0.0
    down_bytes: float = 0.0


class Link:
    def __init__(self, trace: Trace, cost: CostModel, seed: int = 0):
        self.trace = trace
        self.cost = cost
        self.rng = random.Random(seed)

    def _stalls(self, t: float) -> bool:
        return self.trace.at(t).state == "degraded" and self.rng.random() < self.cost.degraded_stall_p

    def _goodput(self, seg: Segment, uplink: bool) -> float:
        """Bytes/s that arrive: the link rate minus losses, capped by TCP's
        loss-limited throughput (Mathis et al. 1997: MSS / RTT * 1.22 / sqrt(p))."""
        kbps = seg.up_kbps if uplink else seg.down_kbps
        rate = kbps * 125.0 * (1.0 - seg.loss)
        if seg.loss > 0 and seg.rtt_ms > 0:
            rate = min(rate, self.cost.mss_bytes / (seg.rtt_ms / 1000.0) * 1.22 / math.sqrt(seg.loss))
        return rate

    def connected(self, t: float) -> bool:
        return self.trace.connected(t)

    def rtt(self, t: float) -> float:
        return self.trace.at(t).rtt_ms / 1000.0

    def _transmit(self, t: float, nbytes: float, uplink: bool, deadline: float) -> tuple[bool, float, float]:
        """Push nbytes of payload through the trace. Returns (ok, time, billed bytes)."""
        remaining = float(nbytes)
        billed = 0.0
        while remaining > 1e-9:
            if t >= self.trace.duration or t >= deadline:
                return False, min(t, deadline), billed
            seg: Segment = self.trace.at(t)
            if seg.state == "down":
                return False, t, billed
            goodput = self._goodput(seg, uplink)
            if goodput <= 0:
                return False, t, billed
            window_end = min(seg.end, deadline)
            can = goodput * max(0.0, window_end - t)
            if can >= remaining:
                billed += remaining / (1.0 - seg.loss)     # retransmissions are billed too
                t += remaining / goodput
                remaining = 0.0
            else:
                billed += can / (1.0 - seg.loss)
                remaining -= can
                t = window_end
        return True, t, billed

    def upload(self, t: float, payload: float, new_connection: bool) -> Leg:
        """Client -> server. Opens a connection first if needed."""
        if not self.connected(t):
            return Leg(False, t)
        deadline = t + self.cost.timeout_s
        rtt = self.rtt(t)
        up = payload + self.cost.request_header + self.cost.envelope
        if self._stalls(t):
            return Leg(False, deadline, self.rng.random() * up, 0.0)
        down_billed = 0.0
        if new_connection:
            t += self.cost.handshake_rtts * rtt
            ok, t, down_billed = self._transmit(t, self.cost.handshake_down, False, deadline)
            if not ok:
                return Leg(False, t, 0.0, down_billed)
            up += self.cost.handshake_up
        t += rtt / 2
        ok, t, up_billed = self._transmit(t, up, True, deadline)
        return Leg(ok, t, up_billed, down_billed)

    def download(self, t: float, payload: float) -> Leg:
        """Server -> client, on the same connection."""
        if t >= self.trace.duration:
            return Leg(False, t)
        deadline = t + self.cost.timeout_s
        size = payload + self.cost.response_header + self.cost.envelope
        if self._stalls(t):
            return Leg(False, deadline, 0.0, self.rng.random() * size)
        t += self.rtt(t) / 2
        ok, t, billed = self._transmit(t, size, False, deadline)
        return Leg(ok, t, 0.0, billed)


class IdealLink(Link):
    """A perfect network, used only for the end-of-run correctness check."""

    def __init__(self, cost: CostModel):
        self.trace = None  # type: ignore[assignment]
        self.cost = cost
        self.rng = random.Random(0)

    def connected(self, t: float) -> bool:
        return True

    def upload(self, t: float, payload: float, new_connection: bool) -> Leg:
        return Leg(True, t + 0.01)

    def download(self, t: float, payload: float) -> Leg:
        return Leg(True, t + 0.01)
