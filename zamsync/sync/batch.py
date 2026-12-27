"""B0: batch upload with record-level last-writer-wins (the common REST baseline).

One round trip. The phone uploads every record it changed. The server keeps a
record only if its 'updated_at' is newer than the server's copy, then returns
records other phones changed since the last sync, plus its own copy of any
record it rejected. Simple and cheap, but when two phones edit different
fields of the same record offline, one phone's edit is silently lost.
"""

from __future__ import annotations


class BatchSync:
    name = "batch"
    label = "Batch upload"

    def session(self, sim, dev, t):
        s = sim.begin(dev, t)
        server = sim.server
        recs = sorted({k[0] for k in dev.unacked})
        payload = sum(dev.store.record_size(r) + 20 for r in recs) + 12
        if not s.up(payload):
            return s.finish(False)

        changed, accepted, rejected = set(), set(), set()
        for r in recs:
            local_v = dev.store.record_version(r)
            server_v = server.store.record_version(r)
            if server_v is None or local_v > server_v:
                for e in dev.store.record(r).values():
                    if server.store.put(e):      # whole-record overwrite
                        changed.add(e.key)
                accepted.add(r)
            else:
                rejected.add(r)
        sim.server_changed(changed, s.t)

        to_send = (server.records_since(dev.last_seen_rec_seq) - accepted) | rejected
        payload = sum(server.store.record_size(r) + 20 for r in to_send) + 10 * len(recs)
        if not s.down(payload):
            return s.finish(False)

        dchanged = set()
        for r in to_send:
            server_v = server.store.record_version(r)
            local_v = dev.store.record_version(r)
            if local_v is None or server_v > local_v or r in rejected:
                for e in server.store.record(r).values():
                    if dev.store.put(e):
                        dchanged.add(e.key)
        dev.last_seen_rec_seq = server.rec_seq
        for k in [k for k in dev.unacked if k[0] in recs]:
            del dev.unacked[k]
        sim.device_changed(dev, dchanged, s.t)
        return s.finish(True)
