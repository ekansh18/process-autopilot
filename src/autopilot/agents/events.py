"""Everything that happens in a run, as one list. The live view, replay and audits all read it."""

import json
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class RunEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    seq: int
    time: str
    step: str
    type: str
    payload: dict


class EventLog:
    """Keeps events in order and, given a path, appends them to a file as they happen."""

    def __init__(self, run_id: str, path: Path | None = None):
        self.run_id = run_id
        self._path = path
        self.events: list[RunEvent] = []
        if path and path.exists():
            lines = path.read_text().splitlines()
            self.events = [RunEvent.model_validate_json(line) for line in lines]

    def emit(self, step: str, type: str, **payload) -> RunEvent:
        event = RunEvent(
            run_id=self.run_id,
            seq=len(self.events) + 1,
            time=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            step=step,
            type=type,
            payload=json.loads(json.dumps(payload)),  # a copy, and proof that it is plain JSON
        )
        self.events.append(event)
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a") as file:
                file.write(event.model_dump_json() + "\n")
        return event
