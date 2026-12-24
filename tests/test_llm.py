import asyncio
import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import ValidationError

from autopilot.agents.llm import ChatModel, ModelUnavailable, QuotaReached, list_models
from autopilot.settings import Settings

URL = "https://chat.kiconnect.nrw/api/v1"
READY = {"autopilot_api_key": "sk-secret-value", "autopilot_base_url": URL, "autopilot_model": "M 1"}
TOOL = {"type": "function", "function": {"name": "submit", "parameters": {"type": "object"}}}


def settings(**values):
    return Settings(_env_file=None, **values)


@pytest.fixture(autouse=True)
def no_real_settings(monkeypatch):
    for name in ("API_KEY", "BASE_URL", "MODEL", "ALLOW_OTHER_SERVICES"):
        name = f"AUTOPILOT_{name}"
        monkeypatch.delenv(name, raising=False)


# Where the key may go


@pytest.mark.parametrize("url", [URL, URL + "/", URL + "/chat/completions", f"  {URL} "])
def test_kiconnect_address_is_accepted_and_tidied(url):
    assert settings(**READY | {"autopilot_base_url": url}).autopilot_base_url == URL


@pytest.mark.parametrize(
    "url",
    [
        "https://api.openai.com/v1",
        "http://chat.kiconnect.nrw/api/v1",
        "https://chat.kiconnect.nrw.evil.com/api/v1",
        "https://chat.kiconnect.nrw@evil.com/api/v1",
        "https://chat.kiconnect.nrw/app/api-docs/#tag/chat/POST/v1/chat/completions",
    ],
)
def test_the_key_can_go_nowhere_else(url):
    with pytest.raises(ValidationError, match="chat.kiconnect.nrw/api/v1") as error:
        settings(**READY | {"autopilot_base_url": url})
    assert "secret" not in str(error.value)


def test_openrouter_is_limited_to_free_models():
    openrouter = READY | {"autopilot_base_url": "https://openrouter.ai/api/v1"}
    with pytest.raises(ValidationError, match=":free"):
        settings(**openrouter)
    assert settings(**openrouter | {"autopilot_model": "lab/model:free"})


OTHER = READY | {"autopilot_allow_other_services": "yes"}


@pytest.mark.parametrize(
    "url", ["https://api.openai.com/v1", "http://localhost:11434/v1", "https://openrouter.ai/api/v1"]
)
def test_another_service_can_be_allowed(url):
    assert settings(**OTHER | {"autopilot_base_url": url}).autopilot_base_url == url


@pytest.mark.parametrize(
    "url",
    ["http://api.openai.com/v1", "https://me:pw@api.openai.com/v1", "https://x.com/v1?key=1", "ftp://x", "x", "https://"],
)
def test_an_unsafe_address_is_refused_even_then(url):
    with pytest.raises(ValidationError, match="plain https"):
        settings(**OTHER | {"autopilot_base_url": url})


def test_a_model_that_refuses_a_temperature_is_asked_without_one():
    bodies = []

    def service(request):
        bodies.append(json.loads(request.content))
        if "temperature" in bodies[-1]:
            return httpx.Response(400, json={"error": "Unsupported value: 'temperature'"})
        return reply("hello")

    model = ChatModel(settings(**READY), httpx.MockTransport(service))
    for _ in range(2):
        assert asyncio.run(model.ask([HumanMessage("hi")], [])).content == "hello"
    assert ["temperature" in b for b in bodies] == [True, False, False]


def test_status_never_shows_the_key():
    s = settings(**READY)
    assert s.status() == {"key": "set", "address": URL, "model": "M 1"}
    assert "secret" not in repr(s) + str(s.status()) + str(ChatModel(s).__dict__)
    assert settings().status() == {"key": "missing", "address": "missing", "model": "missing"}


@pytest.mark.parametrize("name", READY)
def test_missing_settings_are_named(name):
    with pytest.raises(ModelUnavailable, match=name.upper()):
        ChatModel(settings(**{k: v for k, v in READY.items() if k != name}))


# Talking to the service


def reply(content="", calls=()):
    tool_calls = [
        {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": a}}
        for i, (n, a) in enumerate(calls)
    ]
    message = {"role": "assistant", "content": content or None, "tool_calls": tool_calls or None}
    return httpx.Response(200, json={"choices": [{"message": message}]})


def failure(status, text="", headers=None):
    return httpx.Response(status, json={"error": {"message": text}}, headers=headers)


class Service:
    def __init__(self, *outcomes):
        self.outcomes, self.requests, self.waits = list(outcomes), [], []

    def __call__(self, request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def ask(self, messages=None, tools=(), **kwargs):
        async def sleep(seconds):
            self.waits.append(seconds)

        model = ChatModel(settings(**READY), transport=httpx.MockTransport(self), sleep=sleep)
        return asyncio.run(model.ask(messages or [HumanMessage("hi")], list(tools), **kwargs))

    def body(self, number=0):
        return json.loads(self.requests[number].content)


def test_request_and_tool_call_round_trip():
    service = Service(reply(calls=[("submit", '{"a": 1}')]))
    history = [
        SystemMessage("rules"),
        HumanMessage("go"),
        AIMessage("", tool_calls=[{"name": "look", "args": {"b": 2}, "id": "x"}]),
        ToolMessage("seen", tool_call_id="x"),
    ]
    answer = service.ask(history, [TOOL])
    assert answer.tool_calls[0]["name"] == "submit" and answer.tool_calls[0]["args"] == {"a": 1}
    request, body = service.requests[0], service.body()
    assert str(request.url) == URL + "/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-secret-value"
    assert body["model"] == "M 1" and body["tools"] == [TOOL] and "tool_choice" not in body
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "tool"]
    assert json.loads(body["messages"][2]["tool_calls"][0]["function"]["arguments"]) == {"b": 2}


def test_a_tool_can_be_required():
    service = Service(reply("a"), reply("b"))
    service.ask(tools=[TOOL], must_use="submit")
    service.ask(tools=[TOOL], must_use="any")
    assert service.body(0)["tool_choice"] == {"type": "function", "function": {"name": "submit"}}
    assert service.body(1)["tool_choice"] == "required"


@pytest.mark.parametrize("arguments", ["{broken", "[1]", None])
def test_unreadable_tool_arguments_reach_the_loop_as_a_mistake(arguments):
    answer = Service(reply(calls=[("submit", arguments)])).ask()
    assert answer.tool_calls[0]["name"] == "submit"
    assert "unreadable_arguments" in answer.tool_calls[0]["args"]


def test_short_limits_server_errors_and_timeouts_are_retried():
    service = Service(
        failure(429, headers={"retry-after": "7"}), failure(502), httpx.ReadTimeout("slow"),
        reply("ok"),
    )  # fmt: skip
    assert service.ask().content == "ok"
    assert len(service.waits) == 3 and service.waits[0] == 7


def test_a_limit_that_does_not_pass_stops_the_run():
    with pytest.raises(QuotaReached):
        Service(*[failure(429, "limit")] * 9).ask()


def test_a_daily_limit_stops_at_once():
    service = Service(failure(429, "free-models-per-day"))
    with pytest.raises(QuotaReached):
        service.ask()


def test_a_long_requested_wait_stops_at_once():
    service = Service(failure(429, headers={"retry-after": "3600"}))
    with pytest.raises(QuotaReached):
        service.ask()


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_errors_that_retrying_cannot_fix_fail_at_once_without_the_key(status):
    service = Service(failure(status, "bad sk-secret-value"))
    with pytest.raises(ModelUnavailable, match=str(status)) as error:
        service.ask()
    assert "secret" not in str(error.value) and len(service.requests) == 1


def test_redirects_are_not_followed_with_the_key():
    service = Service(httpx.Response(302, headers={"location": "https://evil.com"}))
    with pytest.raises(ModelUnavailable):
        service.ask()
    assert len(service.requests) == 1


def test_an_answer_that_is_not_a_completion():
    with pytest.raises(ModelUnavailable, match="unexpected"):
        Service(httpx.Response(200, text="<html>")).ask()


def test_listing_models_works_before_one_is_chosen():
    service = Service(httpx.Response(200, json={"data": [{"id": "B"}, {"id": "A"}]}))
    chosen = settings(**{k: v for k, v in READY.items() if k != "autopilot_model"})
    models = asyncio.run(list_models(chosen, transport=httpx.MockTransport(service)))
    assert models == ["A", "B"]
    assert str(service.requests[0].url) == URL + "/models"
