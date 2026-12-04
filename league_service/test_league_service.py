import html
import os
import re
import sys
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from werkzeug.datastructures import MultiDict
from league_app import create_app
from league_logic import diff, draft_from_form, standings, validate
from league_store import LeagueStore


@pytest.fixture
def client(tmp_path):
    return create_app(LeagueStore(str(tmp_path / "leagues.json"))).test_client()


def form(teams=("Harbor", "Dunes", "Ridge"), matches=(("Harbor", "2", "1", "Dunes", "2026-03-01"),), **extra):
    f = MultiDict([("name", "Sunday League"), ("location", "Corvallis"), ("season", "2026")])
    for k, v in extra.items():
        f[k] = v
    for t in teams:
        f.add("team_id", ""); f.add("team_name", t)
    for h, hs, a_s, a, d in matches:
        for k, v in (("match_id", ""), ("match_home", h), ("match_home_score", hs), ("match_away_score", a_s), ("match_away", a), ("match_date", d)):
            f.add(k, v)
    return f


def draft_in(page):
    return html.unescape(re.search(r"name=\"draft\" value='(.*?)'>", page, re.S).group(1))


def import_league(client, **kw):
    page = client.post("/import/preview", data=form(**kw)).data.decode()
    return client.post("/leagues", data={"draft": draft_in(page)}).headers["Location"]


# ---------- logic ----------
def test_standings_sorted_by_points_then_goal_difference():
    d = draft_from_form(form(teams=("A", "B", "C"), matches=(("A", "1", "0", "B", ""), ("B", "3", "0", "C", ""), ("C", "1", "0", "A", ""))))
    s = standings(d)
    assert [r["team"] for r in s] == ["B", "A", "C"]          # all on 3 pts; goal difference +2, 0, -2
    assert [r["gd"] for r in s] == [2, 0, -2] and [r["pos"] for r in s] == [1, 2, 3]


def test_custom_points_and_unplayed_matches_ignored():
    d = draft_from_form(form(matches=(("Harbor", "1", "1", "Dunes", ""), ("Harbor", "", "", "Ridge", "")), pts_draw="2"))
    row = next(r for r in standings(d) if r["team"] == "Harbor")
    assert row["played"] == 1 and row["points"] == 2


@pytest.mark.parametrize("matches,fragment", [
    ((("Harbor", "2", "", "Dunes", ""),), "both scores"),
    ((("Harbor", "x", "1", "Dunes", ""),), "whole numbers"),
    ((("Harbor", "1", "1", "Nobody", ""),), "not in the team list"),
    ((("Harbor", "1", "1", "Harbor", ""),), "cannot play itself"),
    ((("Harbor", "1", "1", "Dunes", "03/01/2026"),), "date must look like"),
])
def test_validation_messages(matches, fragment):
    assert any(fragment in e for e in validate(draft_from_form(form(matches=matches))))


def test_needs_two_unique_teams():
    assert any("at least two" in e for e in validate(draft_from_form(form(teams=("Solo",), matches=()))))
    assert any("more than once" in e for e in validate(draft_from_form(form(teams=("A", "a"), matches=()))))


def test_rename_follows_team_id_and_is_reported():
    old = draft_from_form(form()); 
    f = form(); f.setlist("team_id", [t["id"] for t in old["teams"]])
    f.setlist("match_id", [m["id"] for m in old["matches"]])
    f.setlist("team_name", ["Harbor United", "Dunes", "Ridge"])   # match row still says "Harbor"
    new = draft_from_form(f, existing=old)
    assert new["matches"][0]["home"] == "Harbor United" and validate(new) == []
    assert any("renamed" in c["text"] for c in diff(old, new))


def test_diff_lists_score_change_and_removal():
    old = draft_from_form(form())
    new = {**old, "matches": [{**old["matches"][0], "home_score": 3}]}
    assert [c["kind"] for c in diff(old, new)] == ["changed"] and "2–1" in diff(old, new)[0]["text"] and "3–1" in diff(old, new)[0]["text"]
    assert diff(old, {**old, "matches": []})[0]["kind"] == "removed"


# ---------- story 1: import ----------
def test_import_form_loads(client):
    r = client.get("/import")
    assert r.status_code == 200 and b"Make League" in r.data


def test_make_league_shows_preview_and_saves_nothing_yet(client):
    r = client.post("/import/preview", data=form())
    assert r.status_code == 200 and b"Preview" in r.data and b"Submit" in r.data
    assert client.get("/api/leagues").get_json()["count"] == 0


def test_invalid_form_returns_errors_and_keeps_input(client):
    r = client.post("/import/preview", data=form(matches=(("Harbor", "1", "1", "Nobody", ""),)))
    assert r.status_code == 400 and b"not in the team list" in r.data and b"Sunday League" in r.data


def test_submit_puts_league_on_dashboard(client):
    loc = import_league(client)
    assert b"Sunday League" in client.get("/").data and client.get(loc).status_code == 200


def test_change_from_preview_returns_prefilled_form(client):
    page = client.post("/import/preview", data=form()).data.decode()
    r = client.post("/import/change", data={"draft": draft_in(page)})
    assert r.status_code == 200 and b'value="Sunday League"' in r.data and b"Make League" in r.data


def test_submit_rejects_tampered_draft(client):
    assert client.post("/leagues", data={"draft": "not json"}).status_code == 400
    page = client.post("/import/preview", data=form()).data.decode()
    bad = draft_in(page).replace('"Harbor"', '"Ghost"', 1)
    assert client.post("/leagues", data={"draft": bad}).status_code == 400


def test_html_in_names_is_escaped(client):
    loc = import_league(client, teams=("<script>x</script>", "B"), matches=())
    assert b"<script>x</script>" not in client.get(loc).data


# ---------- story 2: edit ----------
def test_league_page_has_edit_button_next_to_every_item(client):
    loc = import_league(client)
    page = client.get(loc).data.decode()
    l = client.get("/api/leagues/" + loc.split("/")[-1]).get_json()["league"]
    for focus in ["details"] + [f"team-{t['id']}" for t in l["teams"]] + [f"match-{m['id']}" for m in l["matches"]]:
        assert f"focus={focus}" in page


def test_edit_form_is_prefilled_and_focuses_item(client):
    loc = import_league(client)
    l = client.get("/api" + loc).get_json()["league"]
    page = client.get(f"{loc}/edit?focus=match-{l['matches'][0]['id']}").data.decode()
    assert 'value="Harbor"' in page and f'data-focus="match-{l["matches"][0]["id"]}"' in page


def test_edit_review_lists_changes_then_confirm_saves(client):
    loc = import_league(client)
    lid = loc.split("/")[-1]
    l = client.get(f"/api/leagues/{lid}").get_json()["league"]
    f = form(matches=(("Harbor", "5", "1", "Dunes", "2026-03-01"),))
    f.setlist("team_id", [t["id"] for t in l["teams"]]); f.setlist("match_id", [l["matches"][0]["id"]])
    review = client.post(f"{loc}/edit/review", data=f).data.decode()
    assert "What you changed" in review and "2–1" in review and "5–1" in review
    assert client.get(f"/api/leagues/{lid}").get_json()["standings"][0]["gf"] == 2     # not saved yet
    done = client.post(f"{loc}/update", data={"draft": draft_in(review)})
    assert done.status_code == 303
    page = client.get(done.headers["Location"]).data.decode()
    assert "Changes saved" in page and "5–1" in page
    assert client.get(f"/api/leagues/{lid}").get_json()["standings"][0]["gf"] == 5


def test_edit_with_error_shows_message(client):
    loc = import_league(client)
    r = client.post(f"{loc}/edit/review", data=form(matches=(("Harbor", "1", "", "Dunes", ""),)))
    assert r.status_code == 400 and b"both scores" in r.data


def test_unknown_league_is_404(client):
    assert client.get("/leagues/nope").status_code == 404 and client.get("/api/leagues/nope").status_code == 404
