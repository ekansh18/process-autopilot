import asyncio

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from autopilot.agents.llm import ModelUnavailable, OpenRouterModel, QuotaReached
from autopilot.settings import Settings

FREE = "some-lab/some-model:free"


def settings(**values):
    return Settings(_env_file=None, **values)


@pytest.fixture(autouse=True)
def no_real_settings(monkeypatch):
    for name in ("OPENROUTER_API_KEY", "AUTOPILOT_MODEL"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("model", ["some-lab/some-model", "openrouter/free", "x:free/paid", ":free"])
def test_paid_or_unclear_models_are_refused(model):
    with pytest.raises(ValidationError, match=":free"):
        settings(autopilot_model=model)


def test_status_never_shows_the_key():
    s = settings(openrouter_api_key="sk-secret-value", autopilot_model=FREE)
    assert s.status() == {"key": "set", "model": FREE}
    assert "secret" not in repr(s) + str(s.status())
    assert settings().status() == {"key": "missing", "model": "missing"}


def test_a_bad_setting_does_not_print_the_key():
    with pytest.raises(ValidationError) as error:
        settings(openrouter_api_key="sk-secret-value", autopilot_model="paid/model")
    assert "secret" not in str(error.value)


@pytest.mark.parametrize("values", [{}, {"openrouter_api_key": "k"}, {"autopilot_model": FREE}])
def test_missing_settings_are_named(values):
    with pytest.raises(ModelUnavailable, match="OPENROUTER_API_KEY|AUTOPILOT_MODEL"):
        OpenRouterModel(settings(**values))


class ApiError(Exception):
    def __init__(self, status_code, body=""):
        super().__init__(body or f"error {status_code}")
        self.status_code, self.body = status_code, body


class FakeClient:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def bind_tools(self, tools, **kwargs):
        self.calls.append(kwargs)
        return self

    async def ainvoke(self, messages):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def ask(client, **kwargs):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    model = OpenRouterModel(
        settings(openrouter_api_key="k", autopilot_model=FREE), client=client, sleep=sleep
    )
    return asyncio.run(model.ask([HumanMessage("hi")], [], **kwargs)), waits


def test_short_limits_and_server_errors_are_retried():
    client = FakeClient(ApiError(429, "slow down"), ApiError(502), AIMessage("ok"))
    answer, waits = ask(client)
    assert answer.content == "ok"
    assert len(waits) == 2


def test_daily_limit_stops_at_once():
    client = FakeClient(ApiError(429, "Rate limit exceeded: free-models-per-day"))
    with pytest.raises(QuotaReached):
        ask(client)
    assert client.outcomes == []


def test_gives_up_after_repeated_errors():
    with pytest.raises(ModelUnavailable):
        ask(FakeClient(*[ApiError(503)] * 10))


@pytest.mark.parametrize("status", [401, 402, 404])
def test_errors_that_retrying_cannot_fix_fail_at_once(status):
    client = FakeClient(ApiError(status), AIMessage("never"))
    with pytest.raises(ModelUnavailable, match=str(status)):
        ask(client)
    assert len(client.outcomes) == 1


def test_a_tool_can_be_required():
    client = FakeClient(AIMessage("ok"))
    ask(client, must_use="submit")
    assert client.calls[0]["tool_choice"] == "submit"
