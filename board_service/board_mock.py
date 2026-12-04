"""Mock leaderboard data in API-Football shape. Same fictional players and ids as the other services' mock data."""
LATEST_SEASON = 2026
LEAGUES = {39: "Premier League"}

# id, name, team, team id, then (goals, assists, minutes) for 2025 and 2026. Matches the stats service's mock numbers.
_P = [
    (101, "M. Duarte", "Tottenham", 47, (19, 7, 2880), (10, 5, 1290)),
    (102, "S. Halvorsen", "Tottenham", 47, (8, 6, 2600), (6, 3, 1280)),
    (103, "L. Brandt", "Tottenham", 47, (4, 12, 2500), (3, 9, 1320)),
    (201, "R. Vance", "Coventry City", 1500, (11, 3, 2400), (7, 2, 1250)),
    (202, "K. Osei", "Coventry City", 1500, (2, 4, 2300), (1, 5, 1260)),
    (401, "J. Marsh", "Harbor FC", 700, (14, 4, 2700), (9, 2, 1300)),
    (402, "C. Dunn", "Ridgeline SC", 701, (9, 2, 2500), (5, 1, 1200)),
    (405, "R. Aziz", "Ridgeline SC", 701, (12, 5, 2650), (8, 3, 1290)),
    (501, "A. Berg", "Lakeshore FC", 800, (17, 6, 2900), (12, 4, 1330)),
    (502, "C. Lind", "Lakeshore FC", 800, (3, 11, 2700), (2, 8, 1300)),
    (503, "E. Holt", "Lakeshore FC", 800, (6, 7, 2100), (5, 6, 1150)),
]


def _item(pid, name, team, tid, goals, assists, minutes):
    return {"player": {"id": pid, "name": name},
            "statistics": [{"team": {"id": tid, "name": team}, "league": {"id": 39},
                            "games": {"appearences": max(minutes // 85, 1), "minutes": minutes},
                            "goals": {"total": goals, "assists": assists}}]}


# Deliberately NOT in rank order: the service must sort, not trust the source.
TOP = {}
for _i, _year in enumerate((2025, 2026)):
    TOP[(39, _year)] = [_item(pid, n, t, tid, *seasons[_i]) for pid, n, t, tid, *seasons in reversed(_P)]
