"""UUIDv7 identifiers (ADR-015, RFC 9562 §5.7).

Python 3.12 has no ``uuid.uuid7``; this implementation keeps IDs sortable by
creation time: 48-bit Unix milliseconds, version 7, RFC variant, 74 random bits.
"""

import secrets
import time
import uuid


def uuid7(timestamp_ms: int | None = None) -> uuid.UUID:
    ms = time.time_ns() // 1_000_000 if timestamp_ms is None else timestamp_ms
    if not 0 <= ms < 1 << 48:
        raise ValueError("timestamp out of range for UUIDv7")
    rand_a = secrets.randbits(12)
    rand_b = secrets.randbits(62)
    value = (ms << 80) | (0x7 << 76) | (rand_a << 64) | (0b10 << 62) | rand_b
    return uuid.UUID(int=value)
