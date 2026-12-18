"""Open-Meteo hourly forecasts, batched across many points."""

from __future__ import annotations

import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import httpx

from trips.domain.forecast import HourlyForecast
from trips.domain.geo import LatLng
from trips.domain.risk import WeatherSample

from .base import ProviderError

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
BATCH_SIZE = 100  # points per request, to keep the GET URL short
PARALLEL_REQUESTS = 4  # one batch takes several seconds; run a few at once
RETRY_STATUSES = {429, 500, 502, 503, 504}


def parse_location(loc: dict) -> HourlyForecast | None:
    h = loc.get("hourly") or {}
    times = h.get("time") or []
    if not times:
        return None
    start = datetime.fromisoformat(times[0]).replace(tzinfo=UTC)
    cols = [h.get(k) or [None] * len(times) for k in HOURLY_VARS.split(",")]
    samples: list[WeatherSample | None] = []
    for wind, gust, rain, showers, snow in zip(*cols, strict=True):
        if wind is None or (rain is None and showers is None) or snow is None:
            # A gap in the series: keep the hour so indices stay aligned, but
            # with a sentinel that the service treats as "no data".
            samples.append(None)
            continue
        samples.append(
            WeatherSample(
                wind_mph=float(wind),
                gust_mph=float(gust or 0.0),
                rain_in_hr=float(rain or 0.0) + float(showers or 0.0),
                snow_in_hr=float(snow),
            )
        )
    return HourlyForecast(start=start, samples=tuple(samples))


class OpenMeteoWeather:
    def __init__(self, client: httpx.Client | None = None, base_url: str = FORECAST_URL):
        self.client = client or httpx.Client(timeout=30)
        self.base_url = base_url

    def forecasts(
        self, points: Sequence[LatLng], start: date, days: int
    ) -> list[HourlyForecast | None]:
        batches = [points[i : i + BATCH_SIZE] for i in range(0, len(points), BATCH_SIZE)]
        if not batches:
            return []

        def run(batch: Sequence[LatLng]) -> list[HourlyForecast | None]:
            return self._batch(batch, start, days)

        if len(batches) == 1:
            return run(batches[0])
        with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
            results = list(pool.map(run, batches))  # keeps batch order
        return [f for batch in results for f in batch]

    def _batch(
        self, points: Sequence[LatLng], start: date, days: int
    ) -> list[HourlyForecast | None]:
        params = {
            "latitude": ",".join(f"{p[0]:.4f}" for p in points),
            "longitude": ",".join(f"{p[1]:.4f}" for p in points),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            # A short, explicit window: response time grows steeply with its length.
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=days - 1)).isoformat(),
        }
        resp = self._get_with_retry(params)
        body = resp.json()
        locations = body if isinstance(body, list) else [body]
        if len(locations) != len(points):
            raise ProviderError(f"expected {len(points)} locations, got {len(locations)}")
        return [parse_location(loc) for loc in locations]

    def _get_with_retry(self, params: dict, attempts: int = 2) -> httpx.Response:
        for attempt in range(attempts):
            try:
                resp = self.client.get(self.base_url, params=params)
                if resp.status_code in RETRY_STATUSES and attempt + 1 < attempts:
                    time.sleep(1.5)
                    continue
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as e:
                raise ProviderError(f"weather request failed: {e}") from e
            except httpx.HTTPError as e:
                if attempt + 1 < attempts:
                    continue
                raise ProviderError(f"weather request failed: {e}") from e
        raise ProviderError("weather request failed after retries")
