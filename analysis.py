"""Pure analysis functions. Input is API-Football v3 format; no network, no Flask."""

STAT_KEYS = {
    "Ball Possession": "possession",
    "Total Shots": "shots_total",
    "Shots on Goal": "shots_on_target",
    "Shots off Goal": "shots_off_target",
    "Blocked Shots": "shots_blocked",
    "Total passes": "passes_total",
    "Passes accurate": "passes_accurate",
    "Passes %": "pass_accuracy",
    "Fouls": "fouls",
    "Corner Kicks": "corners",
    "Yellow Cards": "yellow_cards",
    "Red Cards": "red_cards",
    "Goalkeeper Saves": "saves",
    "expected_goals": "xg",
}
DOMINANCE_WEIGHTS = [
    ("possession", 0.30),
    ("shots_on_target", 0.35),
    ("shots_total", 0.20),
    ("corners", 0.15),
]
EVENT_TYPES = {
    "Goal": "goal",
    "Card": "card",
    "subst": "substitution",
    "Var": "var",
}


def to_number(value, default=0):
    """API-Football sends numbers as ints, strings like '58%', '2.31', or null."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip().rstrip("%")
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        return default


def team_stats(block):
    out = {k: 0 for k in STAT_KEYS.values()}
    out["xg"] = None
    for item in block.get("statistics", []):
        key = STAT_KEYS.get(item.get("type"))
        if key:
            default = None if key == "xg" else 0
            out[key] = to_number(item.get("value"), default)
    if not out["pass_accuracy"] and out["passes_total"]:
        accurate = out["passes_accurate"]
        total = out["passes_total"]
        out["pass_accuracy"] = round(100 * accurate / total, 1)
    if out["shots_total"]:
        out["shot_accuracy"] = round(
            100 * out["shots_on_target"] / out["shots_total"], 1,
        )
    else:
        out["shot_accuracy"] = 0.0
    out["name"] = (block.get("team") or {}).get("name")
    return out


def _pick(blocks, team, fallback_index):
    for block in blocks:
        block_team = block.get("team") or {}
        if (block_team.get("id") is not None
                and block_team.get("id") == team.get("id")):
            return block
    for block in blocks:
        name = (block.get("team") or {}).get("name")
        if name == team.get("name"):
            return block
    if len(blocks) > fallback_index:
        return blocks[fallback_index]
    return None


def _share(a, b):
    return 50.0 if (a + b) == 0 else 100.0 * a / (a + b)


def dominance(home, away):
    home_share = sum(
        w * _share(home[k], away[k])
        for k, w in DOMINANCE_WEIGHTS
    )
    home_share = round(home_share, 1)
    if home_share >= 60: verdict = "home"
    elif home_share <= 40: verdict = "away"
    else: verdict = "balanced"
    return {
        "home_share": home_share,
        "away_share": round(100 - home_share, 1),
        "verdict": verdict,
        "method": (
            "Weighted share of possession (30%),"
            " shots on target (35%),"
            " total shots (20%), corners (15%)."
        ),
    }


def clock(elapsed, extra):
    if extra:
        return f"{elapsed}'+{extra}'"
    return f"{elapsed}'"


def normalize_event(raw):
    time_data = raw.get("time") or {}
    elapsed = time_data.get("elapsed") or 0
    extra = time_data.get("extra") or 0
    team = raw.get("team") or {}
    player = raw.get("player") or {}
    assist = raw.get("assist") or {}
    return {
        "minute": elapsed, "extra": extra,
        "clock": clock(elapsed, extra),
        "team": team.get("name"),
        "team_id": team.get("id"),
        "player": player.get("name"),
        "player_id": player.get("id"),
        "assist": assist.get("name"),
        "assist_id": assist.get("id"),
        "type": EVENT_TYPES.get(raw.get("type"), "other"),
        "detail": raw.get("detail"),
        "comments": raw.get("comments"),
    }


def chronological(raw_events):
    """Normalized events in match order, each with a stable 0-based index."""
    evs = sorted(
        (normalize_event(e) for e in raw_events),
        key=lambda e: (e["minute"], e["extra"]),
    )
    for i, event in enumerate(evs):
        event["index"] = i
    return evs


def is_key_moment(ev):
    detail = (ev["detail"] or "").lower()
    if ev["type"] in ("goal", "var"):
        return True
    return (ev["type"] == "card"
            and ("red" in detail or "second yellow" in detail))


def _score_line(match):
    home_score = match["home_score"]
    away_score = match["away_score"]
    home = match["home"]
    away = match["away"]
    if match["status"] in ("FT", "AET", "PEN"):
        return (f"Full time: {home}"
                f" {home_score}-{away_score} {away}.")
    if home_score > away_score:
        leader = home
    elif away_score > home_score:
        leader = away
    else:
        return (f"{home} and {away} are level"
                f" at {home_score}-{away_score}"
                f" after {match['minute']}'.")
    return (f"{leader} lead"
            f" {max(home_score, away_score)}-"
            f"{min(home_score, away_score)}"
            f" after {match['minute']}'.")


def _summary(match, stats_ok, dom, home, away):
    line = _score_line(match)
    if not stats_ok:
        return line + " Detailed statistics are not available yet."
    if dom["verdict"] == "balanced":
        return (line
                + " The match is evenly balanced on the statistics.")
    if dom["verdict"] == "home":
        top, top_stats = match["home"], home
    else:
        top, top_stats = match["away"], away
    return (
        line + f" {top} are on top with "
        f"{top_stats['possession']}% possession and "
        f"{top_stats['shots_on_target']} shots on target"
        f" out of {top_stats['shots_total']}."
    )


def match_info(fixture):
    teams = fixture["teams"]
    status = fixture["fixture"]["status"]
    elapsed = status.get("elapsed") or 0
    extra = status.get("extra") or 0
    return {
        "id": fixture["fixture"]["id"],
        "league": fixture["league"]["name"],
        "status": status["short"],
        "minute": elapsed, "extra": extra,
        "clock": clock(elapsed, extra),
        "home": teams["home"]["name"],
        "away": teams["away"]["name"],
        "home_score": fixture["goals"]["home"] or 0,
        "away_score": fixture["goals"]["away"] or 0,
    }


def analyze_match(fixture, stat_blocks, events):
    teams = fixture["teams"]
    match = match_info(fixture)
    home_block = _pick(stat_blocks, teams["home"], 0)
    away_block = _pick(stat_blocks, teams["away"], 1)
    stats_ok = bool(home_block and away_block)
    if stats_ok:
        home = team_stats(home_block)
        away = team_stats(away_block)
    else:
        home, away = None, None
    dom = dominance(home, away) if stats_ok else None
    evs = chronological(events)
    return {
        "match": match,
        "statistics_available": stats_ok,
        "teams": (
            {"home": home, "away": away}
            if stats_ok else None
        ),
        "dominance": dom,
        "key_moments": [
            e for e in evs if is_key_moment(e)
        ],
        "summary": _summary(
            match, stats_ok, dom, home, away,
        ),
    }


DASHBOARD_EVENT_KEYS = (
    "index", "clock", "minute", "extra", "team",
    "team_id", "type", "detail", "player", "player_id",
)


def live_dashboard(fixture, raw_events):
    """Score, clock, and every feed event newest first."""
    events = chronological(raw_events)
    evs = [
        {k: e[k] for k in DASHBOARD_EVENT_KEYS}
        for e in reversed(events)
    ]
    return {
        "match": match_info(fixture),
        "count": len(evs),
        "events": evs,
    }


def _rate(part, whole):
    return round(100 * part / whole, 1) if whole else 0.0


def _extract_player_stats(stats_block):
    games = stats_block.get("games") or {}
    shots = stats_block.get("shots") or {}
    goals = stats_block.get("goals") or {}
    passes = stats_block.get("passes") or {}
    duels = stats_block.get("duels") or {}
    dribbles = stats_block.get("dribbles") or {}
    tackles = stats_block.get("tackles") or {}
    fouls = stats_block.get("fouls") or {}
    cards = stats_block.get("cards") or {}
    num = lambda v: to_number(v, 0)
    return {
        "position": games.get("position"),
        "minutes": num(games.get("minutes")),
        "rating": to_number(games.get("rating"), None),
        "goals": num(goals.get("total")),
        "assists": num(goals.get("assists")),
        "shots_total": num(shots.get("total")),
        "shots_on_target": num(shots.get("on")),
        "key_passes": num(passes.get("key")),
        "passes_total": num(passes.get("total")),
        "duels_total": num(duels.get("total")),
        "duels_won": num(duels.get("won")),
        "dribbles_attempted": num(dribbles.get("attempts")),
        "dribbles_success": num(dribbles.get("success")),
        "tackles": num(tackles.get("total")),
        "interceptions": num(tackles.get("interceptions")),
        "fouls_committed": num(fouls.get("committed")),
        "fouls_drawn": num(fouls.get("drawn")),
        "yellow_cards": num(cards.get("yellow")),
        "red_cards": num(cards.get("red")),
    }


def player_row(team_name, entry, team_id=None):
    stats_block = (entry.get("statistics") or [{}])[0]
    player = entry.get("player") or {}
    row = _extract_player_stats(stats_block)
    row["player_id"] = player.get("id")
    row["name"] = player.get("name")
    row["team_id"] = team_id
    row["team"] = team_name
    row["shot_accuracy"] = _rate(
        row["shots_on_target"], row["shots_total"],
    )
    row["duel_win_rate"] = _rate(
        row["duels_won"], row["duels_total"],
    )
    row["dribble_success_rate"] = _rate(
        row["dribbles_success"], row["dribbles_attempted"],
    )
    return row


def player_rows(blocks):
    """Flatten per-team player lists. Drops unused substitutes."""
    rows = []
    for block in blocks:
        team = block.get("team") or {}
        for entry in block.get("players", []):
            row = player_row(
                team.get("name"), entry, team.get("id"),
            )
            if row["minutes"] > 0:
                rows.append(row)
    return rows


def _leader(rows, key, minimum=1):
    pool = [r for r in rows if (r[key] or 0) >= minimum]
    if not pool:
        return None
    best = max(pool, key=lambda r: r[key])
    return {
        "player_id": best["player_id"],
        "player": best["name"],
        "team": best["team"],
        "value": best[key],
    }


def leaders(rows):
    """Standout player in each area."""
    rated = [r for r in rows if r["rating"] is not None]
    out = {
        "rating": _leader(rated, "rating"),
        "goals": _leader(rows, "goals"),
        "assists": _leader(rows, "assists"),
        "key_passes": _leader(rows, "key_passes"),
        "shots": _leader(rows, "shots_total"),
        "tackles": _leader(rows, "tackles"),
    }
    duel_pool = [
        r for r in rows if r["duels_total"] >= 5
    ]
    out["duel_win_rate"] = _leader(
        duel_pool, "duel_win_rate",
    )
    dribble_pool = [
        r for r in rows if r["dribbles_attempted"] >= 3
    ]
    out["dribble_success_rate"] = _leader(
        dribble_pool, "dribble_success_rate",
    )
    return out


SORT_KEYS = {
    "rating": "rating",
    "goals": "goals",
    "key_passes": "key_passes",
    "shots": "shots_total",
}


def sort_players(rows, sort="rating"):
    key = SORT_KEYS[sort]
    return sorted(
        rows,
        key=lambda r: (
            r[key] is None, -(r[key] or 0), r["name"] or "",
        ),
    )
