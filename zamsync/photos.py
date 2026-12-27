"""Photo attachments: files too big to treat like form fields.

A photo never changes after it is taken, so it needs no merging, only
delivery. Photos wait in a queue on the phone and go out after the form
fields, so a large file cannot hold up the small, important data.
"""

from __future__ import annotations

ACK_BYTES = 16


def send_photos(session, dev) -> tuple[bool, list]:
    """Send queued photos, oldest first, stopping at the first failure.

    Returns (all sent, photos delivered as (photo, time) pairs).
    """
    delivered = []
    while dev.photos:
        photo = dev.photos[0]
        if not (session.up(photo.size) and session.down(ACK_BYTES)):
            return False, delivered
        dev.photos.pop(0)
        delivered.append((photo, session.t))
    return True, delivered
