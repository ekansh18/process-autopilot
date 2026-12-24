"""Keeps track of runs: starts them, passes on their events, and hands over decisions."""

import asyncio
import logging
import re
import secrets
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from autopilot.agents.events import EventLog, RunEvent
from autopilot.agents.graph import Autopilot, LogOnly
from autopilot.agents.llm import Model, ModelUnavailable
from autopilot.agents.repair import RepairAgent
from autopilot.agents.rules import RulesModel
from autopilot.api.rules import Benches
from autopilot.api.workspaces import NotFound, Workspaces
from autopilot.mining.logs import Log
from autopilot.sim.control import ApprovalMissing, ErpControl
from autopilot.sim.limits import Task
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS

MAX_ACTIVE = 3
RUN_ID = re.compile(r"[A-Za-z0-9]+-(ai|rules|repair)-[A-Za-z0-9-]+")

Engine = Literal["ai", "rules", "repair"]
Status = Literal["running", "waiting", "finished", "failed", "interrupted"]

logger = logging.getLogger(__name__)


class Busy(RuntimeError):
    pass


class LiveLog(EventLog):
    """An event log that wakes everyone who is watching."""

    def __init__(self, run_id: str, path: Path | None = None):
        super().__init__(run_id, path)
        self.changed = asyncio.Event()

    def emit(self, step: str, type: str, **payload) -> RunEvent:
        event = super().emit(step, type, **payload)
        self.wake()
        return event

    def wake(self) -> None:
        self.changed.set()
        self.changed = asyncio.Event()


@dataclass
class Run:
    id: str
    source: str
    engine: Engine
    log: LiveLog
    problem: str | None = None  # the one a person asked about, on logs other than purchasing
    data: Log | None = field(default=None, repr=False)  # the log as it was when the run started
    pilot: Autopilot | RepairAgent | None = None  # built when needed for runs from before a restart
    erp: ErpControl | None = None  # only for simulated scenarios
    task: asyncio.Task | None = field(default=None, repr=False)

    @property
    def status(self) -> Status:
        if self.task and not self.task.done():
            return "running"
        last = self.log.events[-1].type if self.log.events else ""
        return {"ended": "finished", "approval_requested": "waiting", "failed": "failed"}.get(
            last, "interrupted"
        )

    def summary(self) -> dict:
        events = self.log.events
        ended = next((e.payload["outcome"] for e in events if e.type == "ended"), None)
        return {
            "id": self.id,
            "source": self.source,
            "engine": self.engine,
            "problem": self.problem,
            "status": self.status,
            "outcome": ended,
            "started": events[0].time if events else None,
        }


class Runs:
    """Runs on simulated scenarios are kept in `folder`. Runs on all other logs stay in memory
    only, like uploads, and are gone when the program stops."""

    def __init__(
        self,
        folder: Path,
        saver,
        connect: Callable[[], Model],
        workspaces: Workspaces,
        benches: Benches,
    ):
        self._folder, self._saver, self._connect = folder, saver, connect
        self._workspaces, self._benches = workspaces, benches
        self._runs: dict[str, Run] = {}
        for path in sorted(folder.glob("*.jsonl")):
            self._load(path)

    def _load(self, path: Path) -> None:
        source, engine = (path.stem.split("-") + [""])[:2]
        if source not in DEV_SCENARIOS or not RUN_ID.fullmatch(path.stem):
            return
        try:
            self._runs[path.stem] = Run(path.stem, source, engine, LiveLog(path.stem, path))
        except ValueError:
            logger.warning("Skipped an unreadable run file: %s", path.name)

    # Runs

    def forget(self, log_id: str) -> None:
        """Runs on an upload are removed together with it."""
        for run in [r for r in self._runs.values() if r.source == log_id]:
            if run.task:
                run.task.cancel()
            del self._runs[run.id]

    def all(self) -> list[dict]:
        found = [run.summary() for run in self._runs.values()]
        return sorted(found, key=lambda r: r["started"] or "", reverse=True)

    def get(self, run_id: str) -> Run:
        if run_id not in self._runs:
            raise NotFound("There is no such run.")
        return self._runs[run_id]

    def start(self, source: str, engine: Engine, problem: str | None = None) -> Run:
        data = None if source in DEV_SCENARIOS else self._workspaces.get(source).about(problem)
        run = self._new(source, engine, problem if data else None, data)
        return self._begin(run, run.pilot.start)

    def repair(self, source: str, task: Task, words: str) -> Run:
        """The repair agent looks for rules against one problem in one group."""
        run = self._new(source, "repair", task.problem)
        return self._begin(run, lambda: run.pilot.start(task, words))

    def _new(self, source: str, engine: Engine, problem: str | None, data: Log | None = None):
        self._check_room()
        moment = datetime.now(timezone.utc)
        run_id = f"{source}-{engine}-{moment:%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        path = self._folder / f"{run_id}.jsonl" if source in DEV_SCENARIOS else None
        run = Run(run_id, source, engine, LiveLog(run_id, path), problem, data)
        run.pilot = self._build(run)  # fails here, before anything is stored, if there is no key
        return run

    def _begin(self, run: Run, step) -> Run:
        self._runs[run.id] = run
        run.task = asyncio.create_task(self._work(run, step))
        return run

    async def decide(self, run_id: str, change_id: str, approved: bool, comment: str) -> Run:
        run = self.get(run_id)
        if run.task and run.log.events and run.log.events[-1].type == "approval_requested":
            await asyncio.wait({run.task})  # a quick click can arrive while the run is pausing
        if run.status != "waiting" or run.log.events[-1].payload["change_id"] != change_id:
            raise ApprovalMissing("This change is not waiting for a decision.")
        self._check_room()
        run.pilot = pilot = run.pilot or self._build(run)
        # From here the run counts as running, so a second click can't decide again.
        run.task = asyncio.create_task(
            self._work(run, lambda: pilot.decide(approved, change_id, comment))
        )
        return run

    async def follow(self, run_id: str, after: int = 0) -> AsyncIterator[RunEvent]:
        """Every event after number `after`, then new ones until the run is over."""
        run = self.get(run_id)
        while True:
            changed = run.log.changed
            for event in run.log.events[after:]:
                after = event.seq
                yield event
            if after < len(run.log.events):
                continue
            if run.status in ("finished", "failed", "interrupted"):
                return
            await changed.wait()

    async def close(self) -> None:
        tasks = [r.task for r in self._runs.values() if r.task and not r.task.done()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # Helpers

    def _check_room(self) -> None:
        if sum(run.status == "running" for run in self._runs.values()) >= MAX_ACTIVE:
            raise Busy("Too many runs at once. Wait until one has finished.")

    def _build(self, run: Run) -> Autopilot | RepairAgent:
        if run.engine == "repair":
            return RepairAgent(
                self._benches.get(run.source), self._connect(), run.log, self._saver
            )
        if run.data:
            erp, words, saver = LogOnly(run.data), run.data.words, None
        else:
            erp = run.erp = ErpControl(DEV_SCENARIOS[run.source])
            words, saver = None, self._saver
        if run.engine == "ai":
            model = self._connect()
        else:
            model = RulesModel(words) if words else RulesModel()
        return Autopilot(erp, model, run.log, saver)

    async def _work(self, run: Run, step) -> None:
        try:
            if run.erp:
                # Simulating takes a moment. In a thread it does not hold up other visitors.
                await asyncio.to_thread(run.erp.measure, Policy())
            await step()
        except asyncio.CancelledError:
            raise
        except ModelUnavailable as error:  # written for people, and never contains the key
            run.log.emit("run", "failed", reason=str(error))
        except Exception:
            logger.exception("Run %s failed", run.id)
            run.log.emit("run", "failed", reason="Something went wrong. See the server log.")
        finally:
            # The task counts as running until it ends, so tell watchers once it has.
            asyncio.get_running_loop().call_soon(run.log.wake)
