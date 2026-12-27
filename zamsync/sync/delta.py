"""S2: delta-state CRDT sync (after Almeida, Shoker and Baquero, 2018).

One round trip. The phone keeps a buffer of changed fields not yet
acknowledged and sends only those. The server merges them and returns every
field changed since the phone's last known position in the server's change
log. Small messages and correct merges; the price is that both sides must
remember state (the buffer and the log position) between sessions.
"""

from __future__ import annotations

from ..crdt import entry_wire_size


class DeltaSync:
    name = "delta"
    label = "Delta sync"

    def session(self, sim, dev, t):
        s = sim.begin(dev, t)
        server = sim.server
        sent = [dev.store.get(k) for k in dev.unacked]
        if not s.up(sum(entry_wire_size(e) for e in sent) + 10):
            return s.finish(False)
        changed = server.store.merge_all(sent)
        sim.server_changed(changed, s.t)

        sent_v = {e.key: e.version for e in sent}
        reply = [server.store.get(k) for k in server.keys_since(dev.last_seen_seq)
                 if sent_v.get(k) != server.store.version(k)]
        if not s.down(sum(entry_wire_size(e) for e in reply) + 10):
            return s.finish(False)
        dchanged = dev.store.merge_all(reply)
        dev.last_seen_seq = server.seq
        for k in sent_v:
            dev.unacked.pop(k, None)
        sim.device_changed(dev, dchanged, s.t)
        return s.finish(True)
