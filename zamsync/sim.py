"""The simulation loop: two phones, one server, one trace, one sync design.

Time advances in 60-second ticks. At each tick:
  1. field writes that happened since the last tick are applied to the phones,
  2. each phone asks its scheduler whether to sync now,
  3. if yes, the sync method runs a session over the trace.

A session is computed in one go but its timing comes from the trace, so a
long transfer on a slow link really takes minutes and can be cut off.

Metrics separate what the phone knows (its own 'unacked' changes, used by the
schedulers) from ground truth (what the server actually holds, used to score
data-at-risk and correctness).
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field

from .crdt import Key, Store
from .network import CostModel, IdealLink, Link
from .photos import send_photos
from .traces import DAY, Schedule, Trace
from .workload import Photo, Workload, expected_final


# --------------------------------------------------------------------------
# Replicas
# --------------------------------------------------------------------------

@dataclass
class Device:
    id: str
    store: Store
    unacked: dict[Key, float] = field(default_factory=dict)   # key -> time first changed
    photos: list[Photo] = field(default_factory=list)         # waiting to upload, oldest first
    photo_offset: int = 0           # bytes of photos[0] the server has acknowledged
    last_seen_seq: int = 0          # delta sync: server log position
    last_seen_rec_seq: int = 0      # batch sync: server record log position
    conn_until: float = -math.inf   # open connection usable until this time
    busy_until: float = 0.0
    last_attempt: float = -math.inf
    last_success: float = 0.0
    retry_at: float = 0.0
    backoff: float = 60.0
    next_due: float = 0.0
    conn_hist: list[list[int]] = field(default_factory=lambda: [[0, 0] for _ in range(24)])

    def observe(self, t: float, connected: bool) -> None:
        h = int((t % DAY) // 3600)
        self.conn_hist[h][0] += int(connected)
        self.conn_hist[h][1] += 1

    def p_connected(self, hour: int) -> float:
        c, n = self.conn_hist[hour % 24]
        return (c + 1) / (n + 2)

    @property
    def has_pending(self) -> bool:
        return bool(self.unacked or self.photos)

    @property
    def oldest_pending(self) -> float | None:
        times = list(self.unacked.values()) + [p.t for p in self.photos[:1]]
        return min(times) if times else None


class Server:
    def __init__(self, store: Store):
        self.store = store
        self.key_log: list[Key] = []
        self.rec_log: list[str] = []

    @property
    def seq(self) -> int:
        return len(self.key_log)

    @property
    def rec_seq(self) -> int:
        return len(self.rec_log)

    def note(self, keys: set[Key]) -> None:
        if keys:
            self.key_log.extend(sorted(keys))
            self.rec_log.extend(sorted({k[0] for k in keys}))

    def keys_since(self, seq: int) -> set[Key]:
        return set(self.key_log[seq:])

    def records_since(self, seq: int) -> set[str]:
        return set(self.rec_log[seq:])


# --------------------------------------------------------------------------
# Ground-truth bookkeeping
# --------------------------------------------------------------------------

class Tracker:
    """Data-at-risk: for each phone and field, how long its latest local change
    existed only on that phone. One 'episode' runs from the first unsynced change
    until the server holds that version (durable) or the phone's copy is replaced
    by someone else's (superseded, which includes lost updates)."""

    def __init__(self, sim: "Sim"):
        self.sim = sim
        self.pending: dict[str, dict[Key, float]] = {d: {} for d in sim.devices}
        self.risk_seconds = 0.0
        self.durable_waits: list[float] = []
        self.superseded = 0
        self.unsynced_at_end = 0

    def local_write(self, dev: str, key: Key, t: float) -> None:
        self.pending[dev].setdefault(key, t)

    def _check(self, dev: str, key: Key, t: float) -> None:
        since = self.pending[dev].get(key)
        if since is None:
            return
        dv = self.sim.devices[dev].store.version(key)
        sv = self.sim.server.store.version(key)
        if dv is None or sv is None or sv < dv:
            return
        del self.pending[dev][key]
        self.risk_seconds += t - since
        if sv == dv and dv[1] == dev:
            self.durable_waits.append(t - since)
        else:
            self.superseded += 1

    def server_changed(self, keys: set[Key], t: float) -> None:
        for dev in self.pending:
            for k in keys:
                self._check(dev, k, t)

    def device_changed(self, dev: str, keys: set[Key], t: float) -> None:
        for k in keys:
            self._check(dev, k, t)

    def finish(self, t_end: float) -> None:
        for dev, pend in self.pending.items():
            for since in pend.values():
                self.risk_seconds += t_end - since
            self.unsynced_at_end += len(pend)


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------

@dataclass
class Session:
    sim: "Sim"
    dev: Device
    t_start: float
    t: float = 0.0
    up_bytes: float = 0.0
    down_bytes: float = 0.0
    round_trips: int = 0
    ok: bool = False

    def __post_init__(self) -> None:
        self.t = self.t_start

    def up(self, payload: float) -> bool:
        new_conn = self.t > self.dev.conn_until
        leg = self.sim.link.upload(self.t, payload, new_conn)
        self.round_trips += 1
        return self._apply(leg)

    def down(self, payload: float) -> bool:
        leg = self.sim.link.download(self.t, payload)
        return self._apply(leg)

    def _apply(self, leg) -> bool:
        self.up_bytes += leg.up_bytes
        self.down_bytes += leg.down_bytes
        self.t = leg.t_end
        if leg.ok:
            self.dev.conn_until = self.t + self.sim.cost.keepalive_s
        else:
            self.dev.conn_until = -math.inf
        return leg.ok

    def finish(self, ok: bool) -> "Session":
        self.ok = ok
        return self


class Sim:
    def __init__(self, link: Link, cost: CostModel, server: Server, devices: dict[str, Device],
                 schedule: Schedule):
        self.link = link
        self.cost = cost
        self.server = server
        self.devices = devices
        self.schedule = schedule
        self.tracker: Tracker | None = None
        self._blocks = sorted(schedule.blocks)

    def begin(self, dev: Device, t: float) -> Session:
        return Session(self, dev, t)

    def server_changed(self, keys: set[Key], t: float) -> None:
        self.server.note(keys)
        if self.tracker:
            self.tracker.server_changed(keys, t)

    def device_changed(self, dev: Device, keys: set[Key], t: float) -> None:
        if self.tracker:
            self.tracker.device_changed(dev.id, keys, t)

    def outage_risk_soon(self, t: float, warn_s: float) -> bool:
        """From the PUBLISHED schedule: is the network likely to drop soon?

        Two risky moments: the start of a block (tower batteries may be flat
        after a short recharge) and the point where backup should run out.
        """
        backup = self.schedule.backup_hours * 3600
        for a, b in self._blocks:
            if a - warn_s > t:
                break
            if b <= t:
                continue
            if a - warn_s <= t <= a:
                return True
            if b - a > backup and a + backup - warn_s <= t < b:
                return True
        return False


# --------------------------------------------------------------------------
# Running one configuration
# --------------------------------------------------------------------------

def run(trace: Trace, schedule: Schedule, workload: Workload, method, scheduler,
        cost: CostModel | None = None, tick: float = 60.0, fanout: int = 16, depth: int = 3,
        seed: int = 0, photo_chunk: int | None = None) -> dict:
    cost = cost or CostModel()
    server = Server(Store("server", fanout, depth))
    devices = {d: Device(d, Store(d, fanout, depth)) for d in workload.devices}
    for store in [server.store] + [d.store for d in devices.values()]:
        for e in workload.seed_entries:
            store.put(e)
    sim = Sim(Link(trace, cost, seed), cost, server, devices, schedule)
    tracker = Tracker(sim)
    sim.tracker = tracker
    for dev in devices.values():
        scheduler.reset(dev)

    writes = workload.writes
    wi = pi = 0
    photo_bytes = 0.0
    photo_waits: list[float] = []
    delivered_bytes = 0
    t = 0.0
    end = trace.duration
    sessions = failed = round_trips = 0
    up_bytes = down_bytes = radio_s = 0.0

    while t < end:
        while wi < len(writes) and writes[wi].t <= t:
            w = writes[wi]
            dev = devices[w.dev]
            for e in w.entries():
                if dev.store.merge(e):
                    tracker.local_write(dev.id, e.key, w.t)
                    dev.unacked.setdefault(e.key, w.t)
            wi += 1
        while pi < len(workload.photos) and workload.photos[pi].t <= t:
            devices[workload.photos[pi].dev].photos.append(workload.photos[pi])
            pi += 1
        connected = sim.link.connected(t)
        for dev in devices.values():
            dev.observe(t, connected)
            if t < dev.busy_until:
                continue
            if scheduler.should_sync(sim, dev, t, connected):
                s = method.session(sim, dev, t)
                photos_ok = True
                if s.ok and dev.photos:
                    before = s.up_bytes + s.down_bytes
                    photos_ok, delivered = send_photos(s, dev, photo_chunk)
                    photo_bytes += s.up_bytes + s.down_bytes - before
                    photo_waits += [done - p.t for p, done in delivered]
                    delivered_bytes += sum(p.size for p, _ in delivered)
                sessions += 1
                failed += not s.ok
                round_trips += s.round_trips
                up_bytes += s.up_bytes
                down_bytes += s.down_bytes
                radio_s += (s.t - s.t_start) + cost.tail_s
                dev.busy_until = s.t
                dev.last_attempt = t
                if s.ok:
                    dev.last_success = s.t
                scheduler.on_result(sim, dev, t, s.ok and photos_ok)
        t += tick
    tracker.finish(end)

    # ---- correctness check on a perfect network (not counted in cost) ----
    sim.tracker = None
    sim.link = IdealLink(cost)
    flush_t = end + 1.0
    for dev in list(devices.values()) * 2:
        dev.conn_until = -math.inf
        method.session(sim, dev, flush_t)
        flush_t += 1.0
    snaps = [server.store.snapshot()] + [d.store.snapshot() for d in devices.values()]
    converged = all(s == snaps[0] for s in snaps[1:])
    truth = expected_final(workload)
    srv = snaps[0]
    lost = sum(1 for k, (ts, d, v) in truth.items() if srv.get(k) != (v, ts, d))

    n = workload.field_writes or 1
    total = up_bytes + down_bytes
    waits = sorted(tracker.durable_waits)
    return {
        "trace": trace.label,
        "method": method.name,
        "scheduler": scheduler.name,
        "days": round(end / DAY, 1),
        "phones": len(devices),
        "field_writes": workload.field_writes,
        "sessions": sessions,
        "failed_sessions": failed,
        "failed_pct": round(100 * failed / sessions, 1) if sessions else 0.0,
        "round_trips": round_trips,
        "mb_total": round(total / 1e6, 3),
        f"cost_{cost.currency}": round(cost.cost(total), 4),
        "cost_per_1k_writes": round(cost.cost(total) / n * 1000, 4),
        "risk_field_hours": round(tracker.risk_seconds / 3600, 1),
        "risk_per_1k_writes": round(tracker.risk_seconds / 3600 / n * 1000, 1),
        "wait_median_min": round(statistics.median(waits) / 60, 1) if waits else None,
        "wait_p95_min": round(waits[int(0.95 * (len(waits) - 1))] / 60, 1) if waits else None,
        "radio_minutes": round(radio_s / 60, 1),
        # per phone per day, so runs of different lengths can be compared
        "battery_mah_per_day": round(cost.battery_mah(radio_s) / len(devices) / (end / DAY), 2),
        "photos_taken": len(workload.photos),
        "photos_delivered": len(photo_waits),
        "photo_mb_billed": round(photo_bytes / 1e6, 3),
        "photo_mb_delivered": round(delivered_bytes / 1e6, 3),
        "photo_wait_median_min": round(statistics.median(photo_waits) / 60, 1) if photo_waits else None,
        "superseded": tracker.superseded,
        "unsynced_at_end": tracker.unsynced_at_end,
        "lost_updates": lost,
        "converged": converged,
    }
