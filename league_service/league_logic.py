"""Pure functions for local leagues: build a draft from form data, validate it, sort standings, list changes.
No Flask, no file access. A 'league' / 'draft' is a plain dict:
  {name, location, season, points:{win,draw,loss}, teams:[{id,name}],
   matches:[{id,home,away,home_score,away_score,date}], players:[{id,name,team,goals,assists}]}
Matches and players refer to teams by NAME; a team that is renamed keeps its id so the rename can be followed."""
import uuid
from datetime import date

MAX_TEAMS, MAX_MATCHES, MAX_PLAYERS = 40, 800, 1000


def new_id():
    return uuid.uuid4().hex[:8]


def _text(v, limit=60):
    return " ".join(str(v or "").split())[:limit]


def _num(v):
    """Blank -> None. Otherwise int, or the string 'bad' marker for validation to report."""
    v = str(v if v is not None else "").strip()
    if v == "":
        return None
    return int(v) if v.isdigit() else "bad"


def _count(v):
    """Blank counts as 0 (e.g. a player with no assists entered)."""
    n = _num(v)
    return 0 if n is None else n


def _rows(form, *fields):
    """Zip parallel form lists into dicts and drop rows where every field is blank."""
    cols = [form.getlist(f) for f in fields]
    for i in range(max((len(c) for c in cols), default=0)):
        row = {f: (c[i] if i < len(c) else "") for f, c in zip(fields, cols)}
        if any(str(v).strip() for k, v in row.items() if not k.endswith("_id")):
            yield row


def draft_from_form(form, existing=None):
    """Turn submitted form fields into a draft. If `existing` is given, a team whose name changed
    (same team_id, new name) is renamed everywhere it is still referenced by its old name."""
    old_names = {t["id"]: t["name"] for t in (existing or {}).get("teams", [])}
    teams, rename = [], {}
    for r in _rows(form, "team_id", "team_name"):
        tid = (r["team_id"] or "").strip() or new_id()
        name = _text(r["team_name"])
        teams.append({"id": tid, "name": name})
        if tid in old_names and old_names[tid] != name:
            rename[old_names[tid]] = name
    fix = lambda n: rename.get(_text(n), _text(n))
    matches = [{"id": (r["match_id"] or "").strip() or new_id(), "home": fix(r["match_home"]), "away": fix(r["match_away"]),
                "home_score": _num(r["match_home_score"]), "away_score": _num(r["match_away_score"]),
                "date": _text(r["match_date"], 10)}
               for r in _rows(form, "match_id", "match_home", "match_away", "match_home_score", "match_away_score", "match_date")]
    players = [{"id": (r["player_id"] or "").strip() or new_id(), "name": _text(r["player_name"]), "team": fix(r["player_team"]),
                "goals": _count(r["player_goals"]), "assists": _count(r["player_assists"])}
               for r in _rows(form, "player_id", "player_name", "player_team", "player_goals", "player_assists")]
    points = {}
    for k, default in (("win", 3), ("draw", 1), ("loss", 0)):
        v = _num(form.get(f"pts_{k}"))
        points[k] = default if v is None else v
    return {"name": _text(form.get("name")), "location": _text(form.get("location")), "season": _text(form.get("season"), 20),
            "points": points,
            "teams": teams, "matches": matches, "players": players, "renamed": rename}


def _json_num(v):
    if v is None:
        return None
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else "bad"


def draft_from_dict(raw):
    """Rebuild a draft from the JSON carried in a hidden field, coercing every value so validate() can't crash.
    Raises ValueError if the structure is wrong."""
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), list) for k in ("teams", "matches", "players")):
        raise ValueError("bad draft")
    pts = raw.get("points") if isinstance(raw.get("points"), dict) else {}
    rows = lambda k: [r for r in raw[k] if isinstance(r, dict)]
    return {"name": _text(raw.get("name")), "location": _text(raw.get("location")), "season": _text(raw.get("season"), 20),
            "points": {k: (lambda v: "bad" if v is None else v)(_json_num(pts.get(k))) for k in ("win", "draw", "loss")},
            "teams": [{"id": _text(t.get("id"), 20) or new_id(), "name": _text(t.get("name"))} for t in rows("teams")],
            "matches": [{"id": _text(m.get("id"), 20) or new_id(), "home": _text(m.get("home")), "away": _text(m.get("away")),
                         "home_score": _json_num(m.get("home_score")), "away_score": _json_num(m.get("away_score")),
                         "date": _text(m.get("date"), 10)} for m in rows("matches")],
            "players": [{"id": _text(p.get("id"), 20) or new_id(), "name": _text(p.get("name")), "team": _text(p.get("team")),
                         "goals": "bad" if _json_num(p.get("goals")) is None else _json_num(p.get("goals")),
                         "assists": "bad" if _json_num(p.get("assists")) is None else _json_num(p.get("assists"))}
                        for p in rows("players")],
            "renamed": {}}


def validate(d):
    """Return a list of plain-English problems (empty list = valid)."""
    errs = []
    if not d.get("name"):
        errs.append("League name is required.")
    for k in ("win", "draw", "loss"):
        v = d["points"].get(k)
        if v == "bad" or not isinstance(v, int) or v > 10:
            errs.append(f"Points for a {k} must be a whole number from 0 to 10.")
    teams = d["teams"]
    if len(teams) < 2:
        errs.append("Add at least two teams.")
    if len(teams) > MAX_TEAMS or len(d["matches"]) > MAX_MATCHES or len(d["players"]) > MAX_PLAYERS:
        errs.append(f"Too much data (limits: {MAX_TEAMS} teams, {MAX_MATCHES} matches, {MAX_PLAYERS} players).")
    seen = set()
    for i, t in enumerate(teams, 1):
        if not t["name"]:
            errs.append(f"Team {i} needs a name.")
        elif t["name"].lower() in seen:
            errs.append(f"Team name “{t['name']}” is used more than once.")
        seen.add(t["name"].lower())
    names = {t["name"].lower() for t in teams}
    for i, m in enumerate(d["matches"], 1):
        for side in ("home", "away"):
            if m[side].lower() not in names:
                errs.append(f"Match {i}: “{m[side] or '(blank)'}” is not in the team list.")
        if m["home"] and m["home"].lower() == m["away"].lower():
            errs.append(f"Match {i}: a team cannot play itself.")
        hs, as_ = m["home_score"], m["away_score"]
        if "bad" in (hs, as_) or any(s is not None and s > 99 for s in (hs, as_) if isinstance(s, int)):
            errs.append(f"Match {i}: scores must be whole numbers from 0 to 99.")
        elif (hs is None) != (as_ is None):
            errs.append(f"Match {i}: enter both scores, or leave both blank for a match not yet played.")
        if m["date"]:
            try:
                date.fromisoformat(m["date"])
            except ValueError:
                errs.append(f"Match {i}: date must look like 2026-03-14.")
    for i, p in enumerate(d["players"], 1):
        if not p["name"]:
            errs.append(f"Player {i} needs a name.")
        if p["team"].lower() not in names:
            errs.append(f"Player {i}: “{p['team'] or '(blank)'}” is not in the team list.")
        for f in ("goals", "assists"):
            if p[f] == "bad" or (isinstance(p[f], int) and p[f] > 999):
                errs.append(f"Player {i}: {f} must be a whole number from 0 to 999.")
    return errs


def clean(d):
    """Keep only the stored fields (drops helper keys like 'renamed')."""
    return {k: d[k] for k in ("name", "location", "season", "points", "teams", "matches", "players")}


def played(m):
    return isinstance(m["home_score"], int) and isinstance(m["away_score"], int)


def standings(d):
    """Same sorting for every league: points, goal difference, goals scored, then name."""
    rows = {t["name"].lower(): {"id": t["id"], "team": t["name"], "played": 0, "won": 0, "drawn": 0, "lost": 0, "gf": 0, "ga": 0, "gd": 0, "points": 0}
            for t in d["teams"]}
    pts = d["points"]
    for m in d["matches"]:
        if not played(m):
            continue
        for side, other, key in (("home", "away", "home_score"), ("away", "home", "away_score")):
            r = rows[m[side].lower()]
            mine, theirs = m[key], m["away_score" if key == "home_score" else "home_score"]
            r["played"] += 1; r["gf"] += mine; r["ga"] += theirs
            outcome = "won" if mine > theirs else "lost" if mine < theirs else "drawn"
            r[outcome] += 1
            r["points"] += pts[{"won": "win", "drawn": "draw", "lost": "loss"}[outcome]]
    for r in rows.values():
        r["gd"] = r["gf"] - r["ga"]
    ordered = sorted(rows.values(), key=lambda r: (-r["points"], -r["gd"], -r["gf"], r["team"].lower()))
    for i, r in enumerate(ordered, 1):
        r["pos"] = i
    return ordered


def fixtures(d):
    """Matches in date order (undated last), split into results and upcoming."""
    key = lambda m: (m["date"] == "", m["date"])
    ms = sorted(d["matches"], key=key)
    return {"results": [m for m in ms if played(m)], "upcoming": [m for m in ms if not played(m)]}


def top_players(d):
    return sorted(d["players"], key=lambda p: (-p["goals"], -p["assists"], p["name"].lower()))


# ---------------------------------------------------------------- change list
def _score(m):
    return f"{m['home_score']}–{m['away_score']}" if played(m) else "vs"


def _match_text(m):
    when = f" on {m['date']}" if m["date"] else ""
    return f"{m['home']} {_score(m)} {m['away']}{when}"


def _player_text(p):
    return f"{p['name']} ({p['team']}): {p['goals']} goals, {p['assists']} assists"


def diff(old, new):
    """List of {kind: added|removed|changed, text} describing what the user changed."""
    out = []
    add = lambda kind, text: out.append({"kind": kind, "text": text})
    for label, key in (("League name", "name"), ("Location", "location"), ("Season", "season")):
        if old[key] != new[key]:
            add("changed", f"{label}: “{old[key] or '(blank)'}” → “{new[key] or '(blank)'}”")
    for k in ("win", "draw", "loss"):
        if old["points"][k] != new["points"][k]:
            add("changed", f"Points for a {k}: {old['points'][k]} → {new['points'][k]}")
    ot, nt = {t["id"]: t["name"] for t in old["teams"]}, {t["id"]: t["name"] for t in new["teams"]}
    for tid, name in nt.items():
        if tid not in ot:
            add("added", f"Team added: {name}")
        elif ot[tid] != name:
            add("changed", f"Team renamed: {ot[tid]} → {name} (matches and players using the old name were updated)")
    for tid, name in ot.items():
        if tid not in nt:
            add("removed", f"Team removed: {name}")
    for coll, text in (("matches", _match_text), ("players", _player_text)):
        o, n = {x["id"]: x for x in old[coll]}, {x["id"]: x for x in new[coll]}
        word = coll[:-2] if coll == "matches" else "player"
        for i, x in n.items():
            if i not in o:
                add("added", f"{word.capitalize()} added: {text(x)}")
            elif {k: v for k, v in o[i].items()} != {k: v for k, v in x.items()}:
                add("changed", f"{word.capitalize()}: {text(o[i])} → {text(x)}")
        for i, x in o.items():
            if i not in n:
                add("removed", f"{word.capitalize()} removed: {text(x)}")
    return out
