import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
import pytest
import stats_logic as logic
from stats_app import create_app
from stats_provider import ApiFootball, MockProvider, ProviderError, get_provider


@pytest.fixture
def client():
    return create_app(MockProvider(), season=2026).test_client()


# ---------- pure logic ----------
def test_season_runs_august_to_may():
    from datetime import date
    assert logic.current_season(date(2026, 12, 4)) == 2026 and logic.current_season(date(2027, 3, 1)) == 2026
    assert logic.season_label(2026) == "2026/27"


def test_combine_weights_rating_by_minutes_and_computes_per90():
    rows = [logic.competition_row({"games": {"minutes": 1000, "rating": "7.0"}, "goals": {"total": 5}}),
            logic.competition_row({"games": {"minutes": 500, "rating": "8.0"}, "goals": {"total": 4}})]
    t = logic.combine(rows)
    assert t["goals"] == 9 and t["minutes"] == 1500 and t["rating"] == 7.33 and t["goals_per_90"] == 0.54


def test_missing_values_become_zero_or_none():
    r = logic.competition_row({"games": {}, "goals": {"total": None}})
    assert r["goals"] == 0 and r["rating"] is None and logic.combine([r])["goals_per_90"] is None


def test_team_season_derived_numbers():
    stats = {"fixtures": {"played": {"total": 10}, "wins": {"total": 6}, "draws": {"total": 2}, "loses": {"total": 2}},
             "goals": {"for": {"total": {"total": 20}}, "against": {"total": {"total": 8}}}, "form": "LWWDWWW"}
    s = logic.team_season(2026, {"id": 39, "name": "L"}, stats, {"rank": 2, "points": 20})
    assert s["goal_difference"] == 12 and s["goals_for_per_game"] == 2.0 and s["form"] == "WDWWW" and s["xg_per_game"] is None
    assert s["standing"]["rank"] == 2


# ---------- player pages ----------
def test_player_page_shows_current_and_previous_season(client):
    r = client.get("/players/101")
    assert r.status_code == 200 and b"2026/27" in r.data and b"2025/26" in r.data and b"2024/25" not in r.data


def test_player_totals_match_source(client):
    d = client.get("/api/players/101?seasons=3").get_json()
    assert [s["label"] for s in d["seasons"]] == ["2026/27", "2025/26", "2024/25"]
    assert [s["totals"]["goals"] for s in d["seasons"]] == [10, 19, 15] and d["career"]["goals"] == 44
    assert d["seasons"][2]["teams"] == ["Ridgeline SC", "Harbor FC"]      # mid-season transfer is summed, not lost


def test_player_with_no_stats_is_404(client):
    assert client.get("/players/1").status_code == 404
    assert client.get("/api/players/1").get_json()["error"]["code"] == "player_not_found"


def test_seasons_parameter_validated(client):
    assert client.get("/players/101?seasons=0").status_code == 400
    assert client.get("/api/players/101?seasons=abc").get_json()["error"]["code"] == "bad_parameter"


# ---------- team pages ----------
def test_team_page_has_standings_goals_and_xg(client):
    t = client.get("/api/teams/700").get_json()
    s = t["seasons"][0]
    assert s["label"] == "2026/27" and s["standing"]["rank"] == 1 and s["goals_for"] == 33 and s["goals_against"] == 10
    assert s["xg_per_game"] == 2.15 and s["goals_for_per_game"] == 2.2
    page = client.get("/teams/700").data
    assert b"League position" in page and b"xG per game" in page


def test_team_with_only_current_season_still_renders(client):
    assert len(client.get("/api/teams/801").get_json()["seasons"]) == 1


def test_unknown_team_is_404(client):
    assert client.get("/teams/5").status_code == 404


# ---------- search / misc ----------
def test_search_finds_player_and_team(client):
    assert client.get("/api/search?type=player&q=duarte").get_json()["results"][0]["id"] == 101
    assert client.get("/api/search?type=team&q=harbor").get_json()["results"][0]["id"] == 700
    assert b"Nothing found" in client.get("/search?type=team&q=zzzz").data


def test_search_validation(client):
    assert client.get("/search?q=ab").status_code == 400 and client.get("/api/search?type=coach&q=abcd").status_code == 400


def test_html_escaping(client):
    page = client.get("/search?type=player&q=%3Cscript%3Ealert(1)%3C/script%3E").data
    assert b"<script>alert" not in page and b"&lt;script&gt;alert" in page


def test_health(client):
    j = client.get("/health").get_json()
    assert j["status"] == "ok" and j["data_source"] == "mock"


# ---------- real provider (no network) ----------
class FakeSession:
    def __init__(self, payload, status=200):
        self.payload, self.status, self.calls = payload, status, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, params, timeout))
        s = self
        class R:
            status_code = s.status
            def json(self): return s.payload
        return R()


def test_api_provider_parses_player_and_caches():
    sess = FakeSession({"errors": [], "response": [{"player": {"id": 1, "name": "X"}, "statistics": [{"games": {"minutes": 90}}]}]})
    p = ApiFootball("k", session=sess)
    info, stats = p.player_season(1, 2026)
    p.player_season(1, 2026)
    assert info["name"] == "X" and len(stats) == 1 and len(sess.calls) == 1 and sess.calls[0][2] == 8


def test_api_provider_error_mapping():
    with pytest.raises(ProviderError) as e:
        ApiFootball("k", session=FakeSession({"errors": {"rateLimit": "Too many requests"}, "response": []})).team(1)
    assert e.value.status == 429
    with pytest.raises(ProviderError) as e:
        ApiFootball("k", session=FakeSession({}, status=500)).team(1)
    assert e.value.code == "upstream_error"


def test_api_provider_free_plan_season_block_is_treated_as_no_data():
    p = ApiFootball("k", session=FakeSession({"errors": {"plan": "Free plans do not have access to this season"}, "response": []}))
    assert p.player_season(1, 2026) == (None, [])


def test_provider_error_becomes_json_or_html(client):
    class Down(MockProvider):
        def team(self, tid): raise ProviderError("upstream_unreachable", "Could not reach API-Football.", 502)
    c = create_app(Down(), season=2026).test_client()
    assert c.get("/api/teams/700").get_json()["error"]["code"] == "upstream_unreachable"
    assert c.get("/teams/700").status_code == 502


def test_get_provider_falls_back_to_mock(monkeypatch):
    monkeypatch.setenv("API_FOOTBALL_KEY", "YOUR_API_FOOTBALL_KEY_HERE")
    assert get_provider().name == "mock"
    monkeypatch.setenv("API_FOOTBALL_KEY", "real"); monkeypatch.setenv("USE_MOCK", "0")
    assert get_provider().name == "api-football"


def test_season_env_sets_default_for_live_source_only(monkeypatch):
    def Live():
        p = MockProvider(); p.latest_season = None     # behaves like the live source for season handling
        return p
    monkeypatch.setenv("SEASON", "2023")
    assert create_app(Live()).test_client().get("/health").get_json()["current_season"] == 2023
    assert create_app(MockProvider()).test_client().get("/health").get_json()["current_season"] == 2026


def test_not_found_on_live_source_mentions_free_plan_hint():
    def Live():
        p = MockProvider(); p.latest_season = None     # behaves like the live source for season handling
        return p
    msg = create_app(Live(), season=2026).test_client().get("/api/players/1").get_json()["error"]["message"]
    assert "SEASON=2023" in msg
    assert "SEASON=2023" not in create_app(MockProvider(), season=2026).test_client().get("/api/players/1").get_json()["error"]["message"]
