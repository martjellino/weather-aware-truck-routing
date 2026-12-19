"""Trip tokens: what the heatmap request needs, signed and carried by the client.

The API keeps no state between requests (serverless instances share no memory),
so the trip response hands the client a signed token instead of a stored id.
The signature stops a client from asking for an arbitrary corridor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.core import signing

from trips.domain.grid import Cell

_SALT = "trips.heatmap"


@dataclass(frozen=True)
class TripToken:
    cells: list[Cell]
    departure: datetime
    load_lb: float


class InvalidTripToken(Exception):
    """Tampered, malformed or expired."""


def encode(t: TripToken) -> str:
    # Rows and columns are delta-encoded: neighbouring cells compress far better.
    flat: list[int] = []
    prev = (0, 0)
    for r, c in sorted(t.cells):
        flat += [r - prev[0], c - prev[1]]
        prev = (r, c)
    data = {"c": flat, "d": t.departure.isoformat(), "l": t.load_lb}
    return signing.dumps(data, salt=_SALT, compress=True)


def decode(token: str) -> TripToken:
    try:
        data = signing.loads(token, salt=_SALT, max_age=settings.TRIP_TOKEN_MAX_AGE)
        flat = data["c"]
        cells: list[Cell] = []
        r = c = 0
        for i in range(0, len(flat), 2):
            r, c = r + flat[i], c + flat[i + 1]
            cells.append((r, c))
        return TripToken(cells, datetime.fromisoformat(data["d"]), float(data["l"]))
    except (signing.BadSignature, KeyError, TypeError, ValueError, IndexError) as e:
        raise InvalidTripToken from e
