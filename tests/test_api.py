import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autopilot.agents.llm import ModelUnavailable
from autopilot.agents.rules import RulesModel
from autopilot.api import runs as runs_module
from autopilot.api import workspaces as workspaces_module
from autopilot.api.app import create_app

EXAMPLES = Path(__file__).parents[1] / "examples"


def no_model():
    raise ModelUnavailable("Add AUTOPILOT_API_KEY to .env first.")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, no_model)) as client:
        yield client


def start(client, source="s01", engine="rules"):
    response = client.post("/api/runs", json={"source": source, "engine": engine})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def wait(client, run_id, status):
    for _ in range(600):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] != "running":
            assert run["status"] == status, run["events"][-1]
            return run
        time.sleep(0.05)
    raise AssertionError("The run did not stop.")


def upload(client, name="claims.xes", model=None, **fields):
    files = {"file": (name, (EXAMPLES / name).read_bytes())}
    if model:
        files["model"] = (model, (EXAMPLES / model).read_bytes())
    return client.post("/api/logs", files=files, data=fields)


def uploads(client):
    return [log["id"] for log in client.get("/api/logs").json() if log["kind"] == "upload"]


def decide(client, run, approved, change_id=None, comment=""):
    change_id = change_id or run["events"][-1]["payload"]["change_id"]
    body = {"change_id": change_id, "approved": approved, "comment": comment}
    return client.post(f"/api/runs/{run['id']}/decision", json=body)


# Runs


def test_start_reject_approve_and_verify(client):
    run = wait(client, start(client), "waiting")
    assert client.get("/api/runs").json()[0]["status"] == "waiting"
    assert decide(client, run, True, change_id="wrong").status_code == 409
    assert decide(client, run, False, comment="Try again").status_code == 202
    run = wait(client, run["id"], "waiting")
    assert decide(client, run, True).status_code == 202
    run = wait(client, run["id"], "finished")
    assert run["outcome"] == "applied"
    verified = next(e["payload"] for e in run["events"] if e["type"] == "verified")
    before, after = verified["this_period"], verified["next_period"]
    assert after["paid_before_receipt"] < 0.3 * before["paid_before_receipt"]
    assert decide(client, run, True, change_id="any").status_code == 409


def test_two_clicks_decide_once(client):
    run = wait(client, start(client), "waiting")
    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda _: decide(client, run, True).status_code, range(2)))
    assert sorted(answers) == [202, 409]
    run = wait(client, run["id"], "finished")
    assert [e["type"] for e in run["events"]].count("applied") == 1


def test_a_waiting_run_survives_a_restart(tmp_path):
    with TestClient(create_app(tmp_path, no_model)) as client:
        run = wait(client, start(client), "waiting")
    with TestClient(create_app(tmp_path, no_model)) as client:
        assert client.get(f"/api/runs/{run['id']}").json() == run
        assert decide(client, run, True).status_code == 202
        assert wait(client, run["id"], "finished")["outcome"] == "applied"


def test_a_run_cut_off_by_a_restart_is_marked(tmp_path):
    with TestClient(create_app(tmp_path, no_model)) as client:
        run = wait(client, start(client), "waiting")
    path = tmp_path / f"{run['id']}.jsonl"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:3]))
    (tmp_path / "s02-ai-broken.jsonl").write_text("{")
    with TestClient(create_app(tmp_path, no_model)) as client:
        assert [r["status"] for r in client.get("/api/runs").json()] == ["interrupted"]


def test_events_stream_and_continue_after_a_lost_connection(client):
    run_id = start(client, "s04")  # nothing to fix, so it ends without a decision
    url = f"/api/runs/{run_id}/events"

    def stream(**headers):
        lines = client.get(url, headers=headers).text.splitlines()
        return [json.loads(line[6:]) for line in lines if line.startswith("data: {\"run")]

    everything = stream()
    assert everything == client.get(f"/api/runs/{run_id}").json()["events"]
    assert everything[-1]["type"] == "ended"
    assert stream(**{"Last-Event-ID": "5"}) == everything[5:]


def test_the_stream_shows_a_decision_made_while_watching(tmp_path):
    async def watch():
        app = create_app(tmp_path, no_model)
        async with app.router.lifespan_context(app):
            runs = app.state.runs
            run, seen = runs.start("s01", "rules"), []
            async with asyncio.timeout(60):
                async for event in runs.follow(run.id):
                    seen.append(event.type)
                    if event.type == "approval_requested":  # at once, while it is still pausing
                        await runs.decide(run.id, event.payload["change_id"], True, "")
            return seen

    seen = asyncio.run(watch())
    assert seen[-4:] == ["decided", "applied", "verified", "ended"]


def test_without_a_key_nothing_is_started(client):
    response = client.post("/api/runs", json={"source": "s01", "engine": "ai"})
    assert response.status_code == 503 and "AUTOPILOT_API_KEY" in response.json()["detail"]
    assert client.get("/api/runs").json() == []


@pytest.mark.parametrize(
    ("error", "shown"),
    [(ModelUnavailable("Limit reached"), "Limit reached"), (RuntimeError("secret detail"), "Something")],
)
def test_a_failing_model_ends_the_run_with_a_reason(tmp_path, error, shown):
    class Broken(RulesModel):
        async def ask(self, *args, **kwargs):
            raise error

    with TestClient(create_app(tmp_path, Broken)) as client:
        run = wait(client, start(client, engine="ai"), "failed")
        assert run["events"][-1]["payload"]["reason"].startswith(shown)


def test_only_a_few_runs_at_once(client, monkeypatch):
    monkeypatch.setattr(runs_module, "MAX_ACTIVE", 0)
    response = client.post("/api/runs", json={"source": "s01", "engine": "rules"})
    assert response.status_code == 429


# Scenarios


def test_held_back_scenarios_can_not_be_run(client):
    assert {s["id"][0] for s in client.get("/api/scenarios").json()} == {"s"}
    response = client.post("/api/runs", json={"source": "h01", "engine": "rules"})
    assert response.status_code == 404


def test_the_right_answer_is_not_in_the_list_or_the_run(client):
    assert set(client.get("/api/scenarios").json()[0]) == {"id", "level"}
    answer = client.get("/api/scenarios/s01/answer").json()
    assert answer["cause"] == {"supplier": "Nordwind Metall", "priority": "rush"}


# Uploaded logs


def test_upload_and_investigate(client, tmp_path):
    log = upload(client, model="claims.bpmn").json()
    assert log["description"]["orders"] == 1200 and log["can_investigate"]
    assert {p["problem"] for p in log["problems"]} == {"off_model", "repeated_step", "slow_case"}
    run = wait(client, start(client, log["id"]), "finished")
    assert run["outcome"] == "explained"
    assert not list(tmp_path.glob("*.jsonl")), "Uploaded data must not be written to disk."
    assert client.delete(f"/api/logs/{log['id']}").status_code == 204
    assert uploads(client) == client.get("/api/runs").json() == []


def test_the_page_can_ask_which_columns_to_use(client):
    asked = upload(client, "claims.csv")
    assert asked.status_code == 422 and "finished" in asked.json()["columns"]
    ready = upload(client, "claims.csv", case="claim", activity="step", time="finished")
    assert ready.status_code == 201


def test_bad_uploads_are_explained(client):
    response = client.post("/api/logs", files={"file": ("../../x.exe", b"x")})
    assert response.status_code == 422 and "not supported" in response.json()["detail"]
    assert upload(client, model="claims.csv").status_code == 422


def test_old_uploads_make_room(client, monkeypatch):
    monkeypatch.setattr(workspaces_module, "MAX_UPLOADS", 1)
    first, second = upload(client).json(), upload(client).json()
    assert uploads(client) == [second["id"]] != [first["id"]]
    assert client.get(f"/api/logs/{first['id']}").status_code == 404


# Other websites


def test_other_websites_can_not_use_it(client):
    body = {"source": "s01", "engine": "rules"}
    foreign = {"Origin": "https://evil.example"}
    assert client.post("/api/runs", json=body, headers=foreign).status_code == 403
    assert client.get("/api/runs", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/logs", headers={"Content-Length": "999999999"}).status_code == 413
    local = {"Origin": "http://localhost:5173"}
    assert client.post("/api/runs", json=body, headers=local).status_code == 201


def test_status_never_contains_the_key(client, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_API_KEY", "sk-secret-value")
    monkeypatch.setenv("AUTOPILOT_MODEL", "some-model:free")
    monkeypatch.setenv("AUTOPILOT_BASE_URL", "https://openrouter.ai/api/v1")
    assert client.get("/api/status").json()["service"] == "openrouter.ai"
    monkeypatch.setenv("AUTOPILOT_BASE_URL", "https://somewhere.example/v1")
    monkeypatch.setenv("AUTOPILOT_ALLOW_OTHER_SERVICES", "no")
    response = client.get("/api/status")
    assert response.json()["ai"] is False and "ALLOW_OTHER" in response.json()["reason"]
    assert response.json()["service"] is None
    assert "secret" not in response.text
