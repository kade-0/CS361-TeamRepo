# Microservice 4: Importing Local League Scores

Browser-facing service (HTML + CSS + a little JavaScript) with JSON for other programs. Own process, default **port 5003**. It does not call any other microservice and needs no API key.

```
pip install -r requirements.txt
python league_service/league_app.py        # http://127.0.0.1:5003
python -m pytest league_service
```
Leagues are saved in `league_service/data/leagues.json` (change with `LEAGUE_DATA_FILE`). That folder is git-ignored.

## Flow
**Import (story 1):** Dashboard -> *Import league* -> fill in league details, teams, matches (leave scores blank for matches not yet played) and optional player stats -> **Make League** -> preview of the sorted league -> **Change something** (back to the form, filled in) or **Submit** -> the league appears on the dashboard.

**Edit (story 2):** open a league. Every league detail, team, match and player has an **✎ Edit** button next to it. It opens the edit form with that item highlighted. **Review changes** shows a list of exactly what changed (`+` added, `−` removed, `~` changed) and a preview of the new league. **Keep editing** or **Confirm changes**. After confirming, the league page shows the list again as a "Changes saved" banner.

## Rules
- Standings are calculated from the matches every time, never stored, so they always match what was entered. Order: points, goal difference, goals scored, name. Points per win/draw/loss are set per league (default 3/1/0).
- Every league uses the same templates, so they all look alike in the preview, on the league page and after an edit.
- Matches and players refer to teams by name. If you rename a team in the edit form, matches and players that used the old name are updated automatically and the change list says so.
- Validation messages are plain English (unknown team, one score missing, bad date, duplicate team name, ...). The server re-checks everything on Submit/Confirm, so a tampered hidden field cannot save bad data.
- Limits: 40 teams, 800 matches, 1000 players per league.

## JSON
`GET /api/leagues`, `GET /api/leagues/<id>` (league, standings, results, upcoming). 404 returns `{"error": {"code": "not_found", ...}}`.

## Not included
No login or per-user ownership: anyone who can reach the service can edit any league. No delete button. Run it locally or add authentication before exposing it.
