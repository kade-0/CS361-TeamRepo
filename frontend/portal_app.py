"""Front end for the whole soccer platform. One website (default port 5000) in front of four separate services:

    5001 match analysis (JSON)   5002 player/team stats   5003 local leagues   5004 leaderboard

The services never call each other. Only this portal talks to all of them: it reads their JSON for the home
page and match pages, and shows the stats / league / leaderboard pages of the other services inside its own
navigation. If a service is down, only that part of the page says so. See README.md."""
import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import requests
from flask import Flask, jsonify, render_template, request

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

SERVICES = {   # key: (label, env var, default url, how to start it)
    "matches": ("Match analysis", "MATCH_URL", "http://127.0.0.1:5001", "python app.py"),
    "stats": ("Player & team stats", "STATS_URL", "http://127.0.0.1:5002", "python stats_service/stats_app.py"),
    "leagues": ("Local leagues", "LEAGUE_URL", "http://127.0.0.1:5003", "python league_service/league_app.py"),
    "board": ("Leaderboard", "BOARD_URL", "http://127.0.0.1:5004", "python board_service/board_app.py"),
}
SAFE_PATH = re.compile(r"^/[A-Za-z0-9_\-/.?=&%]*$")
ALLOWED = {"stats": ("/", "/search", "/players/", "/teams/"), "leagues": ("/", "/import", "/leagues/")}
TIMEOUT = 5


class ServiceError(Exception):
    """A service could not be reached or answered with an error. status is None when unreachable."""
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def safe_path(path, service):
    """Only let the portal frame pages that belong to the service (stops ?path=//evil.example or ../ tricks)."""
    ok = (path and SAFE_PATH.match(path) and ".." not in path and not path.startswith("//")
          and any(path == p or (p.endswith("/") and p != "/" and path.startswith(p)) or path.startswith(p + "?")
                  for p in ALLOWED[service]))
    return path if ok else "/"


def create_app(fetch=None, urls=None):
    """fetch(service_key, path) -> parsed JSON, or raises ServiceError. Tests pass their own."""
    app = Flask(__name__)
    base = {k: (urls or {}).get(k) or os.environ.get(env, default).rstrip("/") for k, (_, env, default, _) in SERVICES.items()}

    def http_fetch(service, path):
        try:
            r = requests.get(base[service] + path, timeout=TIMEOUT)
        except requests.RequestException:
            raise ServiceError(f"{SERVICES[service][0]} is not reachable.")
        if r.status_code != 200:
            try:
                detail = r.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                detail = f"returned HTTP {r.status_code}."
            raise ServiceError(f"{SERVICES[service][0]}: {detail}", r.status_code)
        return r.json()

    get = fetch or http_fetch

    def safely(service, path, default=None):
        """For page widgets: a down service gives (default, error message) instead of breaking the page."""
        try:
            return get(service, path), None
        except ServiceError as e:
            return default, str(e)

    def statuses():
        def one(key):
            try:
                h = get(key, "/health")
                return {"key": key, "up": True, "source": h.get("data_source")}
            except ServiceError:
                return {"key": key, "up": False, "source": None}
        with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
            result = list(pool.map(one, SERVICES))
        for r in result:
            r["label"], r["url"], r["start"] = SERVICES[r["key"]][0], base[r["key"]], SERVICES[r["key"]][3]
        return result

    app.jinja_env.filters["dash"] = lambda v, suffix="": "–" if v is None else f"{v}{suffix}"
    app.jinja_env.globals["stats_link"] = lambda kind, ident: f"/stats?path=/{kind}/{ident}" if ident else None

    @app.after_request
    def no_cache_for_live(resp):
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", title="Page not found", message="That page does not exist."), 404

    # ---- home ----------------------------------------------------------------------
    @app.get("/")
    def home():
        live, live_err = safely("matches", "/v1/matches/live")
        board, board_err = safely("board", "/api/leaderboard?stat=goals&limit=5")
        leagues, leagues_err = safely("leagues", "/api/leagues")
        return render_template("home.html", status=statuses(), live=(live or {}).get("matches", [])[:4], live_err=live_err,
                               board=board, board_err=board_err,
                               leagues=(leagues or {}).get("leagues", [])[:4], leagues_err=leagues_err)

    @app.get("/health")
    def health():
        s = statuses()
        return jsonify(status="ok", portal="up", services={r["key"]: "up" if r["up"] else "down" for r in s})

    # ---- matches (service 1 has no screens of its own, so the portal draws them) ---
    @app.get("/matches")
    def matches():
        league = request.args.get("league", "").strip()
        data, err = safely("matches", "/v1/matches/live" + (f"?{urlencode({'league': league})}" if league else ""))
        return render_template("matches.html", matches=(data or {}).get("matches", []), err=err, league=league, refresh=30)

    @app.get("/matches/<int:match_id>")
    def match(match_id):
        try:
            analysis = get("matches", f"/v1/matches/{match_id}/analysis")
        except ServiceError as e:
            if e.status == 404:
                return render_template("error.html", title="Match not found", message=f"There is no match with id {match_id}."), 404
            return render_template("error.html", title="Match service unavailable", message=str(e)), 502
        players, players_err = safely("matches", f"/v1/matches/{match_id}/players?limit=12")
        events, events_err = safely("matches", f"/v1/matches/{match_id}/events/analysis")
        return render_template("match.html", a=analysis, players=(players or {}).get("players", []), players_err=players_err,
                               events=(events or {}).get("events", []), events_err=events_err)

    # ---- pages of the other services, shown inside the portal -----------------------
    def framed(service, title, src_path, nav):
        up = statuses()
        mine = next(s for s in up if s["key"] == service)
        return render_template("frame.html", title=title, svc=mine, src=base[service] + src_path if mine["up"] else None,
                               open_url=base[service] + src_path, nav=nav)

    @app.get("/stats")
    def stats():
        return framed("stats", "Player & team stats", safe_path(request.args.get("path", "/"), "stats"), "stats")

    @app.get("/leagues")
    def leagues():
        return framed("leagues", "Local leagues", safe_path(request.args.get("path", "/"), "leagues"), "leagues")

    @app.get("/leaderboard")
    def leaderboard():
        keep = {k: request.args[k] for k in ("stat", "league", "season", "limit") if k in request.args}
        return framed("board", "Leaderboard", "/" + (f"?{urlencode(keep)}" if keep else ""), "board")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORTAL_PORT", "5000")), debug=False,
                     use_reloader=False, threaded=os.environ.get("THREADED", "1") == "1")
