"""Photo attachments: files too big to treat like form fields.

A photo never changes after it is taken, so it needs no merging, only
delivery. Photos wait in a queue on the phone and go out after the form
fields, so a large file cannot hold up the small, important data.
"""

from __future__ import annotations

ACK_BYTES = 16


def send_photos(session, dev, chunk_bytes: int | None = None) -> tuple[bool, list]:
    """Send queued photos, oldest first, stopping at the first failure.

    With chunk_bytes=None each photo is one request, so a dropped link loses
    all progress. Otherwise it goes up in chunks, and dev.photo_offset records
    how much of the first photo the server has acknowledged. The next session
    continues from there. The price is extra headers and round trips.

    Returns (all sent, photos delivered as (photo, time) pairs).
    """
    if chunk_bytes is not None and chunk_bytes <= 0:
        raise ValueError("chunk_bytes must be positive")
    delivered = []
    while dev.photos:
        photo = dev.photos[0]
        while dev.photo_offset < photo.size:
            left = photo.size - dev.photo_offset
            size = min(chunk_bytes or left, left)
            if not (session.up(size) and session.down(ACK_BYTES)):
                return False, delivered
            dev.photo_offset += size      # only after the server's acknowledgement
        dev.photo_offset = 0
        dev.photos.pop(0)
        delivered.append((photo, session.t))
    return True, delivered
