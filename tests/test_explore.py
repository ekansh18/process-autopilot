"""Exploring a log over HTTP, on the claims example. Its planted problem: travel claims sent
through the app often skip the assessment."""

import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from autopilot.agents.llm import ModelUnavailable
from autopilot.api.app import create_app
from autopilot.api.report import _safe
from autopilot.api.workspaces import CLAIMS, CLAIMS_MODEL, MAX_CHECKS

SKIPPED = {"kind": "skipped", "step": "Pay out", "needs": "Assess claim"}
PLANTED = {"product": "Travel", "channel": "app"}
LOG = "/api/logs/claims"


def no_model():
    raise ModelUnavailable("No key.")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, no_model)) as client:
        yield client


def get(client, path, status=200, **params):
    if "where" in params:
        params["where"] = json.dumps(params["where"])
    response = client.get(f"{LOG}/{path}", params=params)
    assert response.status_code == status, response.text
    return response if path.endswith((".csv", ".md")) else response.json()


def add(client, check=SKIPPED):
    response = client.post(f"{LOG}/checks", json={"check": check})
    assert response.status_code == 201, response.text
    return response.json()["problem"]


def test_an_analyst_finds_the_planted_cause_and_takes_it_away(client):
    preview = client.post(f"{LOG}/checks/preview", json={"check": SKIPPED}).json()
    problem = add(client)
    listed = {p["problem"]: p for p in client.get(LOG).json()["problems"]}[problem]
    assert listed["orders"] == preview["orders"] > 30 and listed["check"] == SKIPPED
    assert listed["title"] == "“Pay out” without “Assess claim” before it"

    found = get(client, "standout", problem=problem)["found"]
    assert [f["group"] for f in found] == [PLANTED]
    facts = get(client, "group", problem=problem, where=PLANTED)
    assert facts["violations"] == found[0]["violations"]
    page = get(client, "cases", problem=problem, where=PLANTED)
    assert page["total"] == facts["violations"]
    assert all(problem in row["problems"] for row in page["rows"])
    timeline = get(client, "case", case=page["rows"][0]["case"])
    assert "Assess claim" not in [e["activity"] for e in timeline["events"]]

    text = get(client, "report.md", problem=problem, where=PLANTED).text
    assert f"{facts['violations']:,} of {facts['orders']:,} cases are affected" in text
    assert "product: Travel, channel: app" in text and "made up" in text
    rows = list(csv.DictReader(io.StringIO(get(client, "cases.csv", problem=problem, where=PLANTED).text.lstrip("\ufeff"))))
    assert len(rows) == facts["violations"] and rows[0]["product"] == "Travel"


def test_filters_agree_with_the_comparison(client):
    for group in get(client, "compare", problem="slow_case", by="product")["groups"]:
        where = {"product": group["product"]}
        assert get(client, "cases", where=where)["total"] == group["orders"]
        assert get(client, "cases", problem="slow_case", where=where)["total"] == group["violations"]
        assert get(client, "map", where=where)["orders"] == group["orders"]


def test_pages_cover_every_case_and_step_once(client):
    first = get(client, "cases")
    seen = [r["case"] for n in range(first["pages"]) for r in get(client, "cases", page=n)["rows"]]
    assert len(seen) == len(set(seen)) == first["total"] == 1200
    assert get(client, "cases", page=999)["rows"] == []
    assert get(client, "steps")["total"] == client.get(LOG).json()["description"]["events"]


def test_checks_can_be_removed_and_are_limited(client):
    problem = add(client)
    assert client.post(f"{LOG}/checks", json={"check": SKIPPED}).status_code == 422
    for number in range(1, MAX_CHECKS):
        add(client, {"kind": "slow", "start": "Register claim", "end": "Close claim", "days": number})
    more = client.post(f"{LOG}/checks", json={"check": {"kind": "missing", "step": "Pay out"}})
    assert more.status_code == 422 and "at most" in more.json()["detail"]
    assert client.delete(f"{LOG}/checks/{problem}").status_code == 200
    assert client.delete(f"{LOG}/checks/{problem}").status_code == 404
    assert client.delete(f"{LOG}/checks/slow_case").status_code == 404, "Not one of their own."
    get(client, "cases", 422, problem=problem)
    client.delete(LOG)  # start the example again
    assert len(client.get(LOG).json()["problems"]) == 3


def test_attributes_to_compare_can_be_chosen(client):
    assert client.put(f"{LOG}/attributes", json={"compare_by": ["region"]}).status_code == 200
    assert client.get(LOG).json()["description"]["dimensions"].keys() == {"region"}
    get(client, "compare", 422, problem="slow_case", by="product")
    assert client.put(f"{LOG}/attributes", json={"compare_by": ["size"]}).status_code == 422
    assert set(client.get(LOG).json()["comparable"]) == {"product", "channel", "region"}


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("standout", {"problem": "x"}),
        ("group", {"problem": "slow_case", "where": {"planet": "Mars"}}),
        ("compare", {"problem": "slow_case", "by": "x"}),
        ("case", {"case": "C-9999"}),
        ("cases", {"page": -1}),
        ("report.md", {"problem": "x"}),
        ("cases.csv", {"problem": "slow_case", "where": {"product": "Boat"}}),
    ],
)
def test_wrong_questions_are_explained(client, path, params):
    get(client, path, 422, **params)


def test_agents_get_only_the_chosen_problem(client):
    problem = add(client)
    body = {"source": "claims", "engine": "rules", "problem": problem}
    run_id = client.post("/api/runs", json=body).json()["id"]
    events = client.get(f"/api/runs/{run_id}/events").text  # returns when the run is over
    run = client.get(f"/api/runs/{run_id}").json()
    finding = next(e["payload"]["finding"] for e in run["events"] if e["type"] == "finding")
    assert events and run["problem"] == problem and finding["cause"] == PLANTED
    assert [p["problem"] for p in run["events"][0]["payload"]["problems"]] == [problem]
    assert client.post("/api/runs", json={**body, "problem": "x"}).status_code == 422


def test_purchasing_examples_keep_their_problems_and_their_secret(client):
    everything = client.get("/api/logs").text + client.get("/api/logs/s01").text
    assert "strength" not in everything and "fault" not in everything
    assert client.get("/api/logs/h01").status_code == 404
    check = {"check": {"kind": "missing", "step": "Pay Invoice"}}
    assert client.post("/api/logs/s01/checks", json=check).status_code == 422
    row = client.get("/api/logs/s01/cases", params={"problem": "paid_before_receipt"}).json()["rows"][0]
    assert row["amount"] > 0 and row["attributes"]["supplier"]


def test_an_example_can_be_downloaded_and_uploaded_again(client):
    file = client.get("/api/logs/s04/download")
    again = client.post("/api/logs", files={"file": ("p.json", file.content)}).json()
    example = client.get("/api/logs/s04").json()
    assert [p["orders"] for p in again["problems"]] == [p["orders"] for p in example["problems"]]
    assert client.get(f"/api/logs/{again['id']}/download").status_code == 404


def test_other_websites_can_not_read_a_log(client):
    assert client.get(LOG, headers={"Host": "evil.example"}).status_code == 400
    assert client.post(f"{LOG}/checks", headers={"Origin": "https://evil.example"}).status_code == 403


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@A1", "\t=1"])
def test_a_spreadsheet_never_runs_text_from_a_log(text):
    assert _safe(text) == f"'{text}" and _safe("a=1") == "a=1"


def test_from_an_upload_to_a_report(client):
    """The main path of the page, with a person's own file and model."""
    with CLAIMS.open("rb") as log, CLAIMS_MODEL.open("rb") as model:
        files = {"file": ("mine.csv", log), "model": ("mine.bpmn", model)}
        columns = {"case": "claim", "activity": "step", "time": "finished"}
        log_id = client.post("/api/logs", files=files, data=columns).json()["id"]
    mine = f"/api/logs/{log_id}"
    problem = client.post(f"{mine}/checks", json={"check": SKIPPED}).json()["problem"]
    found = client.get(f"{mine}/standout", params={"problem": problem}).json()["found"]
    assert [f["group"] for f in found] == [PLANTED]
    ask = {"problem": problem, "where": json.dumps(PLANTED)}
    report = client.get(f"{mine}/report.md", params=ask).text
    assert "product: Travel, channel: app" in report and "mine.csv" in report
    assert "made up" not in report  # only the examples are
    rows = list(csv.DictReader(io.StringIO(client.get(f"{mine}/cases.csv", params=ask).text)))
    assert len(rows) == found[0]["violations"]
