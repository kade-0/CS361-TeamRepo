"""Microservice 3: player and team statistics. Serves HTML pages (and the same data as JSON under /api).
Runs as its own process (default port 5002) and does not call any other microservice. See README.md."""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, jsonify, redirect, render_template, request, url_for
from stats_logic import current_season, player_profile, season_label, team_profile, team_season
from stats_provider import ProviderError, get_provider

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

MAX_SEASONS = 5
DEFAULT_SEASONS = 2          # this season + previous season (the acceptance criteria)
DEADLINE_SECONDS = 30


class HttpError(Exception):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def seasons_arg():
    raw = request.args.get("seasons", str(DEFAULT_SEASONS))
    if not raw.isdigit() or not 1 <= int(raw) <= MAX_SEASONS:
        raise HttpError("bad_parameter", f"seasons must be a whole number from 1 to {MAX_SEASONS}.", 400)
    return int(raw)


def create_app(provider=None, season=None):
    app = Flask(__name__)
    prov = provider or get_provider()
    # With mock data, never look past the newest season the mock data has.
    env_season = os.environ.get("SEASON", "").strip()
    if season:
        this_season = season
    elif prov.latest_season is None and env_season.isdigit():     # live data only: lets a free plan default to an allowed season
        this_season = int(env_season)
    else:
        this_season = min(current_season(), prov.latest_season or 9999)
    plan_hint = (" If you are on API-Football's free plan it only covers older seasons: set SEASON=2023 in .env and restart."
                 if prov.latest_season is None else "")
    app.jinja_env.filters["season_label"] = season_label
    app.jinja_env.filters["dash"] = lambda v, suffix="": "n/a" if v is None else f"{v}{suffix}"

    # ---- data assembly -------------------------------------------------------------
    def load_player(pid, n_seasons):
        years = [this_season - i for i in range(n_seasons)]
        with ThreadPoolExecutor(max_workers=n_seasons) as pool:
            results = list(pool.map(lambda y: prov.player_season(pid, y), years))
        info = next((i for i, _ in results if i), None)
        seasons = {y: entries for y, (_, entries) in zip(years, results)}
        if not info or not any(seasons.values()):
            raise HttpError("player_not_found", f"No statistics found for player {pid} in the last {n_seasons} season(s)." + plan_hint, 404)
        return player_profile({"id": pid, **info}, seasons)

    def load_team(tid, n_seasons):
        info = prov.team(tid)
        if not info:
            raise HttpError("team_not_found", f"No team with id {tid}.", 404)

        def one(year):        # team id -> league -> stats + standing, as the user story describes
            league = prov.team_league(tid, year)
            if not league:
                return None
            return team_season(year, league, prov.team_statistics(tid, league["id"], year),
                               prov.team_standing(tid, league["id"], year))
        years = [this_season - i for i in range(n_seasons)]
        with ThreadPoolExecutor(max_workers=n_seasons) as pool:
            blocks = [b for b in pool.map(one, years) if b]
        if not blocks:
            raise HttpError("stats_not_found", f"{info['name']} has no league statistics for the last {n_seasons} season(s)." + plan_hint, 404)
        return team_profile({"id": tid, **info}, blocks)

    def search(kind, q):
        if kind not in ("player", "team"):
            raise HttpError("bad_parameter", "type must be 'player' or 'team'.", 400)
        if len(q.strip()) < 3:
            raise HttpError("bad_parameter", "Enter at least 3 characters to search.", 400)
        return prov.search_players(q.strip()) if kind == "player" else prov.search_teams(q.strip())

    # ---- errors --------------------------------------------------------------------
    def fail(code, message, status):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": code, "message": message}), status
        return render_template("error.html", code=code, message=message, status=status), status

    @app.errorhandler(HttpError)
    def http_error(e):
        return fail(e.code, e.message, e.status)

    @app.errorhandler(ProviderError)
    def provider_error(e):
        return fail(e.code, e.message, e.status)

    @app.errorhandler(404)
    def not_found(_):
        return fail("not_found", "No such page.", 404)

    @app.errorhandler(500)
    def server_error(_):
        return fail("internal_error", "Unexpected server error.", 500)

    @app.after_request
    def cors(resp):
        resp.headers["Access-Control-Allow-Origin"] = os.environ.get("CORS_ORIGIN", "*")
        return resp

    # ---- HTML pages ----------------------------------------------------------------
    @app.get("/health")
    def health():
        return jsonify(status="ok", service="stats", data_source=prov.name, current_season=this_season)

    @app.get("/")
    def index():
        return render_template("index.html", source=prov.name, this_season=this_season)

    @app.get("/search")
    def search_page():
        kind, q = request.args.get("type", "player"), request.args.get("q", "")
        return render_template("search.html", kind=kind, q=q, results=search(kind, q))

    @app.get("/players/<int:pid>")
    def player_page(pid):
        started = time.monotonic()
        data = load_player(pid, seasons_arg())
        return render_template("player.html", d=data, took=round(time.monotonic() - started, 2))

    @app.get("/teams/<int:tid>")
    def team_page(tid):
        started = time.monotonic()
        data = load_team(tid, seasons_arg())
        return render_template("team.html", d=data, took=round(time.monotonic() - started, 2))

    # ---- JSON (same data, for other programs) --------------------------------------
    @app.get("/api/search")
    def api_search():
        kind, q = request.args.get("type", "player"), request.args.get("q", "")
        results = search(kind, q)
        return jsonify(type=kind, count=len(results), results=results)

    @app.get("/api/players/<int:pid>")
    def api_player(pid):
        return jsonify(load_player(pid, seasons_arg()))

    @app.get("/api/teams/<int:tid>")
    def api_team(tid):
        return jsonify(load_team(tid, seasons_arg()))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("STATS_PORT", "5002")), debug=False,
                     use_reloader=False, threaded=os.environ.get("THREADED", "1") == "1")
