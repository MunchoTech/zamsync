"""The replicated data type every sync method shares.

Each form field of each record is a last-writer-wins (LWW) register. A replica
(phone or server) is a map from (record_id, field) to the latest Entry it has
seen. Merging two replicas keeps, for every key, the entry with the highest
version, where a version is (timestamp, device_id). That merge is commutative,
associative and idempotent, so replicas converge no matter how often or in
what order they exchange entries. That property is what makes it a CRDT.

The Store also keeps two things incrementally so the simulator stays fast:
  * the encoded wire size of the whole state (used by full-state sync), and
  * a Merkle tree of XOR set-hashes (used by digest sync and for diffing).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Iterator

Key = tuple[str, str]          # (record_id, field)
Version = tuple[float, str]    # (timestamp_seconds, device_id)


@dataclass(frozen=True, slots=True)
class Entry:
    record: str
    field: str
    value: str
    ts: float
    dev: str

    @property
    def key(self) -> Key:
        return (self.record, self.field)

    @property
    def version(self) -> Version:
        return (self.ts, self.dev)


@lru_cache(maxsize=None)
def _key_hash(record: str, field: str) -> int:
    digest = hashlib.blake2b(f"{record}\x1f{field}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


def entry_wire_size(e: Entry) -> int:
    """Bytes this entry takes in a compact JSON array, e.g. ["HH-00012","bp","120/80",3600.123,"A"]."""
    return len(json.dumps([e.record, e.field, e.value, round(e.ts, 3), e.dev], separators=(",", ":"))) + 1


def entry_hash(e: Entry) -> int:
    digest = hashlib.blake2b(
        f"{e.record}\x1f{e.field}\x1f{e.value}\x1f{e.ts!r}\x1f{e.dev}".encode(), digest_size=8
    ).digest()
    return int.from_bytes(digest, "big")


class Store:
    """One replica: an LWW map with incremental size and Merkle hashes."""

    def __init__(self, name: str, fanout: int = 16, depth: int = 3):
        self.name = name
        self.fanout = fanout
        self.depth = depth
        self.leaves = fanout ** depth
        self.records: dict[str, dict[str, Entry]] = {}
        self.size_bytes = 0
        self._size: dict[Key, int] = {}
        self._hash: dict[Key, int] = {}
        self._leaf_keys: dict[int, set[Key]] = {}
        # tree[l] holds fanout**l node hashes; tree[depth] are the leaves.
        self.tree: list[list[int]] = [[0] * (fanout ** lvl) for lvl in range(depth + 1)]

    # ------------------------------------------------------------------ reads
    def get(self, key: Key) -> Entry | None:
        rec = self.records.get(key[0])
        return rec.get(key[1]) if rec else None

    def version(self, key: Key) -> Version | None:
        e = self.get(key)
        return e.version if e else None

    def record(self, record_id: str) -> dict[str, Entry]:
        return self.records.get(record_id, {})

    def record_version(self, record_id: str) -> Version | None:
        """Record-level 'updated_at', as a naive REST API would keep it."""
        rec = self.records.get(record_id)
        if not rec:
            return None
        return max(e.version for e in rec.values())

    def record_size(self, record_id: str) -> int:
        return sum(self._size[(record_id, f)] for f in self.records.get(record_id, {}))

    def entries(self) -> Iterator[Entry]:
        for rec in self.records.values():
            yield from rec.values()

    def __len__(self) -> int:
        return len(self._size)

    def snapshot(self) -> dict[Key, tuple[str, float, str]]:
        return {e.key: (e.value, e.ts, e.dev) for e in self.entries()}

    def leaf_of(self, key: Key) -> int:
        return _key_hash(*key) % self.leaves

    def leaf_entries(self, leaf: int) -> list[Entry]:
        return [self.get(k) for k in self._leaf_keys.get(leaf, ())]  # type: ignore[misc]

    @property
    def root(self) -> int:
        return self.tree[0][0]

    # ----------------------------------------------------------------- writes
    def put(self, e: Entry) -> bool:
        """Set unconditionally. Returns True if the stored entry changed."""
        key = e.key
        old = self.get(key)
        if old == e:
            return False
        new_hash = entry_hash(e)
        old_hash = self._hash.get(key, 0)
        new_size = entry_wire_size(e)
        self.size_bytes += new_size - self._size.get(key, 0)
        self._size[key] = new_size
        self._hash[key] = new_hash
        self.records.setdefault(e.record, {})[e.field] = e
        leaf = self.leaf_of(key)
        self._leaf_keys.setdefault(leaf, set()).add(key)
        delta = old_hash ^ new_hash
        node = leaf
        for lvl in range(self.depth, -1, -1):
            self.tree[lvl][node] ^= delta
            node //= self.fanout
        return True

    def merge(self, e: Entry) -> bool:
        """LWW merge of one entry. Returns True if this replica changed."""
        cur = self.get(e.key)
        if cur is not None and cur.version >= e.version:
            return False
        return self.put(e)

    def merge_all(self, entries: Iterable[Entry]) -> set[Key]:
        return {e.key for e in entries if self.merge(e)}


def diff_leaves(a: Store, b: Store) -> tuple[list[int], list[int]]:
    """Walk both Merkle trees top-down.

    Returns (differing_leaves, hashes_compared_per_level) where the second list
    counts how many node hashes a digest protocol would send at each level
    below the root. Both stores must share fanout and depth.
    """
    if a.root == b.root:
        return [], []
    frontier = [0]
    per_level: list[int] = []
    for lvl in range(1, a.depth + 1):
        children = [c for node in frontier for c in range(node * a.fanout, (node + 1) * a.fanout)]
        per_level.append(len(children))
        frontier = [c for c in children if a.tree[lvl][c] != b.tree[lvl][c]]
        if not frontier:
            break
    return frontier, per_level


def diff_entries(a: Store, b: Store) -> tuple[list[Entry], list[Entry]]:
    """Entries in leaves where a and b differ: (a's entries, b's entries)."""
    leaves, _ = diff_leaves(a, b)
    ea = [e for leaf in leaves for e in a.leaf_entries(leaf)]
    eb = [e for leaf in leaves for e in b.leaf_entries(leaf)]
    return ea, eb
