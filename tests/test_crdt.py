"""The CRDT laws. If these fail, no sync result can be trusted."""

import itertools
import random

from zamsync.crdt import Entry, Store, diff_entries, diff_leaves


def random_entries(rng, n=200, records=30, fields=6, devices="ABC"):
    return [
        Entry(f"R{rng.randrange(records)}", f"f{rng.randrange(fields)}", f"v{rng.randrange(1000)}",
              float(rng.randrange(10_000)), rng.choice(devices))
        for _ in range(n)
    ]


def build(entries, name="s"):
    s = Store(name, fanout=4, depth=3)
    for e in entries:
        s.merge(e)
    return s


def test_merge_is_order_independent():
    rng = random.Random(1)
    entries = random_entries(rng)
    reference = build(entries).snapshot()
    for _ in range(20):
        shuffled = entries[:]
        rng.shuffle(shuffled)
        assert build(shuffled).snapshot() == reference


def test_merge_is_idempotent():
    rng = random.Random(2)
    entries = random_entries(rng)
    s = build(entries)
    before = s.snapshot()
    assert s.merge_all(entries) == set()
    assert s.snapshot() == before


def test_merging_replicas_in_any_grouping_converges():
    rng = random.Random(3)
    parts = [random_entries(rng, 80) for _ in range(3)]
    results = set()
    for order in itertools.permutations(range(3)):
        s = Store("x", fanout=4, depth=3)
        for i in order:
            s.merge_all(build(parts[i]).entries())
        results.add(tuple(sorted(s.snapshot().items())))
    assert len(results) == 1


def test_size_and_hash_track_state_not_history():
    rng = random.Random(4)
    entries = random_entries(rng)
    a = build(entries)
    b = build(list(reversed(entries)))
    assert a.size_bytes == b.size_bytes
    assert a.root == b.root
    assert a.tree == b.tree


def test_diff_finds_exactly_the_differing_keys():
    rng = random.Random(5)
    common = random_entries(rng, 300)
    a, b = build(common, "a"), build(common, "b")
    assert diff_leaves(a, b)[0] == []
    extra = Entry("R999", "f1", "new", 99_999.0, "A")
    a.merge(extra)
    ea, eb = diff_entries(a, b)
    assert extra in ea
    b.merge_all(ea)
    assert a.snapshot() == b.snapshot()
    assert a.root == b.root
