"""Start the whole platform: the four services and the front end, each as its own separate process.
    python run_all.py            then open http://127.0.0.1:5000
Press Ctrl+C to stop everything. Any .env settings (API key, USE_MOCK=1, ...) are picked up by every process."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PROCESSES = [   # name, script, port
    ("match analysis", "app.py", 5001),
    ("player & team stats", os.path.join("stats_service", "stats_app.py"), 5002),
    ("local leagues", os.path.join("league_service", "league_app.py"), 5003),
    ("leaderboard", os.path.join("board_service", "board_app.py"), 5004),
    ("front end", os.path.join("frontend", "portal_app.py"), 5000),
]


def main():
    env = dict(os.environ)
    # Player names on the leaderboard open the stats page inside the front end rather than on the stats service alone.
    env.setdefault("PLAYER_URL_TEMPLATE", "http://127.0.0.1:5000/stats?path=/players/{id}")
    running = []
    try:
        for name, script, port in PROCESSES:
            running.append((name, subprocess.Popen([sys.executable, os.path.join(ROOT, script)], cwd=ROOT, env=env)))
            print(f"started {name:<22} http://127.0.0.1:{port}")
        print("\nOpen http://127.0.0.1:5000   (Ctrl+C to stop all)\n")
        while True:
            time.sleep(1)
            for name, p in running:
                if p.poll() is not None:
                    print(f"{name} stopped with exit code {p.returncode}; stopping everything.")
                    return
    except KeyboardInterrupt:
        pass
    finally:
        for _, p in running:
            if p.poll() is None:
                p.terminate()
        for _, p in running:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    main()
