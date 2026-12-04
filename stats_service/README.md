# Microservice 3: Player & Team Statistics

Browser-facing service (HTML + CSS) with the same data available as JSON. Own process, default **port 5002**. It does not call any other microservice.

```
pip install -r requirements.txt
python stats_service/stats_app.py          # http://127.0.0.1:5002
python -m pytest stats_service
```
Uses `API_FOOTBALL_KEY` from the repo's `.env`. With no key (or `USE_MOCK=1`) it serves built-in fictional data, so you can demo it offline. `GET /health` shows which source is active.

## Pages
| Page | What it shows |
|---|---|
| `/` | Search for a player or a team |
| `/search?type=player\|team&q=name` | Matching players/teams (min 3 characters) |
| `/players/<id>?seasons=2` | Season-by-season table (apps, minutes, goals, assists, shots, key passes, tackles, cards, rating), career total, per-90 rates, club split when a player moved mid-season |
| `/teams/<id>?seasons=2` | Per season: league position, points, W-D-L, goals for/against, goals per game, xG per game, clean sheets, form, home/away split |

`seasons` = how many seasons to show, newest first (1-5, default 2 = this season and last).

## JSON (same data)
`/api/search`, `/api/players/<id>`, `/api/teams/<id>`. Errors are `{"error": {"code", "message"}}` (400 `bad_parameter`, 404 `player_not_found` / `team_not_found` / `stats_not_found`, 429 `rate_limited`, 502 `upstream_*`). HTML routes show the same errors as a page.

## How a team page is built (user story 2)
name -> team id -> that team's league for each season -> team statistics + standings for that league and season -> HTML.

## Notes
- **Speed:** each upstream call times out at 8 s and a page needs at most 3 in a row per season (seasons load in parallel), so the worst case stays under 30 s. Responses are cached `STATS_CACHE_TTL` seconds (default 300). Each page shows how long it took.
- **Accuracy:** numbers come straight from the provider; the service only adds up competitions and divides. Ratings are averaged weighted by minutes played.
- **xG:** API-Football's season team-statistics endpoint has no xG, so the live source shows "n/a". The mock source has values so you can see the layout.
- **Free API plan:** API-Football's free plan only covers some past seasons. A season it refuses is treated as "no data" rather than an error.
- Season = the year it starts (August to May), so December 2026 is season 2026 = "2026/27".
