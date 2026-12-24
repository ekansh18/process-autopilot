"""One way to call a language model behind any OpenAI-style chat completions address."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

import httpx
from langchain_core.messages import AIMessage, BaseMessage, convert_to_openai_messages

from autopilot.settings import Settings

RETRY_WAITS = (5, 15, 30)  # seconds; each retry is another request
LONGEST_WAIT = 60
TIMEOUT = 300  # some models think for minutes before they answer


class ModelUnavailable(RuntimeError):
    """The model can't be used right now."""


class QuotaReached(ModelUnavailable):
    """The usage limit is reached. Finished work is saved; continue later."""


class Model(Protocol):
    name: str

    async def ask(
        self, messages: Sequence[BaseMessage], tools: Sequence[dict], must_use: str | None = None
    ) -> AIMessage:
        """One answer. `tools` are OpenAI-style definitions. `must_use` names a tool the model
        has to call, or "any"."""
        ...


class ChatModel:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        _require(settings, "autopilot_api_key", "autopilot_base_url", "autopilot_model")
        self.name = settings.autopilot_model
        self._settings, self._transport, self._sleep = settings, transport, sleep
        self._options = {"temperature": 0}

    async def ask(self, messages, tools, must_use=None) -> AIMessage:
        body = {
            "model": self.name,
            "messages": convert_to_openai_messages(list(messages)),
            **self._options,
        }
        if tools:
            body["tools"] = list(tools)
        if must_use == "any":
            body["tool_choice"] = "required"
        elif must_use:
            body["tool_choice"] = {"type": "function", "function": {"name": must_use}}

        async with _connect(self._settings, self._transport) as client:
            for wait in (*RETRY_WAITS, None):
                try:
                    response = await client.post("chat/completions", json=body)
                except httpx.TransportError as error:
                    if wait is None:
                        raise ModelUnavailable(f"No answer: {type(error).__name__}") from error
                    await self._sleep(wait)
                    continue
                if response.status_code == 400 and "temperature" in response.text and self._options:
                    self._options = {}  # some models only accept their own default
                    return await self.ask(messages, tools, must_use)
                if response.is_success:
                    return _read(response)
                asked = _seconds(response.headers.get("retry-after"))
                if response.status_code == 429:
                    limited = wait is None or "per-day" in response.text
                    if limited or (asked or 0) > LONGEST_WAIT:
                        raise QuotaReached(self._explain(response))
                elif response.status_code < 500 or wait is None:
                    raise ModelUnavailable(self._explain(response))
                await self._sleep(asked or wait)
        raise AssertionError("unreachable")

    def _explain(self, response: httpx.Response) -> str:
        return _explain(response, self._settings)


async def list_models(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> list[str]:
    """The model names this key may use."""
    _require(settings, "autopilot_api_key", "autopilot_base_url")
    async with _connect(settings, transport) as client:
        try:
            response = await client.get("models")
        except httpx.TransportError as error:
            raise ModelUnavailable(f"No answer: {type(error).__name__}") from error
    if not response.is_success:
        raise ModelUnavailable(_explain(response, settings))
    return sorted(m["id"] for m in response.json()["data"])


def _require(settings: Settings, *names: str) -> None:
    if missing := settings.missing(*names):
        raise ModelUnavailable(f"Add {', '.join(missing)} to .env first.")


def _connect(settings: Settings, transport) -> httpx.AsyncClient:
    # Redirects stay off (the default), so the key can't be passed on to another address.
    return httpx.AsyncClient(
        base_url=settings.autopilot_base_url,
        headers={"Authorization": f"Bearer {settings.autopilot_api_key.get_secret_value()}"},
        timeout=TIMEOUT,
        transport=transport,
    )


def _explain(response: httpx.Response, settings: Settings) -> str:
    text = response.text[:300].replace(settings.autopilot_api_key.get_secret_value(), "[key]")
    return f"The model service answered {response.status_code}: {text}"


def _read(response: httpx.Response) -> AIMessage:
    try:
        message = response.json()["choices"][0]["message"]
        calls = [
            {
                "name": call["function"]["name"],
                "args": _arguments(call["function"].get("arguments")),
                "id": call["id"],
            }
            for call in message.get("tool_calls") or []
        ]
        return AIMessage(message.get("content") or "", tool_calls=calls)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ModelUnavailable("The model service sent an unexpected answer.") from error


def _arguments(text: str | None) -> dict:
    """Bad arguments become a marked value, so the loop explains the mistake to the model."""
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        value = None
    return value if isinstance(value, dict) else {"unreadable_arguments": str(text)[:200]}


def _seconds(text: str | None) -> float | None:
    return float(text) if text and text.isdigit() else None
