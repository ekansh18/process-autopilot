import asyncio
import gzip
import json
from pathlib import Path

import pandas as pd
import pm4py
import pytest
from pm4py.objects.bpmn.obj import BPMN

from autopilot.agents.events import EventLog
from autopilot.agents.graph import Autopilot, LogOnly
from autopilot.agents.rules import RulesModel
from autopilot.domain import PURCHASE_TO_PAY
from autopilot.imports import files
from autopilot.imports.build import import_log
from autopilot.imports.errors import CannotRead, ColumnsNeeded
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.mining.cases import build_cases
from autopilot.sim.scenarios import DEV_SCENARIOS

EXAMPLES = Path(__file__).parents[1] / "examples"
CSV, XES, MODEL = (EXAMPLES / f"claims.{ending}" for ending in ("csv", "xes", "bpmn"))


@pytest.fixture(scope="module")
def order_log():
    return DEV_SCENARIOS["s01"].simulate()


def table(tmp_path, text, name="log.csv", **options):
    path = tmp_path / name
    path.write_text(text)
    return import_log(path, name, **options)


SMALL = "case,activity,timestamp,team\n1,A,2026-01-01,x\n1,B,2026-01-02,x\n2,A,2026-01-01,y\n2,B,2026-01-05,y\n"


# Formats


def test_csv_and_xes_of_the_same_log_give_the_same_answers():
    logs = [import_log(CSV, "claims.csv", columns={"case": "claim", "activity": "step", "time": "finished"}),
            import_log(XES, "claims.xes")]  # fmt: skip
    first, second = (Toolbox(i.log, None) for i in logs)
    assert first.words.dimensions == ("product", "channel", "region")
    assert first.describe_log()["data"]["orders"] == 1200
    for question in ("list_deviations", "get_process_map"):
        assert getattr(first, question)()["data"] == getattr(second, question)()["data"]


def test_zipped_xes(tmp_path):
    path = tmp_path / "upload"
    path.write_bytes(gzip.compress(XES.read_bytes()))
    assert len(import_log(path, "Claims.XES.GZ").log.cases) == 1200


@pytest.mark.parametrize("wrap", [lambda rows: rows, lambda rows: {"events": rows}])
def test_json_list_of_events(tmp_path, wrap):
    rows = pd.read_csv(CSV).head(200).to_dict("records")
    text = json.dumps(wrap(rows)).replace('"claim"', '"case_id"').replace('"finished"', '"time"')
    got = table(tmp_path, text, "log.json")
    assert got.log.words.dimensions == ("product", "channel", "region")


@pytest.mark.parametrize("ending", ["json", "xml", "sqlite"])
def test_our_own_ocel_gets_the_purchase_to_pay_checks(tmp_path, order_log, ending):
    path = tmp_path / f"log.{ending}"
    getattr(pm4py, f"write_ocel2_{ending}")(order_log, str(path))
    log = import_log(path, path.name).log
    assert log.words == PURCHASE_TO_PAY
    expected = build_cases(order_log)
    problems = list(PURCHASE_TO_PAY.problems)
    assert log.cases[problems].sum().to_dict() == expected[problems].sum().to_dict()


def test_an_object_type_of_an_ocel_can_be_the_case(tmp_path, order_log):
    path = tmp_path / "log.json"
    pm4py.write_ocel2_json(order_log, str(path))
    got = import_log(path, "log.json", object_type="invoice")
    assert "order" in got.object_types and "channel" in got.log.words.dimensions
    with pytest.raises(CannotRead, match="Unknown object type"):
        import_log(path, "log.json", object_type="ship")


# Columns and values


def test_unknown_columns_are_asked_for():
    with pytest.raises(ColumnsNeeded) as asked:
        import_log(CSV, "claims.csv")
    assert asked.value.columns == ["claim", "step", "finished", "product", "channel", "region"]
    assert asked.value.guess == {"case": None, "activity": "step", "time": None}


def test_semicolons_and_german_dates(tmp_path):
    text = "Case ID;Activity;Timestamp;Team\n1;A;13.01.2026 08:00;x\n1;B;02.02.2026 09:00;x\n2;A;03.02.2026 08:00;y\n2;B;04.02.2026 08:00;y\n"
    log = table(tmp_path, text).log
    assert log.cases.loc["1", "days"] == pytest.approx(20.04, abs=0.01)
    assert log.words.dimensions == ("team",)


def test_american_dates_are_recognised_and_unclear_ones_reported(tmp_path):
    text = "case,activity,time\n1,A,01/02/2026\n1,B,{}\n2,A,01/02/2026\n2,B,01/03/2026\n"
    clear = table(tmp_path, text.format("01/20/2026"))
    assert clear.log.cases.loc["1", "days"] == 18 and not any("day/month" in w for w in clear.warnings)
    unclear = table(tmp_path, text.format("01/05/2026"))
    assert any("day/month" in w for w in unclear.warnings)


def test_incomplete_rows_are_left_out_and_reported(tmp_path):
    got = table(tmp_path, SMALL + "3,,2026-01-01,x\n")
    assert len(got.log.cases) == 2 and any(w.startswith("1 rows") for w in got.warnings)


def test_every_attribute_is_used_or_explained(tmp_path):
    rows = ["case,activity,time,site,amount,ref,who,country"]
    for n in range(100):
        rows += [f"{n},{a},2026-01-0{d},s{n % 3},{n * 7.5},R{n}x,p{d},DE" for d, a in ((1, "A"), (2, "B"))]
    got = table(tmp_path, "\n".join(rows))
    assert got.log.words.dimensions == ("site", "amount")
    assert got.log.cases["amount"].nunique() == 3
    assert set(got.not_used) == {"ref", "who", "country"}


@pytest.mark.parametrize("name", ["copy", "model_x", "json", "Größe (cm)", "2nd", "rate", "class"])
def test_any_column_name_works_for_the_agents(tmp_path, name):
    log = table(tmp_path, SMALL.replace("team", name)).log
    toolbox = Toolbox(log, None)
    state = asyncio.run(Autopilot(LogOnly(log), RulesModel(log.words), EventLog("r")).start())
    assert len(toolbox.words.dimensions) == 1 and state["outcome"] == "no_single_cause"


def test_a_log_without_attributes_still_has_a_map(tmp_path):
    got = table(tmp_path, "case,activity,time\n1,A,2026-01-01\n1,B,2026-01-02\n")
    assert Toolbox(got.log, None).get_process_map()["data"]["flows"] and got.warnings
    with pytest.raises(ValueError, match="no attribute"):
        LogOnly(got.log)


# Files that must be refused


@pytest.mark.parametrize(
    ("name", "content", "why"),
    [
        ("log.exe", b"x", "not supported"),
        ("log.csv", b"", "empty"),
        ("log.xes", b"<log", "could not be read"),
        ("log.json", b'{"a": 1}', "OCEL 2.0, or a list"),
        ("log.sqlite", b"hello", "not an SQLite"),
        ("log.xes", b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]><log/>', "DOCTYPE"),
        ("log.xml", '<!DOCTYPE x [<!ENTITY a "b">]><log/>'.encode("utf-16"), "UTF-8"),
        ("log.csv", b"case,activity,time\n1,A,yesterday\n1,B,soon\n", "More than half"),
    ],
)
def test_bad_files_get_an_explanation(tmp_path, name, content, why):
    path = tmp_path / "upload"
    path.write_bytes(content)
    with pytest.raises(CannotRead, match=why):
        import_log(path, name)


def test_size_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "MAX_BYTES", 1000)
    with pytest.raises(CannotRead, match="larger"):
        import_log(XES, "claims.xes")
    path = tmp_path / "bomb"
    path.write_bytes(gzip.compress(b" " * 100_000))
    with pytest.raises(CannotRead, match="unpacked"):
        import_log(path, "bomb.xes.gz")


# BPMN


def test_cases_are_checked_against_the_model():
    log = import_log(XES, "claims.xes", model=MODEL).log
    raw = pd.read_csv(CSV).groupby("claim")["step"].agg(list)
    expected = raw.map(lambda s: "Assess claim" not in s or s.count("Check documents") > 1)
    assert log.cases["off_model"].to_dict() == expected.to_dict()
    assert log.describe()["model"]["steps_only_in_the_log"] == []


def model_file(tmp_path, *paths):
    graph, nodes = BPMN(), {"(": BPMN.StartEvent(name="("), ")": BPMN.EndEvent(name=")")}
    kinds = {"x": BPMN.ExclusiveGateway, "+": BPMN.ParallelGateway}
    for source, target in {pair for path in paths for pair in zip(path.split(), path.split()[1:])}:
        for name in (source, target):
            way = BPMN.Gateway.Direction
            if name not in nodes:
                kind = kinds.get(name[0])
                direction = way.DIVERGING if name.endswith("s") else way.CONVERGING
                nodes[name] = kind(name=name, gateway_direction=direction) if kind else BPMN.Task(name=name)
        graph.add_flow(BPMN.SequenceFlow(nodes[source], nodes[target]))
    path = tmp_path / "model.bpmn"
    pm4py.write_bpmn(graph, str(path))
    return path


@pytest.mark.parametrize(
    ("paths", "good", "bad"),
    [
        (["( A +s B +j D )", "+s C +j"], ["ABCD", "ACBD"], ["ABD", "ABC", "BACD", "ABCDD"]),
        (["( A xj B xs C )", "xs R xj"], ["ABC", "ABRBC", "ABRBRBC"], ["AC", "ABRC", "AB"]),
        (["( A xs B xj D )", "xs C xj"], ["ABD", "ACD"], ["AD", "ABCD", "ABDX"]),
    ],
    ids=["parallel", "loop", "choice"],
)
def test_parallel_steps_loops_and_choices(tmp_path, paths, good, bad):
    rows = ["case,activity,time"]
    rows += [f"{p},{a},2026-01-{d:02}" for p in good + bad for d, a in enumerate(p, 1)]
    log = table(tmp_path, "\n".join(rows), model=model_file(tmp_path, *paths)).log
    assert set(log.cases.index[log.cases["off_model"]]) == set(bad)


def test_a_model_of_another_process_is_refused(tmp_path):
    with pytest.raises(CannotRead, match="No task name"):
        table(tmp_path, SMALL, model=model_file(tmp_path, "( X Y )"))


def test_a_broken_model_is_refused(tmp_path):
    path = tmp_path / "m.bpmn"
    path.write_text("<nothing/>")
    with pytest.raises(CannotRead, match="BPMN"):
        table(tmp_path, SMALL, model=path)


# Agents on uploaded logs


def test_agents_explain_an_uploaded_log_and_change_nothing():
    log = import_log(XES, "claims.xes", model=MODEL).log
    events = EventLog("run")
    state = asyncio.run(Autopilot(LogOnly(log), RulesModel(log.words), events).start())
    assert state["outcome"] == "explained" and state["proposal"] is None
    assert state["finding"]["problem"] == "off_model"
    assert state["finding"]["cause"] == {"product": "Travel", "channel": "app"}
    used = {e.payload.get("tool") for e in events.events}
    assert "get_policy" not in used and not {"designed", "applied"} & {e.type for e in events.events}


def test_agents_on_an_uploaded_purchase_log(tmp_path, order_log):
    path = tmp_path / "log.json"
    pm4py.write_ocel2_json(order_log, str(path))
    log = import_log(path, "log.json").log
    state = asyncio.run(Autopilot(LogOnly(log), RulesModel(log.words), EventLog("run")).start())
    assert state["outcome"] == "explained"
    assert state["finding"]["cause"] == {"supplier": "Nordwind Metall", "priority": "rush"}
