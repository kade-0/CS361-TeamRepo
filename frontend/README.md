# Front end: Soccer Hub

One website (default **port 5000**) in front of the four services. It is the only thing that talks to all of them; **the services never call each other.**

```
python run_all.py            # starts all five processes, then open http://127.0.0.1:5000
```
Or start them one by one (each in its own terminal): `python app.py`, `python stats_service/stats_app.py`, `python league_service/league_app.py`, `python board_service/board_app.py`, `python frontend/portal_app.py`.

| Page | Where the content comes from |
|---|---|
| **Home** | Service status (each service's `/health`), live matches (service 1), top 5 scorers (service 7), local leagues (service 3) |
| **Live matches**, **match page** | Service 1 JSON, drawn by the portal: score, who is on top, team comparison, key moments, players. Players and teams link to their stats |
| **Player & team stats** | Service 3's own pages, shown inside the portal's navigation |
| **Leaderboard** | Service 7's page, shown inside the portal |
| **Local leagues** | Service 4's pages (dashboard, import, edit), shown inside the portal |

Click a player on a match page or the leaderboard and you land on their season-by-season stats without leaving the site.

## If a service is not running
Only the part that needs it says so. The home page shows an offline badge and "not reachable" in that panel; a framed page shows the command to start it. Nothing else breaks.

## Settings (`.env` or environment)
`MATCH_URL`, `STATS_URL`, `LEAGUE_URL`, `BOARD_URL` (defaults `http://127.0.0.1:5001` to `5004`), `PORTAL_PORT` (5000), `PLAYER_URL_TEMPLATE` (for the leaderboard service, set by `run_all.py`).
These URLs are opened by the visitor's browser as well as by the portal, so they must be reachable from both.

## Notes
- The portal only frames pages that belong to the right service (`?path=` is checked), so a crafted link cannot make it frame another site.
- Run locally. It uses Flask's development server and has no login.
