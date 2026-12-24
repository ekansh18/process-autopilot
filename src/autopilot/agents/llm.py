"""One way to call a language model, whichever one it is."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol

from langchain_core.messages import AIMessage, BaseMessage
from langchain_openrouter import ChatOpenRouter

from autopilot.settings import Settings

RETRY_WAITS = (5, 15, 30)  # seconds; each retry uses up a request
TIMEOUT_MS = 120_000


class ModelUnavailable(RuntimeError):
    """The model can't be used right now."""


class QuotaReached(ModelUnavailable):
    """The free daily limit is used up. Continue after it resets (midnight UTC)."""


class Model(Protocol):
    name: str

    async def ask(
        self, messages: Sequence[BaseMessage], tools: Sequence[dict], must_use: str | None = None
    ) -> AIMessage:
        """One request. `tools` are OpenAI-style definitions; `must_use` forces one of them."""
        ...


class OpenRouterModel:
    def __init__(
        self,
        settings: Settings,
        client: Any = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        if not settings.openrouter_api_key or not settings.autopilot_model:
            raise ModelUnavailable("Set OPENROUTER_API_KEY and AUTOPILOT_MODEL in .env first.")
        self.name = settings.autopilot_model
        self._sleep = sleep
        self._client = client or ChatOpenRouter(
            model=self.name,
            api_key=settings.openrouter_api_key,
            temperature=0,
            timeout=TIMEOUT_MS,
            max_retries=0,  # its own retries can block for minutes
        )

    async def ask(self, messages, tools, must_use=None) -> AIMessage:
        choice = {"tool_choice": must_use} if must_use else {}
        client = self._client.bind_tools(list(tools), **choice)
        for wait in (*RETRY_WAITS, None):
            try:
                return await client.ainvoke(list(messages))
            except Exception as error:
                status = getattr(error, "status_code", None)
                if status is None and not isinstance(error, (TimeoutError, ConnectionError)):
                    raise
                text = f"{error} {getattr(error, 'body', '')}"
                if status == 429 and "per-day" in text:
                    raise QuotaReached("The free daily limit is used up.") from error
                if wait is None or status in (400, 401, 402, 403, 404):
                    raise ModelUnavailable(f"OpenRouter error {status}: {error}") from error
                await self._sleep(wait)
        raise AssertionError("unreachable")
