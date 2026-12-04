"""Tiny JSON-file store for leagues. One lock + atomic replace so two requests cannot corrupt the file."""
import json
import os
import tempfile
import threading
from datetime import datetime, timezone


class LeagueStore:
    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _write(self, data):
        folder = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def all(self):
        with self._lock:
            return sorted(self._read().values(), key=lambda l: l["created"], reverse=True)

    def get(self, league_id):
        with self._lock:
            return self._read().get(league_id)

    def save(self, league_id, league, last_changes=None):
        """Create or replace a league. Returns the stored record."""
        with self._lock:
            data = self._read()
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            record = {**league, "id": league_id, "created": data.get(league_id, {}).get("created", now),
                      "updated": now, "last_changes": last_changes or []}
            data[league_id] = record
            self._write(data)
            return record
