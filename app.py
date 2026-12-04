"""Football analysis microservice. JSON only, no UI."""
import os
from flask import Flask, jsonify, request
from analysis import (
    SORT_KEYS, analyze_match, chronological,
    leaders, live_dashboard, player_rows, sort_players,
)
from event_analysis import MAJOR, build_timeline
from provider import ProviderError, get_provider

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

VALID_EVENT_TYPES = {
    "goal", "card", "substitution", "var", "other",
}


class MatchNotFound(Exception):
    def __init__(self, match_id):
        self.match_id = match_id


def error(code, message, status):
    return jsonify(
        error={"code": code, "message": message},
    ), status


def player_id_arg():
    """Returns (player_id or None, error response or None)."""
    raw = request.args.get("player_id")
    if raw is None:
        return None, None
    if not raw.isdigit():
        return None, error(
            "bad_parameter",
            "player_id must be a whole number.", 400,
        )
    return int(raw), None


def event_type_arg():
    """Returns (type string or None, error response or None)."""
    kind = (request.args.get("type") or "").lower()
    if kind and kind not in VALID_EVENT_TYPES:
        valid = ", ".join(sorted(VALID_EVENT_TYPES))
        return None, error(
            "bad_parameter",
            f"type must be one of: {valid}.", 400,
        )
    return kind, None


def team_arg():
    return (request.args.get("team") or "").strip().lower()


def create_app(provider=None):
    app = Flask(__name__)
    prov = provider or get_provider()

    def require_fixture(match_id):
        fixture = prov.fixture(match_id)
        if not fixture:
            raise MatchNotFound(match_id)
        return fixture

    @app.after_request
    def cors(resp):
        origin = os.environ.get("CORS_ORIGIN", "*")
        resp.headers["Access-Control-Allow-Origin"] = origin
        return resp

    @app.errorhandler(MatchNotFound)
    def match_not_found(exc):
        return error(
            "match_not_found",
            f"No match with id {exc.match_id}.", 404,
        )

    @app.errorhandler(ProviderError)
    def provider_error(exc):
        return error(exc.code, exc.message, exc.status)

    @app.errorhandler(404)
    def not_found(_):
        return error("not_found", "No such endpoint.", 404)

    @app.errorhandler(500)
    def server_error(_):
        return error(
            "internal_error",
            "Unexpected server error.", 500,
        )

    @app.get("/health")
    def health():
        return jsonify(status="ok", data_source=prov.name)

    @app.get("/v1/matches/live")
    def live():
        league_filter = (
            request.args.get("league") or ""
        ).strip().lower()
        rows = []
        for fixture in prov.live_fixtures():
            league_name = fixture["league"]["name"]
            if (league_filter
                    and league_filter not in league_name.lower()):
                continue
            status = fixture["fixture"]["status"]
            rows.append({
                "id": fixture["fixture"]["id"],
                "league": league_name,
                "home": fixture["teams"]["home"]["name"],
                "away": fixture["teams"]["away"]["name"],
                "home_score": fixture["goals"]["home"] or 0,
                "away_score": fixture["goals"]["away"] or 0,
                "minute": status.get("elapsed") or 0,
                "status": status["short"],
            })
        return jsonify(count=len(rows), matches=rows)

    @app.get("/v1/matches/<int:match_id>/analysis")
    def analysis(match_id):
        fixture = require_fixture(match_id)
        return jsonify(analyze_match(
            fixture,
            prov.statistics(match_id),
            prov.events(match_id),
        ))

    @app.get("/v1/matches/<int:match_id>/dashboard")
    def dashboard(match_id):
        fixture = require_fixture(match_id)
        return jsonify(
            live_dashboard(fixture, prov.events(match_id)),
        )

    @app.get("/v1/matches/<int:match_id>/events")
    def events(match_id):
        kind, err = event_type_arg()
        if err:
            return err
        pid, err = player_id_arg()
        if err:
            return err
        require_fixture(match_id)
        evs = chronological(prov.events(match_id))
        team = team_arg()
        evs = [
            e for e in evs
            if (not kind or e["type"] == kind)
            and (not team
                 or (e["team"] or "").lower() == team)
            and (pid is None or e["player_id"] == pid)
        ]
        return jsonify(
            match_id=match_id, count=len(evs), events=evs,
        )

    @app.get("/v1/matches/<int:match_id>/events/analysis")
    def events_analysis(match_id):
        kind, err = event_type_arg()
        if err:
            return err
        fixture = require_fixture(match_id)
        team = team_arg()
        type_filter = {kind} if kind else set(MAJOR)
        items = [
            e for e in build_timeline(
                fixture, prov.events(match_id),
            )
            if e["type"] in type_filter
            and (not team
                 or (e["team"] or "").lower() == team)
        ]
        return jsonify(
            match_id=match_id,
            count=len(items), events=items,
        )

    @app.get("/v1/matches/<int:match_id>/events/<int:index>/analysis")
    def event_analysis(match_id, index):
        fixture = require_fixture(match_id)
        timeline = build_timeline(
            fixture, prov.events(match_id),
        )
        if index >= len(timeline):
            return error(
                "event_not_found",
                f"Match {match_id} has no event"
                f" with index {index}.", 404,
            )
        return jsonify(
            match_id=match_id, event=timeline[index],
        )

    @app.get("/v1/matches/<int:match_id>/players")
    def players(match_id):
        sort = (
            request.args.get("sort") or "rating"
        ).lower()
        if sort not in SORT_KEYS:
            valid = ", ".join(sorted(SORT_KEYS))
            return error(
                "bad_parameter",
                f"sort must be one of: {valid}.", 400,
            )
        limit_raw = request.args.get("limit", "10")
        if (not limit_raw.isdigit()
                or not 1 <= int(limit_raw) <= 50):
            return error(
                "bad_parameter",
                "limit must be 1 to 50.", 400,
            )
        pid, err = player_id_arg()
        if err:
            return err
        require_fixture(match_id)
        rows = player_rows(prov.players(match_id))
        if pid is not None:
            rows = [
                r for r in rows
                if r["player_id"] == pid
            ]
        team = team_arg()
        if team:
            rows = [
                r for r in rows
                if (r["team"] or "").lower() == team
            ]
        return jsonify(
            match_id=match_id, count=len(rows),
            sorted_by=sort, leaders=leaders(rows),
            players=sort_players(
                rows, sort,
            )[:int(limit_raw)],
        )

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    threaded = os.environ.get("THREADED", "1") == "1"
    create_app().run(
        host="127.0.0.1", port=port,
        debug=False, use_reloader=False,
        threaded=threaded,
    )
