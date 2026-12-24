"""Checks every case of a log against a BPMN model."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pm4py

from autopilot.imports.errors import CannotRead
from autopilot.mining.logs import ACTIVITY, CASE, TIME


@dataclass(frozen=True)
class ModelCheck:
    """`off_model` holds the IDs of cases that do not follow the model."""

    off_model: frozenset[str]
    only_in_log: tuple[str, ...]
    only_in_model: tuple[str, ...]


def check_against_model(events: pd.DataFrame, path: Path) -> ModelCheck:
    try:
        net, start, end = pm4py.convert_to_petri_net(pm4py.read_bpmn(str(path)))
    except Exception as error:  # the reader raises many kinds of errors for a broken file
        raise CannotRead("This BPMN file could not be read as a process model.") from error
    labels = {t.label for t in net.transitions if t.label}
    if not labels:
        raise CannotRead("This BPMN model has no named tasks.")

    # Names are compared without looking at capitals or extra spaces.
    in_model = {_plain(label): label for label in labels}
    names = events[ACTIVITY].map(lambda a: in_model.get(_plain(a), a))
    only_in_log = tuple(sorted(set(names) - labels))
    if labels.isdisjoint(names):
        raise CannotRead(
            "No task name in the BPMN model matches a step in the log. Model: "
            f"{_some(labels)}. Log: {_some(set(names))}."
        )

    log = pd.DataFrame({CASE: events[CASE], ACTIVITY: names, TIME: events[TIME]})
    paths = log.groupby(CASE, sort=False)[ACTIVITY].agg(tuple)
    follows = _which_paths_follow(set(paths), labels, net, start, end)
    return ModelCheck(
        off_model=frozenset(paths.index[~paths.map(follows).astype(bool)]),
        only_in_log=only_in_log,
        only_in_model=tuple(sorted(labels - set(names))),
    )


def _which_paths_follow(paths: set[tuple], labels: set[str], net, start, end) -> dict[tuple, bool]:
    """Replays each different path once. A path with a step the model lacks never fits."""
    result = {path: False for path in paths}
    known = sorted(path for path in paths if labels.issuperset(path))
    if not known:
        return result
    began = pd.Timestamp("2026-01-01", tz="UTC")
    replay = pd.DataFrame(
        [
            {CASE: str(number), ACTIVITY: step, TIME: began + pd.Timedelta(minutes=position)}
            for number, path in enumerate(known)
            for position, step in enumerate(path)
        ]
    )
    outcomes = pm4py.conformance_diagnostics_token_based_replay(
        replay, net, start, end, return_diagnostics_dataframe=True
    )
    for number, fits in zip(outcomes["case_id"], outcomes["is_fit"], strict=True):
        result[known[int(number)]] = bool(fits)
    return result


def _plain(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def _some(names: set[str]) -> str:
    listed = sorted(names)
    return ", ".join(listed[:5]) + (" ..." if len(listed) > 5 else "")
