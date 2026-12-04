"""Data providers. Both return the 'response' list in API-Football v3 format,
so the analysis code is identical for real and mock data."""
import os
import time
import requests

BASE_URL = "https://v3.football.api-sports.io"
PLACEHOLDER = "YOUR_API_FOOTBALL_KEY_HERE"
LIVE_STATUSES = {
    "1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT",
}


class ProviderError(Exception):
    """Raised when the upstream data source fails."""
    def __init__(self, code, message, status=502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class ApiFootball:
    name = "api-football"

    def __init__(self, key, ttl=10, session=None,
                 base_url=BASE_URL):
        self._key = key
        self._ttl = ttl
        self._base = base_url
        self._session = session or requests
        self._cache = {}

    def _get(self, path, params):
        cache_key = (path, tuple(sorted(params.items())))
        hit = self._cache.get(cache_key)
        if hit and hit[0] > time.time():
            return hit[1]
        try:
            resp = self._session.get(
                self._base + path, params=params,
                timeout=5,
                headers={"x-apisports-key": self._key},
            )
        except requests.RequestException:
            raise ProviderError(
                "upstream_unreachable",
                "Could not reach API-Football.", 502,
            )
        if resp.status_code != 200:
            raise ProviderError(
                "upstream_error",
                "API-Football returned HTTP"
                f" {resp.status_code}.", 502,
            )
        data = resp.json()
        errors = data.get("errors")
        # API-Football reports many problems as HTTP 200
        if errors:
            text = str(errors).lower()
            if "rate" in text or "request" in text:
                raise ProviderError(
                    "rate_limited",
                    "API-Football request limit reached."
                    " Try again later.", 429,
                )
            if "token" in text or "key" in text:
                raise ProviderError(
                    "upstream_auth",
                    "API-Football rejected the"
                    " configured API key.", 502,
                )
            raise ProviderError(
                "upstream_error",
                "API-Football reported an error.", 502,
            )
        cached = (
            time.time() + self._ttl,
            data.get("response", []),
        )
        self._cache[cache_key] = cached
        return cached[1]

    def live_fixtures(self):
        return self._get("/fixtures", {"live": "all"})

    def fixture(self, fixture_id):
        rows = self._get("/fixtures", {"id": fixture_id})
        return rows[0] if rows else None

    def statistics(self, fixture_id):
        return self._get(
            "/fixtures/statistics",
            {"fixture": fixture_id},
        )

    def events(self, fixture_id):
        return self._get(
            "/fixtures/events",
            {"fixture": fixture_id},
        )

    def players(self, fixture_id):
        return self._get(
            "/fixtures/players",
            {"fixture": fixture_id},
        )


class MockProvider:
    name = "mock"

    def __init__(self):
        import mock_data
        self._data = mock_data

    def live_fixtures(self):
        return [
            f for f in self._data.FIXTURES.values()
            if f["fixture"]["status"]["short"]
            in LIVE_STATUSES
        ]

    def fixture(self, fixture_id):
        return self._data.FIXTURES.get(fixture_id)

    def statistics(self, fixture_id):
        return self._data.STATISTICS.get(fixture_id, [])

    def events(self, fixture_id):
        return self._data.EVENTS.get(fixture_id, [])

    def players(self, fixture_id):
        return self._data.PLAYERS.get(fixture_id, [])


def get_provider():
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    use_mock = os.environ.get("USE_MOCK") == "1"
    if use_mock or not key or key == PLACEHOLDER:
        return MockProvider()
    ttl = int(os.environ.get("CACHE_TTL", "10"))
    return ApiFootball(key, ttl=ttl)
