"""Data sources for the stats microservice: API-Football (real) or built-in mock data. Same method names on both."""
import os
import time
import requests

BASE_URL = "https://v3.football.api-sports.io"
PLACEHOLDER = "YOUR_API_FOOTBALL_KEY_HERE"
CALL_TIMEOUT = 8          # seconds per upstream call; a page needs at most 3 in a row, so it stays under 30 s


class ProviderError(Exception):
    def __init__(self, code, message, status=502):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class ApiFootball:
    name = "api-football"
    latest_season = None

    def __init__(self, key, ttl=300, session=None, base_url=BASE_URL):
        self._key, self._ttl, self._base = key, ttl, base_url
        self._session = session or requests
        self._cache = {}

    def _get(self, path, params):
        cache_key = (path, tuple(sorted(params.items())))
        hit = self._cache.get(cache_key)
        if hit and hit[0] > time.time():
            return hit[1]
        try:
            r = self._session.get(self._base + path, params=params, timeout=CALL_TIMEOUT,
                                  headers={"x-apisports-key": self._key})
        except requests.RequestException:
            raise ProviderError("upstream_unreachable", "Could not reach API-Football.", 502)
        if r.status_code != 200:
            raise ProviderError("upstream_error", f"API-Football returned HTTP {r.status_code}.", 502)
        data = r.json()
        errors = data.get("errors")
        if errors:       # API-Football reports many problems as HTTP 200 with an 'errors' field
            text = str(errors).lower()
            if "rate" in text or "request" in text:
                raise ProviderError("rate_limited", "API-Football request limit reached. Try again later.", 429)
            if "token" in text or "key" in text:
                raise ProviderError("upstream_auth", "API-Football rejected the configured API key.", 502)
            if "plan" in text:     # e.g. the free plan only allows some seasons
                return []
            raise ProviderError("upstream_error", "API-Football reported an error.", 502)
        resp = data.get("response", [])
        self._cache[cache_key] = (time.time() + self._ttl, resp)
        return resp

    # players
    def search_players(self, name):
        return [{"id": r["player"]["id"], "name": r["player"].get("name"), "age": r["player"].get("age"),
                 "nationality": r["player"].get("nationality")} for r in self._get("/players/profiles", {"search": name})]

    def player_season(self, pid, season):
        """-> (player info dict or None, list of statistics entries for that season)"""
        rows = self._get("/players", {"id": pid, "season": season})
        return (rows[0]["player"], rows[0].get("statistics", [])) if rows else (None, [])

    # teams
    def search_teams(self, name):
        return [{"id": r["team"]["id"], "name": r["team"].get("name"), "country": r["team"].get("country")}
                for r in self._get("/teams", {"search": name})]

    def team(self, tid):
        rows = self._get("/teams", {"id": tid})
        return rows[0]["team"] if rows else None

    def team_league(self, tid, season):
        """The team's domestic league for that season (first competition of type 'League')."""
        for r in self._get("/leagues", {"team": tid, "season": season}):
            if r["league"].get("type") == "League":
                return {"id": r["league"]["id"], "name": r["league"]["name"]}
        return None

    def team_statistics(self, tid, league_id, season):
        rows = self._get("/teams/statistics", {"team": tid, "league": league_id, "season": season})
        return rows if isinstance(rows, dict) else {}

    def team_standing(self, tid, league_id, season):
        rows = self._get("/standings", {"team": tid, "league": league_id, "season": season})
        for r in rows:
            for group in r["league"].get("standings", []):
                for s in group:
                    if s["team"]["id"] == tid:
                        return {"rank": s["rank"], "points": s["points"], "description": s.get("description")}
        return None


class MockProvider:
    name = "mock"

    def __init__(self):
        import stats_mock
        self._d = stats_mock
        self.latest_season = stats_mock.LATEST_SEASON

    def search_players(self, name):
        n = name.lower()
        return [{"id": pid, **p["profile"]} for pid, p in self._d.PLAYERS.items() if n in p["profile"]["name"].lower()]

    def player_season(self, pid, season):
        p = self._d.PLAYERS.get(pid)
        return (p["profile"], p["seasons"].get(season, [])) if p else (None, [])

    def search_teams(self, name):
        n = name.lower()
        return [{"id": tid, **t["info"]} for tid, t in self._d.TEAMS.items() if n in t["info"]["name"].lower()]

    def team(self, tid):
        t = self._d.TEAMS.get(tid)
        return {"id": tid, **t["info"]} if t else None

    def team_league(self, tid, season):
        return self._d.LEAGUE if season in self._d.TEAMS.get(tid, {}).get("seasons", {}) else None

    def team_statistics(self, tid, league_id, season):
        return self._d.TEAMS.get(tid, {}).get("seasons", {}).get(season, {}).get("stats", {})

    def team_standing(self, tid, league_id, season):
        return self._d.TEAMS.get(tid, {}).get("seasons", {}).get(season, {}).get("standing")


def get_provider():
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if os.environ.get("USE_MOCK") == "1" or not key or key == PLACEHOLDER:
        return MockProvider()
    return ApiFootball(key, ttl=int(os.environ.get("STATS_CACHE_TTL", "300")))
