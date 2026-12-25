"""The session log: one JSON object per line, appended and flushed to disk before the next step runs.

The log is the run's memory outside the process. If the process dies, `read` gives back every event that was
written, and loop.resume rebuilds the conversation from them. Field names follow the OpenTelemetry GenAI
conventions where one exists (gen_ai.*), so a trace viewer can be pointed at the file later.

The log holds the text of notes the run read. It stays on this machine: keep the log folder out of git and backups
that leave the machine.
"""

from __future__ import annotations

import json
import os
import time
import uuid


class SessionLog:
    def __init__(self, path: str, session_id: str | None = None):
        self.path = path
        self.session_id = session_id or uuid.uuid4().hex
        self._seq = 0
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        if os.path.exists(path):
            events = read(path)
            if events:
                self.session_id = events[0].get("session.id", self.session_id)
                self._seq = events[-1].get("seq", len(events))

    def append(self, kind: str, **fields) -> dict:
        self._seq += 1
        event = {"seq": self._seq, "ts": round(time.time(), 3), "session.id": self.session_id, "event": kind}
        event.update(fields)
        line = json.dumps(event, ensure_ascii=False, sort_keys=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return event


def read(path: str) -> list:
    """Every complete event in the file. A torn last line (a crash mid-write) is dropped, not an error."""
    events = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                break
    return events
