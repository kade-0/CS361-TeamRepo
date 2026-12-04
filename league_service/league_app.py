"""Microservice 4: import and edit local league scores. Serves HTML pages (and JSON under /api).
Runs as its own process (default port 5003), keeps its data in a JSON file, and does not call any other
microservice. See README.md.

Flow: form -> "Make League" (preview) -> Submit.   Edit: league page -> Edit button -> review changes -> Confirm.
The draft travels between pages in a hidden field and is re-validated on every request, so the server never
trusts what the browser sends back."""
import json
import os
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from league_logic import clean, diff, draft_from_dict, draft_from_form, fixtures, new_id, standings, top_players, validate
from league_store import LeagueStore

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
BLANK = {"name": "", "location": "", "season": "", "points": {"win": 3, "draw": 1, "loss": 0},
         "teams": [{"id": "", "name": ""} for _ in range(4)], "matches": [], "players": []}


def create_app(store=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000
    db = store or LeagueStore(os.environ.get("LEAGUE_DATA_FILE", os.path.join(HERE, "data", "leagues.json")))
    app.jinja_env.filters["dash"] = lambda v: "–" if v in (None, "") else v

    def draft_from_json():
        """Read the hidden 'draft' field. Returns (draft, errors)."""
        try:
            d = draft_from_dict(json.loads(request.form.get("draft", "")))
        except ValueError:
            return None, ["The league data was not received correctly. Please go back and try again."]
        return d, validate(d)

    def view(d):
        return {"standings": standings(d), "fixtures": fixtures(d), "players": top_players(d)}

    def form_page(draft, action, title, errors=(), focus="", league=None, status=200):
        return render_template("form.html", d=draft, action=action, title=title, errors=errors, focus=focus, league=league), status

    @app.after_request
    def cors(resp):
        resp.headers["Access-Control-Allow-Origin"] = os.environ.get("CORS_ORIGIN", "*")
        return resp

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": "not_found", "message": "No such league or endpoint."}), 404
        return render_template("error.html", message="That page or league does not exist."), 404

    @app.errorhandler(413)
    def too_big(_):
        return render_template("error.html", message="That submission is too large."), 413

    # ---- dashboard -----------------------------------------------------------------
    @app.get("/health")
    def health():
        return jsonify(status="ok", service="league-import", leagues=len(db.all()))

    @app.get("/")
    def dashboard():
        rows = []
        for l in db.all():
            s = standings(l)
            rows.append({"league": l, "leader": s[0] if s and s[0]["played"] else None})
        return render_template("dashboard.html", rows=rows)

    # ---- story 1: import -----------------------------------------------------------
    @app.get("/import")
    def import_form():
        return form_page(BLANK, url_for("import_preview"), "Import a local league")

    @app.post("/import/preview")           # the "Make League" button
    def import_preview():
        d = draft_from_form(request.form)
        errs = validate(d)
        if errs:
            return form_page(d, url_for("import_preview"), "Import a local league", errs, status=400)
        d = clean(d)
        return render_template("preview.html", d=d, v=view(d), draft_json=json.dumps(d), mode="new")

    @app.post("/import/change")            # "Change something" on the preview
    def import_change():
        d, errs = draft_from_json()
        if d is None:
            return form_page(BLANK, url_for("import_preview"), "Import a local league", errs, status=400)
        return form_page(d, url_for("import_preview"), "Import a local league")

    @app.post("/leagues")                  # the "Submit" button
    def create_league():
        d, errs = draft_from_json()
        if errs:
            return form_page(d or BLANK, url_for("import_preview"), "Import a local league", errs, status=400)
        league_id = new_id()
        db.save(league_id, clean(d))
        return redirect(url_for("league_page", league_id=league_id), code=303)

    # ---- league page ---------------------------------------------------------------
    @app.get("/leagues/<league_id>")
    def league_page(league_id):
        l = db.get(league_id) or abort(404)
        return render_template("league.html", l=l, v=view(l), just_updated=request.args.get("updated") == "1")

    # ---- story 2: edit -------------------------------------------------------------
    @app.get("/leagues/<league_id>/edit")
    def edit_form(league_id):
        l = db.get(league_id) or abort(404)
        return form_page(l, url_for("edit_review", league_id=league_id), f"Edit {l['name']}",
                         focus=request.args.get("focus", ""), league=l)

    @app.post("/leagues/<league_id>/edit/review")
    def edit_review(league_id):
        old = db.get(league_id) or abort(404)
        d = draft_from_form(request.form, existing=old)
        errs = validate(d)
        if errs:
            return form_page(d, url_for("edit_review", league_id=league_id), f"Edit {old['name']}", errs, league=old, status=400)
        d = clean(d)
        return render_template("preview.html", d=d, v=view(d), draft_json=json.dumps(d), mode="edit", l=old,
                               changes=diff(old, d))

    @app.post("/leagues/<league_id>/edit/change")
    def edit_change(league_id):
        old = db.get(league_id) or abort(404)
        d, errs = draft_from_json()
        return form_page(d or old, url_for("edit_review", league_id=league_id), f"Edit {old['name']}", [] if d else errs, league=old)

    @app.post("/leagues/<league_id>/update")
    def update_league(league_id):
        old = db.get(league_id) or abort(404)
        d, errs = draft_from_json()
        if errs:
            return form_page(d or old, url_for("edit_review", league_id=league_id), f"Edit {old['name']}", errs, league=old, status=400)
        d = clean(d)
        db.save(league_id, d, last_changes=diff(old, d))
        return redirect(url_for("league_page", league_id=league_id, updated=1), code=303)

    # ---- JSON for other programs ---------------------------------------------------
    @app.get("/api/leagues")
    def api_leagues():
        rows = [{"id": l["id"], "name": l["name"], "location": l["location"], "season": l["season"],
                 "teams": len(l["teams"]), "updated": l["updated"]} for l in db.all()]
        return jsonify(count=len(rows), leagues=rows)

    @app.get("/api/leagues/<league_id>")
    def api_league(league_id):
        l = db.get(league_id) or abort(404)
        return jsonify(league=l, standings=standings(l), **{k: v for k, v in fixtures(l).items()})

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("LEAGUE_PORT", "5003")), debug=False,
                     use_reloader=False, threaded=os.environ.get("THREADED", "1") == "1")
