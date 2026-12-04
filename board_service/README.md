# Microservice 7: Leaderboard (top scorers & top assists)

Adapted from "Account Balance Leaderboard": instead of ranking users by balance, it ranks players by goals or assists. Own process, default **port 5004**. It does not call any other microservice.

```
python board_service/board_app.py          # http://127.0.0.1:5004
python -m pytest board_service
```
Uses `API_FOOTBALL_KEY` from `.env`; with no key (or `USE_MOCK=1`) it serves built-in fictional data (Premier League only).

## Story 1: fan
Open the page, choose ranking / league / season and press **Display leaderboard**. Player names link to the player's stats page (`PLAYER_URL_TEMPLATE`, default `http://127.0.0.1:5002/players/{id}`; `run_all.py` points it at the front end).

## Story 2: developer
`GET /api/leaderboard?stat=goals|assists&league=39&season=2026&limit=10`
```json
{"stat": "goals", "league": {"id": 39, "name": "Premier League"}, "season": 2026, "season_label": "2026/27",
 "count": 10, "as_of": "2026-12-04T18:00:00+00:00", "source": "api-football",
 "leaders": [{"rank": 1, "player_id": 501, "name": "A. Berg", "team": "Lakeshore FC", "team_id": 800,
              "appearances": 15, "minutes": 1330, "goals": 12, "assists": 4, "value": 12}]}
```
`GET /api/leagues` lists the leagues you can ask for (Premier League, La Liga, Serie A, Bundesliga, Ligue 1, MLS on the live source). Errors: `{"error": {"code", "message"}}`, 400 `bad_parameter`, 429 `rate_limited`, 502 `upstream_*`.

## Rules that match the acceptance criteria
- **Descending order, always:** the service sorts the data itself and never trusts the order it was given. Players level on the stat share a rank (1, 2, 2, 4), then are listed by the other stat, fewer minutes, then name.
- **Latest data:** cached for only 60 seconds (`BOARD_CACHE_TTL`); every response says when it was produced (`as_of`).
- Players with 0 of the stat are left out. API-Football returns at most the top 20, so `limit` above 20 still gives up to 20.
- The old "I am logged in" condition was dropped: this repo has no accounts.

## If the leaderboard is empty or shows a notice
- **API-Football's free plan only covers older seasons** (currently about 2021 to 2023). Asking for a newer one now shows a yellow notice with the API's own message instead of an empty table (JSON: HTTP 403, code `plan_limit`).
- To make the older season the default, add this line to `.env` and restart: `SEASON=2023`. (Only used with the live API; the mock data ignores it.) The stats service reads the same setting.
- Check your key directly: open `http://127.0.0.1:5004/api/leaderboard?season=2023`. A JSON `error` tells you what is wrong (`upstream_auth` = bad key, `rate_limited` = daily limit reached).
- To see the page working with no API at all, start with `USE_MOCK=1`.
