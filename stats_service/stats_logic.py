"""Pure functions: turn API-Football style responses into the rows the pages display. No network, no Flask."""
from datetime import date


def current_season(today=None):
    """API-Football names a season by the year it starts. European seasons start in August."""
    t = today or date.today()
    return t.year if t.month >= 7 else t.year - 1


def season_label(year):
    return f"{year}/{str(year + 1)[-2:]}"


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _get(d, *path):
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def _per90(total, minutes):
    return round(total * 90 / minutes, 2) if minutes else None


# ---------------------------------------------------------------- players
def competition_row(entry):
    return {
        "team": _get(entry, "team", "name"), "league": _get(entry, "league", "name"),
        "position": _get(entry, "games", "position"),
        "appearances": _int(_get(entry, "games", "appearences")), "starts": _int(_get(entry, "games", "lineups")),
        "minutes": _int(_get(entry, "games", "minutes")), "rating": _float(_get(entry, "games", "rating")),
        "goals": _int(_get(entry, "goals", "total")), "assists": _int(_get(entry, "goals", "assists")),
        "shots": _int(_get(entry, "shots", "total")), "shots_on_target": _int(_get(entry, "shots", "on")),
        "key_passes": _int(_get(entry, "passes", "key")), "tackles": _int(_get(entry, "tackles", "total")),
        "yellow_cards": _int(_get(entry, "cards", "yellow")), "red_cards": _int(_get(entry, "cards", "red")),
    }


SUM_FIELDS = ("appearances", "starts", "minutes", "goals", "assists", "shots", "shots_on_target",
              "key_passes", "tackles", "yellow_cards", "red_cards")


def combine(rows):
    """Add rows together. Rating is averaged weighted by minutes played, not summed."""
    out = {f: sum(r[f] for r in rows) for f in SUM_FIELDS}
    rated = [r for r in rows if r["rating"] is not None and r["minutes"] > 0]
    weight = sum(r["minutes"] for r in rated)
    out["rating"] = round(sum(r["rating"] * r["minutes"] for r in rated) / weight, 2) if weight else None
    out["goals_per_90"] = _per90(out["goals"], out["minutes"])
    out["assists_per_90"] = _per90(out["assists"], out["minutes"])
    return out


def player_season(season, entries):
    rows = [competition_row(e) for e in entries]
    return {"season": season, "label": season_label(season), "totals": combine(rows),
            "teams": list(dict.fromkeys(r["team"] for r in rows if r["team"])), "competitions": rows}


def player_profile(info, seasons):
    """info: API 'player' object. seasons: {year: [statistics entries]}. Newest season first."""
    blocks = [player_season(y, seasons[y]) for y in sorted(seasons, reverse=True) if seasons[y]]
    position = next((c["position"] for b in blocks for c in b["competitions"] if c["position"]), None)
    return {"player": {"id": info.get("id"), "name": info.get("name"), "age": info.get("age"),
                       "nationality": info.get("nationality"), "position": position},
            "seasons": blocks,
            "career": combine([c for b in blocks for c in b["competitions"]]) if blocks else None}


# ---------------------------------------------------------------- teams
def team_season(season, league, stats, standing):
    stats, standing = stats or {}, standing or {}
    played = _int(_get(stats, "fixtures", "played", "total"))
    gf, ga = _int(_get(stats, "goals", "for", "total", "total")), _int(_get(stats, "goals", "against", "total", "total"))
    xg = _float(stats.get("xg_per_game"))     # not offered by the live endpoint; None means "not available"
    out = {"season": season, "label": season_label(season), "league": league,
           "played": played, "wins": _int(_get(stats, "fixtures", "wins", "total")),
           "draws": _int(_get(stats, "fixtures", "draws", "total")), "losses": _int(_get(stats, "fixtures", "loses", "total")),
           "goals_for": gf, "goals_against": ga, "goal_difference": gf - ga,
           "goals_for_per_game": round(gf / played, 2) if played else None,
           "goals_against_per_game": round(ga / played, 2) if played else None,
           "clean_sheets": _int(_get(stats, "clean_sheet", "total")),
           "failed_to_score": _int(_get(stats, "failed_to_score", "total")),
           "xg_per_game": xg, "form": (stats.get("form") or "")[-5:],
           "home": {"played": _int(_get(stats, "fixtures", "played", "home")), "wins": _int(_get(stats, "fixtures", "wins", "home")),
                    "goals_for": _int(_get(stats, "goals", "for", "total", "home")), "goals_against": _int(_get(stats, "goals", "against", "total", "home"))},
           "away": {"played": _int(_get(stats, "fixtures", "played", "away")), "wins": _int(_get(stats, "fixtures", "wins", "away")),
                    "goals_for": _int(_get(stats, "goals", "for", "total", "away")), "goals_against": _int(_get(stats, "goals", "against", "total", "away"))},
           "standing": None}
    if standing:
        out["standing"] = {"rank": standing.get("rank"), "points": standing.get("points"), "note": standing.get("description")}
    return out


def team_profile(info, blocks):
    return {"team": {"id": info.get("id"), "name": info.get("name"), "country": info.get("country"),
                     "founded": info.get("founded")},
            "seasons": sorted(blocks, key=lambda b: b["season"], reverse=True)}
