"""Microservice 7: soccer leaderboard (top scorers / top assists). HTML page plus JSON under /api.
Own process (default port 5004), does not call any other microservice. See README.md."""
import os
from datetime import datetime, timezone
from flask import Flask, jsonify, render_template, request
from board_logic import STATS, current_season, leaderboard, season_label
from board_provider import ProviderError, get_provider

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_PLAYER_URL = "http://127.0.0.1:5002/players/{id}"


class BadParameter(Exception):
    pass


def create_app(provider=None, season=None, player_url=None):
    app = Flask(__name__)
    prov = provider or get_provider()
    env_season = os.environ.get("SEASON", "").strip()
    if season:
        this_season = season
    elif prov.latest_season is None and env_season.isdigit():     # live data only: lets a free plan default to an allowed season
        this_season = int(env_season)
    else:
        this_season = min(current_season(), prov.latest_season or 9999)
    link = player_url or os.environ.get("PLAYER_URL_TEMPLATE", DEFAULT_PLAYER_URL)
    app.jinja_env.globals["player_url"] = lambda pid: link.replace("{id}", str(int(pid))) if pid else None
    app.jinja_env.filters["season_label"] = season_label

    def read_args():
        stat = request.args.get("stat", "goals")
        if stat not in STATS:
            raise BadParameter(f"stat must be one of: {', '.join(STATS)}.")
        league = request.args.get("league", str(next(iter(prov.leagues))))
        if not league.isdigit() or int(league) not in prov.leagues:
            raise BadParameter(f"league must be one of: {', '.join(f'{k} ({v})' for k, v in prov.leagues.items())}.")
        yr = request.args.get("season", str(this_season))
        if not yr.isdigit() or not 2000 <= int(yr) <= this_season:
            raise BadParameter(f"season must be a year from 2000 to {this_season}.")
        limit = request.args.get("limit", "10")
        if not limit.isdigit() or not 1 <= int(limit) <= 50:
            raise BadParameter("limit must be a whole number from 1 to 50.")
        return stat, int(league), int(yr), int(limit)

    def build(stat, league, yr, limit):
        leaders = leaderboard(prov.top(stat, league, yr), stat, limit)
        return {"stat": stat, "title": STATS[stat]["title"], "league": {"id": league, "name": prov.leagues[league]},
                "season": yr, "season_label": season_label(yr), "count": len(leaders), "leaders": leaders,
                "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": prov.name}

    def fail(code, message, status):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": code, "message": message}), status
        return render_template("error.html", message=message, status=status), status

    @app.errorhandler(BadParameter)
    def bad(e):
        return fail("bad_parameter", str(e), 400)

    @app.errorhandler(ProviderError)
    def upstream(e):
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

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="leaderboard", data_source=prov.name, current_season=this_season)

    @app.get("/")
    def page():
        args = read_args()
        try:
            data = build(*args)
        except ProviderError as e:
            if e.code != "plan_limit":
                raise
            stat, league, yr, _ = args       # keep the controls so the person can pick another season
            data = {"stat": stat, "title": STATS[stat]["title"], "league": {"id": league, "name": prov.leagues[league]},
                    "season": yr, "season_label": season_label(yr), "count": 0, "leaders": [], "notice": e.message,
                    "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": prov.name}
        return render_template("board.html", d=data, stats=STATS, leagues=prov.leagues,
                               seasons=range(this_season, max(this_season - 6, 1999), -1))

    @app.get("/api/leaderboard")
    def api_board():
        return jsonify(build(*read_args()))

    @app.get("/api/leagues")
    def api_leagues():
        return jsonify(leagues=[{"id": k, "name": v} for k, v in prov.leagues.items()], current_season=this_season)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("BOARD_PORT", "5004")), debug=False,
                     use_reloader=False, threaded=os.environ.get("THREADED", "1") == "1")
