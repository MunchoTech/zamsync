from types import SimpleNamespace

import pytest

from zamsync.network import CostModel, Link
from zamsync.photos import send_photos
from zamsync.schedulers import SCHEDULERS
from zamsync.sim import Session, run
from zamsync.sync import METHODS
from zamsync.traces import Segment, Trace, synthesize
from zamsync.workload import Photo, generate


def phone(*photos):
    return SimpleNamespace(photos=list(photos), photo_offset=0, conn_until=-1.0)


def session(dev, spans, t=0.0):
    """spans: (state, seconds, kbps)"""
    segs, start = [], 0.0
    for state, seconds, kbps in spans:
        segs.append(Segment(start, start + seconds, state, 100, kbps, kbps, 0.0))
        start += seconds
    cost = CostModel()
    return Session(SimpleNamespace(link=Link(Trace(segs), cost), cost=cost), dev, t)


def test_photos_do_not_change_the_form_workload():
    assert generate(days=2, seed=1).writes == generate(days=2, seed=1, photos_per_day=5).writes
    assert generate(days=2, seed=1).photos == []


def test_photos_are_sent_oldest_first():
    first, second = Photo(0, "A", "p1", 1000), Photo(1, "A", "p2", 1000)
    dev = phone(first, second)
    ok, delivered = send_photos(session(dev, [("up", 600, 800)]), dev)
    assert ok and [p for p, _ in delivered] == [first, second] and not dev.photos


def test_failed_photo_stays_in_the_queue():
    dev = phone(Photo(0, "A", "p1", 1_000_000))
    ok, delivered = send_photos(session(dev, [("up", 5, 800), ("down", 60, 0)]), dev)
    assert not ok and not delivered and len(dev.photos) == 1


@pytest.mark.parametrize("scheduler", list(SCHEDULERS))
def test_photos_arrive_and_records_still_converge(scheduler):
    trace, schedule = synthesize("urban", days=2, seed=1)
    wl = generate(days=2, seed=1, photos_per_day=5, shared_records=30)
    r = run(trace, schedule, wl, METHODS["delta"], SCHEDULERS[scheduler], seed=1)
    assert r["converged"] and r["lost_updates"] == 0
    assert r["photos_taken"] > 0
    assert r["photos_delivered"] == r["photos_taken"]
    assert r["photo_mb_billed"] >= r["photo_mb_delivered"]


def test_chunked_upload_resumes_where_it_stopped():
    photo = Photo(0, "A", "p1", 300_000)
    dev = phone(photo)
    # 800 kbps moves about 100 kB/s, so the first window is too short for the photo.
    ok, _ = send_photos(session(dev, [("up", 2, 800), ("down", 60, 0)]), dev, chunk_bytes=32_000)
    saved = dev.photo_offset
    assert not ok and 0 < saved < photo.size

    second = session(dev, [("up", 600, 800)])
    ok, delivered = send_photos(second, dev, chunk_bytes=32_000)
    assert ok and len(delivered) == 1 and dev.photo_offset == 0
    assert photo.size - saved <= second.up_bytes < photo.size


def test_whole_upload_starts_again_after_a_failure():
    dev = phone(Photo(0, "A", "p1", 300_000))
    send_photos(session(dev, [("up", 2, 800), ("down", 60, 0)]), dev)
    assert dev.photo_offset == 0


def test_chunk_size_must_be_positive():
    dev = phone(Photo(0, "A", "p1", 1000))
    with pytest.raises(ValueError):
        send_photos(session(dev, [("up", 60, 800)]), dev, chunk_bytes=0)
