"""When to sync. The sync method decides how; the scheduler decides when.

periodic    every 30 minutes once the network is available (like an Android
            WorkManager job with a network constraint)
on_connect  as soon as there is anything to send and the phone is connected,
            with exponential back-off after failures
forecast    the new idea: batch changes to save handshakes, but sync early when
            the network is likely to drop soon, using
              * what this phone has learned about connectivity by hour of day
              * the published load-shedding schedule and tower backup time
            Every rule is simple enough to explain in a viva.
"""

from __future__ import annotations

from dataclasses import dataclass

from .traces import DAY


@dataclass
class Periodic:
    interval_s: float = 1800.0
    name: str = "periodic"
    label: str = "Every 30 min"

    def reset(self, dev) -> None:
        dev.next_due = self.interval_s

    def should_sync(self, sim, dev, t, connected) -> bool:
        return connected and t >= dev.next_due

    def on_result(self, sim, dev, t, ok) -> None:
        dev.next_due = t + self.interval_s


@dataclass
class OnConnect:
    min_gap_s: float = 60.0
    max_backoff_s: float = 1800.0
    pull_every_s: float = 7200.0
    name: str = "on_connect"
    label: str = "On connect"

    def reset(self, dev) -> None:
        dev.backoff = self.min_gap_s
        dev.retry_at = 0.0

    def should_sync(self, sim, dev, t, connected) -> bool:
        if not connected or t < dev.retry_at:
            return False
        return dev.has_pending or t - dev.last_success >= self.pull_every_s

    def on_result(self, sim, dev, t, ok) -> None:
        dev.backoff = self.min_gap_s if ok else min(dev.backoff * 2, self.max_backoff_s)
        dev.retry_at = t + dev.backoff


@dataclass
class Forecast:
    batch_keys: int = 24            # about two new records
    max_wait_s: float = 1800.0      # same freshness budget as the 30-minute periodic job
    max_gap_s: float = 3 * 3600.0   # pull at least this often
    warn_s: float = 3600.0          # look this far ahead in the published schedule
    p_threshold: float = 0.6        # sync now if next hour is usually worse than this
    min_gap_s: float = 60.0
    max_backoff_s: float = 1800.0
    name: str = "forecast"
    label: str = "Forecast"

    def reset(self, dev) -> None:
        dev.backoff = self.min_gap_s
        dev.retry_at = 0.0

    def should_sync(self, sim, dev, t, connected) -> bool:
        if not connected or t < dev.retry_at:
            return False
        stale = t - dev.last_success >= self.max_gap_s
        if not dev.has_pending:
            return stale
        next_hour = int((t % DAY) // 3600) + 1
        return (
            len(dev.unacked) >= self.batch_keys
            or t - dev.oldest_pending >= self.max_wait_s
            or dev.p_connected(next_hour) < self.p_threshold
            or sim.outage_risk_soon(t, self.warn_s)
            or stale
        )

    def on_result(self, sim, dev, t, ok) -> None:
        dev.backoff = self.min_gap_s if ok else min(dev.backoff * 2, self.max_backoff_s)
        dev.retry_at = t + dev.backoff


SCHEDULERS = {s.name: s for s in (Periodic(), OnConnect(), Forecast())}
