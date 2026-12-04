"""Data sources for the leaderboard service: API-Football (real) or built-in mock data."""
import os
import time
import requests

BASE_URL = "https://v3.football.api-sports.io"
PLACEHOLDER = "YOUR_API_FOOTBALL_KEY_HERE"
LEAGUES = {39: "Premier League", 140: "La Liga", 135: "Serie A", 78: "Bundesliga", 61: "Ligue 1", 253: "Major League Soccer"}


class ProviderError(Exception):
    def __init__(self, code, message, status=502):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class ApiFootball:
    name = "api-football"
    latest_season = None
    leagues = LEAGUES

    def __init__(self, key, ttl=60, session=None, base_url=BASE_URL):
        self._key, self._ttl, self._base = key, ttl, base_url
        self._session = session or requests
        self._cache = {}

    def _get(self, path, params):
        cache_key = (path, tuple(sorted(params.items())))
        hit = self._cache.get(cache_key)
        if hit and hit[0] > time.time():
            return hit[1]
        try:
            r = self._session.get(self._base + path, params=params, timeout=8, headers={"x-apisports-key": self._key})
        except requests.RequestException:
            raise ProviderError("upstream_unreachable", "Could not reach API-Football.", 502)
        if r.status_code != 200:
            raise ProviderError("upstream_error", f"API-Football returned HTTP {r.status_code}.", 502)
        data = r.json()
        errors = data.get("errors")
        if errors:
            text = str(errors).lower()
            if "rate" in text or "request" in text:
                raise ProviderError("rate_limited", "API-Football request limit reached. Try again later.", 429)
            if "token" in text or "key" in text:
                raise ProviderError("upstream_auth", "API-Football rejected the configured API key.", 502)
            if "plan" in text:      # e.g. the free plan only covers older seasons: say so instead of showing an empty table
                detail = " ".join(str(v) for v in errors.values()) if isinstance(errors, dict) else str(errors)
                raise ProviderError("plan_limit", f"Your API-Football plan cannot access season {params.get('season')}. {detail}", 403)
            raise ProviderError("upstream_error", "API-Football reported an error.", 502)
        resp = data.get("response", [])
        self._cache[cache_key] = (time.time() + self._ttl, resp)
        return resp

    def top(self, stat, league, season):
        path = "/players/topscorers" if stat == "goals" else "/players/topassists"
        return self._get(path, {"league": league, "season": season})


class MockProvider:
    name = "mock"

    def __init__(self):
        import board_mock
        self._d = board_mock
        self.latest_season = board_mock.LATEST_SEASON
        self.leagues = board_mock.LEAGUES

    def top(self, stat, league, season):
        return self._d.TOP.get((league, season), [])


def get_provider():
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if os.environ.get("USE_MOCK") == "1" or not key or key == PLACEHOLDER:
        return MockProvider()
    return ApiFootball(key, ttl=int(os.environ.get("BOARD_CACHE_TTL", "60")))
