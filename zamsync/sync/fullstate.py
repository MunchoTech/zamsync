"""S1: full-state CRDT sync (the naive state-based baseline).

One round trip, but the phone sends its entire database and receives the
server's entire database every time. Always correct, very expensive, and the
cost grows with the size of the register rather than with the amount of change.

Billing uses the full state size. To keep the simulator fast, the merge itself
only touches entries in differing Merkle leaves, which gives exactly the same
result because merging an entry the other side already has changes nothing.
"""

from __future__ import annotations

from ..crdt import diff_entries


class FullStateSync:
    name = "full_state"
    label = "Full-state sync"

    def session(self, sim, dev, t):
        s = sim.begin(dev, t)
        server = sim.server
        started_with = set(dev.unacked)
        if not s.up(dev.store.size_bytes):
            return s.finish(False)
        dev_entries, _ = diff_entries(dev.store, server.store)
        changed = server.store.merge_all(dev_entries)
        sim.server_changed(changed, s.t)

        if not s.down(server.store.size_bytes):
            return s.finish(False)
        _, srv_entries = diff_entries(dev.store, server.store)
        dchanged = dev.store.merge_all(srv_entries)
        for k in started_with:
            dev.unacked.pop(k, None)
        sim.device_changed(dev, dchanged, s.t)
        return s.finish(True)
