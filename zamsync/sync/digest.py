"""S4: fingerprint-first (Merkle digest) sync.

Neither side needs to remember anything about the other. The phone and the
server compare Merkle trees level by level: first the top-level hashes, then
the children of any node that differs, down to the leaves. Then they swap the
entries in the differing leaves. With depth d this takes d + 1 round trips
whenever anything changed, which makes it sensitive to latency and to links
that drop mid-session. It is the simplest member of the family that includes
set-reconciliation schemes such as ConflictSync (Gomes, Rodrigues, Baquero 2025).
"""

from __future__ import annotations

import math

from ..crdt import diff_leaves, entry_wire_size


def _bitmap_bytes(n: int) -> int:
    return math.ceil(math.ceil(n / 8) * 4 / 3) + 4   # base64 bitmap in JSON


class DigestSync:
    name = "digest"
    label = "Digest sync"

    def session(self, sim, dev, t):
        s = sim.begin(dev, t)
        server = sim.server
        h = sim.cost.hash_wire
        fanout = dev.store.fanout
        started_with = set(dev.unacked)
        leaves, per_level = diff_leaves(dev.store, server.store)

        # Round 1: root plus top-level hashes.
        if not s.up((fanout + 1) * h):
            return s.finish(False)
        if not leaves:
            if not s.down(16):
                return s.finish(False)
            for k in started_with:
                dev.unacked.pop(k, None)
            return s.finish(True)

        # Descend: each reply says which nodes differ; the next request sends their children.
        for i in range(len(per_level)):
            if not s.down(_bitmap_bytes(per_level[i])):
                return s.finish(False)
            if i + 1 < len(per_level) and not s.up(per_level[i + 1] * h):
                return s.finish(False)

        # Final round: swap entries in the differing leaves.
        dev_entries = [e for leaf in leaves for e in dev.store.leaf_entries(leaf)]
        if not s.up(sum(entry_wire_size(e) for e in dev_entries) + 4 * len(leaves)):
            return s.finish(False)
        changed = server.store.merge_all(dev_entries)
        sim.server_changed(changed, s.t)

        sent_v = {e.key: e.version for e in dev_entries}
        reply = [e for leaf in leaves for e in server.store.leaf_entries(leaf)
                 if sent_v.get(e.key) != e.version]
        if not s.down(sum(entry_wire_size(e) for e in reply)):
            return s.finish(False)
        dchanged = dev.store.merge_all(reply)
        for k in started_with:
            dev.unacked.pop(k, None)
        sim.device_changed(dev, dchanged, s.t)
        return s.finish(True)
