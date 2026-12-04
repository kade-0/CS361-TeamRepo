"""Mock data in API-Football v3 shape. Names are fictional. Used when there is no API key (or USE_MOCK=1)."""
LATEST_SEASON = 2026
LEAGUE = {"id": 39, "name": "Premier League"}


def _entry(team, tid, apps, starts, mins, rating, goals, assists, shots, on, key, tackles, yc, rc, pos):
    return {"team": {"id": tid, "name": team}, "league": {"id": 39, "name": "Premier League"},
            "games": {"appearences": apps, "lineups": starts, "minutes": mins, "position": pos, "rating": rating},
            "goals": {"total": goals, "assists": assists}, "shots": {"total": shots, "on": on},
            "passes": {"key": key}, "tackles": {"total": tackles}, "cards": {"yellow": yc, "red": rc}}


PLAYERS = {
    9001: {"profile": {"name": "M. Duarte", "age": 27, "nationality": "Portugal"}, "seasons": {
        2023: [_entry("Ridgeline SC", 701, 30, 26, 2310, "7.05", 11, 4, 80, 34, 22, 15, 3, 0, "Attacker")],
        2024: [_entry("Ridgeline SC", 701, 12, 12, 1030, "7.20", 6, 2, 41, 18, 12, 7, 1, 0, "Attacker"),
               _entry("Harbor FC", 700, 20, 18, 1550, "7.40", 9, 3, 52, 25, 20, 9, 2, 0, "Attacker")],   # mid-season transfer
        2025: [_entry("Harbor FC", 700, 34, 33, 2880, "7.55", 19, 7, 101, 52, 41, 18, 4, 0, "Attacker")],
        2026: [_entry("Harbor FC", 700, 15, 15, 1290, "7.62", 10, 5, 55, 29, 21, 8, 2, 0, "Attacker")]}},
    9002: {"profile": {"name": "L. Brandt", "age": 24, "nationality": "Germany"}, "seasons": {
        2025: [_entry("Lakeshore FC", 800, 31, 28, 2500, "7.10", 4, 12, 30, 11, 58, 40, 6, 0, "Midfielder")],
        2026: [_entry("Lakeshore FC", 800, 15, 15, 1320, "7.28", 3, 6, 19, 8, 31, 22, 3, 0, "Midfielder")]}},
    9003: {"profile": {"name": "K. Osei", "age": 30, "nationality": "Ghana"}, "seasons": {
        2026: [_entry("Dunes SC", 801, 14, 14, 1260, "6.85", 1, 0, 8, 3, 6, 38, 5, 1, "Defender")]}},
}


def _team(season, rank, pts, p, w, d, l, gf, ga, cs, fts, xg, form, desc=None):
    half = lambda n: (n // 2 + n % 2, n // 2)       # (home, away)
    mk = lambda total: {"home": half(total)[0], "away": half(total)[1], "total": total}
    return {"stats": {"form": form, "xg_per_game": xg, "clean_sheet": {"total": cs}, "failed_to_score": {"total": fts},
                      "fixtures": {"played": mk(p), "wins": mk(w), "draws": mk(d), "loses": mk(l)},
                      "goals": {"for": {"total": mk(gf)}, "against": {"total": mk(ga)}}},
            "standing": {"rank": rank, "points": pts, "description": desc}}


TEAMS = {
    700: {"info": {"name": "Harbor FC", "country": "England", "founded": 1899}, "seasons": {
        2025: _team(2025, 2, 79, 38, 24, 7, 7, 71, 33, 15, 4, 1.92, "WWDWW", "Champions League"),
        2026: _team(2026, 1, 36, 15, 11, 3, 1, 33, 10, 8, 0, 2.15, "WWWDW", "Champions League")}},
    701: {"info": {"name": "Ridgeline SC", "country": "England", "founded": 1921}, "seasons": {
        2025: _team(2025, 9, 52, 38, 14, 10, 14, 49, 51, 9, 6, 1.41, "LDWLD"),
        2026: _team(2026, 7, 21, 15, 6, 3, 6, 20, 19, 4, 2, 1.38, "WLDWL")}},
    800: {"info": {"name": "Lakeshore FC", "country": "England", "founded": 1888}, "seasons": {
        2025: _team(2025, 4, 70, 38, 21, 7, 10, 62, 41, 12, 3, 1.75, "WWLWD", "Champions League"),
        2026: _team(2026, 3, 29, 15, 9, 2, 4, 28, 17, 6, 1, 1.80, "DWWLW")}},
    801: {"info": {"name": "Dunes SC", "country": "England", "founded": 1950}, "seasons": {
        2026: _team(2026, 18, 12, 15, 3, 3, 9, 14, 30, 2, 5, 0.92, "LLDLL", "Relegation")}},
}
