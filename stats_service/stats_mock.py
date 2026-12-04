"""Mock data in API-Football v3 shape. Names are fictional. Used when there is no API key (or USE_MOCK=1)."""
LATEST_SEASON = 2026
LEAGUE = {"id": 39, "name": "Premier League"}


def _entry(team, tid, apps, starts, mins, rating, goals, assists, shots, on, key, tackles, yc, rc, pos):
    return {"team": {"id": tid, "name": team}, "league": {"id": 39, "name": "Premier League"},
            "games": {"appearences": apps, "lineups": starts, "minutes": mins, "position": pos, "rating": rating},
            "goals": {"total": goals, "assists": assists}, "shots": {"total": shots, "on": on},
            "passes": {"key": key}, "tackles": {"total": tackles}, "cards": {"yellow": yc, "red": rc}}


def _line(team, tid, pos, goals, assists, mins, rating):
    """One season line, with the secondary numbers derived so every mock player has a full set."""
    apps = max(mins // 85, 1)
    d = pos == "Defender"
    return _entry(team, tid, apps, max(apps - 2, 0), mins, rating, goals, assists, goals * 5 + 6, goals * 2 + 3,
                  assists * 3 + 4, 38 if d else 14, 4 if d else 2, 0, pos)


# ids and names match the match-analysis service's mock data so links between the services work.
# (id, name, age, nationality, position, 2025 line, 2026 line)  line = (team, team id, goals, assists, minutes, rating)
_P = [
    (101, "M. Duarte", 27, "Portugal", "Attacker", ("Harbor FC", 700, 19, 7, 2880, "7.55"), ("Tottenham", 47, 10, 5, 1290, "7.62")),
    (102, "S. Halvorsen", 29, "Norway", "Midfielder", ("Tottenham", 47, 8, 6, 2600, "7.10"), ("Tottenham", 47, 6, 3, 1280, "7.25")),
    (103, "L. Brandt", 24, "Germany", "Midfielder", ("Lakeshore FC", 800, 4, 12, 2500, "7.10"), ("Tottenham", 47, 3, 9, 1320, "7.28")),
    (201, "R. Vance", 26, "England", "Attacker", ("Coventry City", 1500, 11, 3, 2400, "6.95"), ("Coventry City", 1500, 7, 2, 1250, "7.05")),
    (202, "K. Osei", 30, "Ghana", "Midfielder", ("Dunes SC", 801, 2, 4, 2300, "6.70"), ("Coventry City", 1500, 1, 5, 1260, "6.85")),
    (203, "D. Mills", 31, "Wales", "Defender", ("Coventry City", 1500, 1, 0, 2700, "6.60"), ("Coventry City", 1500, 0, 1, 1100, "6.45")),
    (401, "J. Marsh", 28, "England", "Attacker", ("Harbor FC", 700, 14, 4, 2700, "7.20"), ("Harbor FC", 700, 9, 2, 1300, "7.30")),
    (402, "C. Dunn", 25, "Scotland", "Attacker", ("Ridgeline SC", 701, 9, 2, 2500, "6.90"), ("Ridgeline SC", 701, 5, 1, 1200, "6.95")),
    (405, "R. Aziz", 23, "Morocco", "Attacker", ("Ridgeline SC", 701, 12, 5, 2650, "7.15"), ("Ridgeline SC", 701, 8, 3, 1290, "7.20")),
    (501, "A. Berg", 26, "Sweden", "Attacker", ("Lakeshore FC", 800, 17, 6, 2900, "7.45"), ("Lakeshore FC", 800, 12, 4, 1330, "7.55")),
    (502, "C. Lind", 27, "Sweden", "Midfielder", ("Lakeshore FC", 800, 3, 11, 2700, "7.05"), ("Lakeshore FC", 800, 2, 8, 1300, "7.15")),
    (503, "E. Holt", 22, "England", "Midfielder", ("Lakeshore FC", 800, 6, 7, 2100, "7.00"), ("Lakeshore FC", 800, 5, 6, 1150, "7.10")),
    (104, "A. Weiss", 28, "Austria", "Defender", ("Tottenham", 47, 2, 1, 3000, "6.80"), ("Tottenham", 47, 1, 1, 1300, "6.90")),
    (105, "T. Ivanov", 20, "Bulgaria", "Midfielder", ("Tottenham", 47, 0, 1, 400, "6.40"), ("Tottenham", 47, 0, 0, 180, "6.50")),
    (106, "B. Reserve", 33, "England", "Goalkeeper", ("Tottenham", 47, 0, 0, 300, "6.60"), ("Tottenham", 47, 0, 0, 90, "6.60")),
    (204, "P. Njoku", 29, "Nigeria", "Goalkeeper", ("Coventry City", 1500, 0, 0, 3420, "6.90"), ("Coventry City", 1500, 0, 0, 1350, "7.00")),
    (403, "T. Boyd", 27, "England", "Defender", ("Harbor FC", 700, 1, 1, 2900, "6.75"), ("Harbor FC", 700, 0, 1, 1250, "6.80")),
    (404, "N. Park", 26, "Korea Republic", "Defender", ("Ridgeline SC", 701, 0, 2, 2800, "6.70"), ("Ridgeline SC", 701, 0, 1, 1100, "6.55")),
    (406, "Z. Okoro", 21, "Nigeria", "Midfielder", ("Ridgeline SC", 701, 1, 1, 900, "6.60"), ("Ridgeline SC", 701, 1, 0, 500, "6.70")),
    (301, "A. Ruiz", 25, "Spain", "Attacker", ("Portland", 1600, 8, 3, 2500, "7.00"), ("Portland", 1600, 5, 2, 1100, "7.05")),
]
PLAYERS = {pid: {"profile": {"name": n, "age": age, "nationality": nat},
                 "seasons": {2025: [_line(l25[0], l25[1], pos, *l25[2:])], 2026: [_line(l26[0], l26[1], pos, *l26[2:])]}}
           for pid, n, age, nat, pos, l25, l26 in _P}
# Duarte also has older seasons, including a mid-season transfer, to show how a career reads.
PLAYERS[101]["seasons"][2023] = [_entry("Ridgeline SC", 701, 30, 26, 2310, "7.05", 11, 4, 80, 34, 22, 15, 3, 0, "Attacker")]
PLAYERS[101]["seasons"][2024] = [_entry("Ridgeline SC", 701, 12, 12, 1030, "7.20", 6, 2, 41, 18, 12, 7, 1, 0, "Attacker"),
                                 _entry("Harbor FC", 700, 20, 18, 1550, "7.40", 9, 3, 52, 25, 20, 9, 2, 0, "Attacker")]


def _team(season, rank, pts, p, w, d, l, gf, ga, cs, fts, xg, form, desc=None):
    half = lambda n: (n // 2 + n % 2, n // 2)       # (home, away)
    mk = lambda total: {"home": half(total)[0], "away": half(total)[1], "total": total}
    return {"stats": {"form": form, "xg_per_game": xg, "clean_sheet": {"total": cs}, "failed_to_score": {"total": fts},
                      "fixtures": {"played": mk(p), "wins": mk(w), "draws": mk(d), "loses": mk(l)},
                      "goals": {"for": {"total": mk(gf)}, "against": {"total": mk(ga)}}},
            "standing": {"rank": rank, "points": pts, "description": desc}}


TEAMS = {
    1600: {"info": {"name": "Portland", "country": "USA", "founded": 2009}, "seasons": {
        2026: _team(2026, 6, 41, 30, 11, 8, 11, 44, 45, 8, 6, 1.38, "DLWDL")}},
    1601: {"info": {"name": "Seattle", "country": "USA", "founded": 2007}, "seasons": {
        2026: _team(2026, 4, 48, 30, 14, 6, 10, 46, 38, 10, 5, 1.52, "WWDLW")}},
    47: {"info": {"name": "Tottenham", "country": "England", "founded": 1882}, "seasons": {
        2025: _team(2025, 5, 66, 38, 19, 9, 10, 64, 45, 10, 3, 1.70, "WLWDW"),
        2026: _team(2026, 2, 31, 15, 9, 4, 2, 31, 15, 6, 1, 1.95, "WWDWW")}},
    1500: {"info": {"name": "Coventry City", "country": "England", "founded": 1883}, "seasons": {
        2025: _team(2025, 12, 47, 38, 12, 11, 15, 44, 55, 8, 7, 1.20, "LDLWD"),
        2026: _team(2026, 14, 17, 15, 4, 5, 6, 18, 24, 3, 4, 1.15, "LDWLL")}},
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
