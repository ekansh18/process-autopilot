"""Writes claims.csv, claims.xes and claims.bpmn: a made-up insurance process to try the import.

One problem is planted: travel claims sent through the app often skip the assessment.

  uv run python examples/make_examples.py
"""

import random
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pm4py
from pm4py.objects.bpmn.obj import BPMN

HERE = Path(__file__).parent


def claims(count: int = 1200, seed: int = 7) -> pd.DataFrame:
    draw, rows = random.Random(seed), []
    for number in range(1, count + 1):
        product = draw.choice(["Travel", "Household", "Car", "Liability"])
        channel = draw.choice(["app", "phone", "letter"])
        region = draw.choice(["North", "South", "West"])
        skips = draw.random() < (0.55 if (product, channel) == ("Travel", "app") else 0.01)
        steps = ["Register claim", "Check documents"]
        if draw.random() < 0.05:
            steps.append("Check documents")
        steps += [] if skips else ["Assess claim"]
        steps += ["Approve claim", "Pay out"] if draw.random() < 0.8 else ["Reject claim"]
        when = datetime(2026, 1, 5, 8, tzinfo=timezone.utc) + timedelta(hours=draw.uniform(0, 4000))
        for step in [*steps, "Close claim"]:
            rows.append(
                {
                    "claim": f"C-{number:04}",
                    "step": step,
                    "finished": when.isoformat(timespec="seconds"),
                    "product": product,
                    "channel": channel,
                    "region": region,
                }
            )
            when += timedelta(days=draw.lognormvariate(0.3, 0.6))
    return pd.DataFrame(rows)


def model() -> BPMN:
    """Register, check, assess, then either approve and pay out, or reject. Then close."""
    graph = BPMN()
    begin, finish = BPMN.StartEvent(name="start"), BPMN.EndEvent(name="end")
    split, join = BPMN.ExclusiveGateway(name="decision"), BPMN.ExclusiveGateway(name="done")
    register, check, assess, approve, pay, reject, close = (
        BPMN.Task(name=name)
        for name in ("Register claim", "Check documents", "Assess claim", "Approve claim",
                     "Pay out", "Reject claim", "Close claim")
    )  # fmt: skip
    for path in (
        (begin, register, check, assess, split, approve, pay, join, close, finish),
        (split, reject, join),
    ):
        for source, target in zip(path, path[1:]):
            graph.add_flow(BPMN.SequenceFlow(source, target))
    return graph


if __name__ == "__main__":
    log = claims()
    log.to_csv(HERE / "claims.csv", index=False)
    named = log.rename(
        columns={
            "claim": "case:concept:name", "step": "concept:name", "finished": "time:timestamp",
            "product": "case:product", "channel": "case:channel", "region": "case:region",
        }
    )  # fmt: skip
    named["time:timestamp"] = pd.to_datetime(named["time:timestamp"], utc=True)
    pm4py.write_xes(named, str(HERE / "claims.xes"))
    pm4py.write_bpmn(model(), str(HERE / "claims.bpmn"))
    # The writer puts a company's address in as the namespace. Any address works.
    text = (HERE / "claims.bpmn").read_text()
    (HERE / "claims.bpmn").write_text(
        re.sub(r'targetNamespace="[^"]*"', 'targetNamespace="urn:process-autopilot:example"', text)
    )
