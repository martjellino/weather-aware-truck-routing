from datetime import UTC, datetime

import pytest

from trips import tokens
from trips.domain.grid import corridor_cells

DEP = datetime(2026, 12, 20, 15, 0, tzinfo=UTC)


def make(cells=None):
    cells = cells if cells is not None else corridor_cells([[(39.74, -104.99), (41.88, -87.62)]])
    return tokens.TripToken(cells=cells, departure=DEP, load_lb=42_000)


def test_round_trip_keeps_cells_departure_and_load():
    t = make()
    back = tokens.decode(tokens.encode(t))
    assert sorted(back.cells) == sorted(t.cells)
    assert back.departure == DEP
    assert back.load_lb == 42_000


def test_long_corridor_still_fits_in_a_url():
    # Denver to Chicago: about 1,000 mi of corridor, hundreds of cells.
    t = make()
    assert len(t.cells) > 200
    assert len(tokens.encode(t)) < 4_000


def test_tampered_token_is_rejected():
    token = tokens.encode(make())
    forged = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")
    with pytest.raises(tokens.InvalidTripToken):
        tokens.decode(forged)


@pytest.mark.parametrize("junk", ["", "nope", "a:b:c", "." * 10])
def test_garbage_is_rejected(junk):
    with pytest.raises(tokens.InvalidTripToken):
        tokens.decode(junk)


def test_expired_token_is_rejected(settings):
    token = tokens.encode(make())
    settings.TRIP_TOKEN_MAX_AGE = -1
    with pytest.raises(tokens.InvalidTripToken):
        tokens.decode(token)
