"""Pure functions for the leaderboard: normalise API rows, sort them, rank them (ties share a rank)."""
from datetime import date

STATS = {"goals": {"title": "Top scorers", "column": "Goals"}, "assists": {"title": "Top assists", "column": "Assists"}}


def current_season(today=None):
    t = today or date.today()
    return t.year if t.month >= 7 else t.year - 1


def season_label(year):
    return f"{year}/{str(year + 1)[-2:]}"


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def normalise(item):
    """One API-Football top-scorers / top-assists entry -> flat row."""
    stat = (item.get("statistics") or [{}])[0]
    player = item.get("player") or {}
    return {"player_id": player.get("id"), "name": player.get("name"),
            "team": (stat.get("team") or {}).get("name"), "team_id": (stat.get("team") or {}).get("id"),
            "appearances": _int((stat.get("games") or {}).get("appearences")),
            "minutes": _int((stat.get("games") or {}).get("minutes")),
            "goals": _int((stat.get("goals") or {}).get("total")),
            "assists": _int((stat.get("goals") or {}).get("assists"))}


def leaderboard(items, stat, limit):
    """Sort highest to lowest by `stat` ourselves (never trust the source's order). Ties on the stat share a
    rank (1, 2, 2, 4) and are listed by the other stat, then fewer minutes played, then name."""
    other = "assists" if stat == "goals" else "goals"
    rows = [normalise(i) for i in items]
    rows = [r for r in rows if r["name"] and r[stat] > 0]
    rows.sort(key=lambda r: (-r[stat], -r[other], r["minutes"], r["name"].lower()))
    rank = 0
    for i, r in enumerate(rows):
        if i == 0 or r[stat] != rows[i - 1][stat]:
            rank = i + 1
        r["rank"], r["value"] = rank, r[stat]
    return rows[:limit]
