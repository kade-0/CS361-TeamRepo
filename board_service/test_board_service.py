import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from board_app import create_app
from board_logic import current_season, leaderboard, season_label
from board_provider import ApiFootball, MockProvider, ProviderError, get_provider


@pytest.fixture
def client():
    return create_app(MockProvider(), season=2026).test_client()


def item(pid, name, goals, assists=0, minutes=1000, team="T"):
    return {"player": {"id": pid, "name": name}, "statistics": [{"team": {"id": 1, "name": team},
            "games": {"appearences": 10, "minutes": minutes}, "goals": {"total": goals, "assists": assists}}]}


# ---------- logic ----------
def test_sorted_highest_to_lowest_even_if_source_is_not():
    rows = leaderboard([item(1, "A", 3), item(2, "B", 9), item(3, "C", 5)], "goals", 10)
    assert [r["name"] for r in rows] == ["B", "C", "A"] and [r["value"] for r in rows] == [9, 5, 3]


def test_ties_share_a_rank_and_next_rank_skips():
    rows = leaderboard([item(1, "A", 9), item(2, "B", 5), item(3, "C", 5), item(4, "D", 2)], "goals", 10)
    assert [r["rank"] for r in rows] == [1, 2, 2, 4]


def test_tiebreak_is_other_stat_then_fewer_minutes_then_name():
    rows = leaderboard([item(1, "Zed", 5, 1, 900), item(2, "Amy", 5, 1, 900), item(3, "Bob", 5, 4, 2000), item(4, "Cal", 5, 1, 500)], "goals", 10)
    assert [r["name"] for r in rows] == ["Bob", "Cal", "Amy", "Zed"]


def test_assists_ranking_and_limit():
    rows = leaderboard([item(1, "A", 9, 1), item(2, "B", 1, 7), item(3, "C", 2, 3)], "assists", 2)
    assert [r["name"] for r in rows] == ["B", "C"]


def test_players_with_zero_or_missing_stat_are_left_out():
    rows = leaderboard([item(1, "A", 0), {"player": {"id": 2, "name": "B"}}, item(3, "C", 1)], "goals", 10)
    assert [r["name"] for r in rows] == ["C"]


def test_season_helpers():
    from datetime import date
    assert current_season(date(2026, 12, 4)) == 2026 and current_season(date(2027, 2, 1)) == 2026 and season_label(2026) == "2026/27"


# ---------- API ----------
def test_api_returns_descending_leaders_with_metadata(client):
    d = client.get("/api/leaderboard?limit=20").get_json()
    values = [r["value"] for r in d["leaders"]]
    assert values == sorted(values, reverse=True) and d["leaders"][0]["name"] == "A. Berg" and d["leaders"][0]["rank"] == 1
    assert d["league"]["name"] == "Premier League" and d["season_label"] == "2026/27" and d["as_of"] and d["count"] == len(d["leaders"])


def test_assists_endpoint_and_default_limit(client):
    d = client.get("/api/leaderboard?stat=assists").get_json()
    assert d["leaders"][0]["name"] == "L. Brandt" and d["count"] == 10


def test_previous_season_is_available(client):
    assert client.get("/api/leaderboard?season=2025").get_json()["leaders"][0]["value"] == 19


@pytest.mark.parametrize("query", ["stat=cards", "league=140", "league=abc", "season=1999", "season=2027", "limit=0", "limit=51", "limit=x"])
def test_bad_parameters_are_400_json(client, query):
    r = client.get("/api/leaderboard?" + query)
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "bad_parameter"


def test_season_with_no_data_is_empty_not_an_error(client):
    d = client.get("/api/leaderboard?season=2010").get_json()
    assert d["count"] == 0 and d["leaders"] == []


def test_leagues_endpoint_and_health(client):
    assert client.get("/api/leagues").get_json()["leagues"] == [{"id": 39, "name": "Premier League"}]
    assert client.get("/health").get_json()["status"] == "ok"


# ---------- page ----------
def test_page_shows_button_table_and_player_links(client):
    page = client.get("/").data.decode()
    assert "Display leaderboard" in page and "A. Berg" in page and 'href="http://127.0.0.1:5002/players/501"' in page and 'target="_top"' in page


def test_player_link_template_is_configurable():
    c = create_app(MockProvider(), season=2026, player_url="http://hub/stats?path=/players/{id}").test_client()
    assert 'href="http://hub/stats?path=/players/501"' in c.get("/").data.decode()


def test_page_errors_are_html(client):
    r = client.get("/?stat=nope")
    assert r.status_code == 400 and b"stat must be one of" in r.data


def test_empty_state_message(client):
    assert b"No data for this league and season" in client.get("/?season=2010").data


# ---------- real provider (no network) ----------
class FakeSession:
    def __init__(self, payload, status=200):
        self.payload, self.status, self.calls = payload, status, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, params))
        s = self
        class R:
            status_code = s.status
            def json(self): return s.payload
        return R()


def test_api_provider_uses_correct_endpoints_and_caches():
    sess = FakeSession({"errors": [], "response": [item(1, "A", 3, 1)]})
    p = ApiFootball("k", session=sess)
    p.top("goals", 39, 2026); p.top("goals", 39, 2026); p.top("assists", 39, 2026)
    assert [c[0].rsplit("/", 1)[1] for c in sess.calls] == ["topscorers", "topassists"]
    assert sess.calls[0][1] == {"league": 39, "season": 2026}


def test_api_provider_errors():
    with pytest.raises(ProviderError) as e:
        ApiFootball("k", session=FakeSession({"errors": {"rateLimit": "Too many requests"}, "response": []})).top("goals", 39, 2026)
    assert e.value.status == 429


def test_provider_error_is_returned_as_json():
    class Down(MockProvider):
        def top(self, *a): raise ProviderError("upstream_unreachable", "Could not reach API-Football.", 502)
    c = create_app(Down(), season=2026).test_client()
    r = c.get("/api/leaderboard")
    assert r.status_code == 502 and r.get_json()["error"]["code"] == "upstream_unreachable"


def test_real_provider_has_six_leagues_and_mock_fallback(monkeypatch):
    monkeypatch.setenv("API_FOOTBALL_KEY", "k"); monkeypatch.setenv("USE_MOCK", "0")
    p = get_provider()
    assert p.name == "api-football" and len(p.leagues) == 6
    monkeypatch.setenv("USE_MOCK", "1")
    assert get_provider().name == "mock"


PLAN_MSG = {"errors": {"plan": "Free plans do not have access to this season, try from 2021 to 2023."}, "response": []}


def test_plan_limit_is_an_explained_error_not_an_empty_table():
    with pytest.raises(ProviderError) as e:
        ApiFootball("k", session=FakeSession(PLAN_MSG)).top("goals", 39, 2026)
    assert e.value.code == "plan_limit" and "season 2026" in e.value.message and "2021 to 2023" in e.value.message


class PlanLimited(MockProvider):
    def __init__(self):
        super().__init__()
        self.latest_season = None      # behaves like the live source for season handling

    def top(self, stat, league, season):
        if season > 2023:
            return ApiFootball("k", session=FakeSession(PLAN_MSG)).top(stat, league, season)
        return super().top(stat, league, 2025)


def test_page_explains_plan_limit_and_keeps_the_controls():
    r = create_app(PlanLimited(), season=2026).test_client().get("/")
    page = r.data.decode()
    assert r.status_code == 200 and "cannot access season 2026" in page and "Choose a different season" in page and "Display leaderboard" in page


def test_api_returns_403_json_for_plan_limit():
    r = create_app(PlanLimited(), season=2026).test_client().get("/api/leaderboard")
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "plan_limit"


def test_season_env_sets_default_for_live_source_only(monkeypatch):
    monkeypatch.setenv("SEASON", "2023")
    assert create_app(PlanLimited()).test_client().get("/health").get_json()["current_season"] == 2023
    assert create_app(MockProvider()).test_client().get("/health").get_json()["current_season"] == 2026     # mock ignores it
