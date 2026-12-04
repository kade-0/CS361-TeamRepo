"""Portal tests. The four services are the real apps (with their mock data) wired in through Flask test clients,
so these tests check the actual contracts between the portal and each service."""
import os
import sys
import tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, ROOT, *(os.path.join(ROOT, s) for s in ("stats_service", "league_service", "board_service"))):
    sys.path.insert(0, d)
import pytest
import re
from app import create_app as match_app
from provider import MockProvider as MatchMock
from stats_app import create_app as stats_app
from stats_provider import MockProvider as StatsMock
from league_app import create_app as league_app
from league_store import LeagueStore
from board_app import create_app as board_app
from board_provider import MockProvider as BoardMock
from portal_app import ServiceError, create_app, safe_path


def make_clients():
    return {"matches": match_app(MatchMock()).test_client(), "stats": stats_app(StatsMock(), season=2026).test_client(),
            "leagues": league_app(LeagueStore(os.path.join(tempfile.mkdtemp(), "l.json"))).test_client(),
            "board": board_app(BoardMock(), season=2026).test_client()}


def fetcher(clients, down=()):
    def fetch(service, path):
        if service in down:
            raise ServiceError(f"{service} is not reachable.")
        r = clients[service].get(path)
        if r.status_code != 200:
            raise ServiceError("error", r.status_code)
        return r.get_json()
    return fetch


@pytest.fixture
def clients():
    return make_clients()


@pytest.fixture
def portal(clients):
    return create_app(fetch=fetcher(clients)).test_client()


# ---------- home ----------
def test_home_shows_all_four_services_online_and_each_widget(portal):
    page = portal.get("/").data.decode()
    assert page.count("online") >= 4 and "offline" not in page
    assert "Tottenham" in page and "A. Berg" in page          # live matches (service 1) and leaderboard (service 7)
    assert "No local leagues yet" in page


def test_home_lists_a_league_created_in_the_league_service(clients, portal):
    clients["leagues"].post("/leagues", data={"draft": '{"name":"Sunday","location":"X","season":"2026","points":{"win":3,"draw":1,"loss":0},'
        '"teams":[{"id":"a","name":"A"},{"id":"b","name":"B"}],"matches":[],"players":[]}'})
    assert b"Sunday" in portal.get("/").data


def test_one_service_down_only_affects_its_own_widget(clients):
    page = create_app(fetch=fetcher(clients, down=("board",))).test_client().get("/").data.decode()
    assert "not reachable" in page and "Tottenham" in page and "offline" in page


def test_everything_down_still_renders(clients):
    r = create_app(fetch=fetcher(clients, down=("matches", "stats", "leagues", "board"))).test_client().get("/")
    assert r.status_code == 200 and r.data.decode().count("offline") == 4


def test_portal_health(portal):
    assert portal.get("/health").get_json()["services"] == {"matches": "up", "stats": "up", "leagues": "up", "board": "up"}


# ---------- matches ----------
def test_live_matches_list_and_filter(portal):
    assert b"Portland" in portal.get("/matches").data
    page = portal.get("/matches?league=Premier").data
    assert b"Tottenham" in page and b"Portland" not in page


def test_match_page_content(portal):
    page = portal.get("/matches/1001").data.decode()
    for text in ("Tottenham", "Coventry City", "Who is on top", "Possession", "Key moments", "M. Duarte"):
        assert text in page


def test_every_player_and_team_link_on_a_match_page_opens_in_the_stats_service(clients, portal):
    for match_id in (1001, 1004, 1005):
        page = portal.get(f"/matches/{match_id}").data.decode()
        for kind, ident in set(re.findall(r'/stats\?path=/(players|teams)/(\d+)', page)):
            status = clients["stats"].get(f"/{kind}/{ident}").status_code
            assert status == 200, f"match {match_id}: /{kind}/{ident} -> {status}"


def test_unknown_match_is_404_and_match_service_down_is_502(clients):
    assert create_app(fetch=fetcher(clients)).test_client().get("/matches/9999").status_code == 404
    assert create_app(fetch=fetcher(clients, down=("matches",))).test_client().get("/matches/1001").status_code == 502


# ---------- framed pages ----------
def test_framed_pages_point_at_their_service(portal):
    assert b'src="http://127.0.0.1:5002/"' in portal.get("/stats").data
    assert b'src="http://127.0.0.1:5003/import"' in portal.get("/leagues?path=/import").data
    assert b'src="http://127.0.0.1:5004/?stat=assists&amp;season=2025"' in portal.get("/leaderboard?stat=assists&season=2025").data


def test_framed_page_for_a_down_service_explains_how_to_start_it(clients):
    page = create_app(fetch=fetcher(clients, down=("stats",))).test_client().get("/stats").data.decode()
    assert "<iframe" not in page and "python stats_service/stats_app.py" in page


def test_configurable_service_urls(clients):
    c = create_app(fetch=fetcher(clients), urls={"stats": "http://stats.example:9000"}).test_client()
    assert b'src="http://stats.example:9000/players/101"' in c.get("/stats?path=/players/101").data


@pytest.mark.parametrize("bad", ["//evil.example", "http://evil.example", "/../etc/passwd", "/players/<script>", "javascript:alert(1)", "", "/import"])
def test_unsafe_or_foreign_paths_fall_back_to_root_for_stats(bad):
    assert safe_path(bad, "stats") == "/"


@pytest.mark.parametrize("good", ["/", "/players/101", "/teams/47", "/search?type=player&q=duarte"])
def test_valid_stats_paths_pass(good):
    assert safe_path(good, "stats") == good


def test_league_paths():
    assert safe_path("/import", "leagues") == "/import" and safe_path("/leagues/ab12cd34/edit", "leagues") == "/leagues/ab12cd34/edit"
    assert safe_path("/players/1", "leagues") == "/"


def test_path_param_cannot_redirect_the_frame_elsewhere(portal):
    assert b"evil" not in portal.get("/stats?path=//evil.example/x").data


# ---------- the services agree with each other ----------
def test_leaderboard_numbers_match_the_stats_service(clients):
    board = clients["board"].get("/api/leaderboard?stat=goals&limit=50").get_json()["leaders"]
    for r in board:
        season = clients["stats"].get(f"/api/players/{r['player_id']}?seasons=1").get_json()["seasons"][0]
        assert season["totals"]["goals"] == r["goals"] and season["totals"]["assists"] == r["assists"], r["name"]


def test_portal_shows_the_services_own_error_message(monkeypatch):
    import portal_app
    class R:
        status_code = 403
        def json(self): return {"error": {"code": "plan_limit", "message": "Your plan cannot access season 2026."}}
    monkeypatch.setattr(portal_app.requests, "get", lambda *a, **k: R())
    page = create_app().test_client().get("/").data.decode()
    assert "Your plan cannot access season 2026." in page
