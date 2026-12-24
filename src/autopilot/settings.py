"""Settings from the single `.env` in the project root. The key is never printed."""

from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"

KICONNECT = "https://chat.kiconnect.nrw/api/v1"
OPENROUTER = "https://openrouter.ai/api/v1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True, env_ignore_empty=True
    )

    autopilot_api_key: SecretStr | None = None
    autopilot_base_url: str | None = None
    autopilot_model: str | None = None
    # Off by default, so that a typo can't send the key to a stranger or cost money.
    autopilot_allow_other_services: bool = False

    @field_validator("autopilot_base_url")
    @classmethod
    def tidy(cls, value: str | None) -> str | None:
        return value and value.strip().rstrip("/").removesuffix("/chat/completions")

    @model_validator(mode="after")
    def only_chosen_services(self) -> "Settings":
        """The key may only be sent to the free services below, or where the user allows it."""
        url = self.autopilot_base_url
        if url is None or url == KICONNECT:
            return self
        if self.autopilot_allow_other_services:
            if not _safe(url):
                raise ValueError(
                    "AUTOPILOT_BASE_URL must be a plain https address, or http on this computer."
                )
            return self
        if url != OPENROUTER:
            raise ValueError(
                f"AUTOPILOT_BASE_URL must be {KICONNECT}. To use another service, which may cost "
                "money, also set AUTOPILOT_ALLOW_OTHER_SERVICES=yes."
            )
        if not (self.autopilot_model or ":free").endswith(":free"):
            raise ValueError(
                "On OpenRouter, AUTOPILOT_MODEL must end in ':free', unless you also set "
                "AUTOPILOT_ALLOW_OTHER_SERVICES=yes."
            )
        return self

    def missing(self, *names: str) -> list[str]:
        return [n.upper() for n in names if not getattr(self, n)]

    def status(self) -> dict[str, str]:
        return {
            "key": "set" if self.autopilot_api_key else "missing",
            "address": self.autopilot_base_url or "missing",
            "model": self.autopilot_model or "missing",
        }


def _safe(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return False
    if not host or parts.username or parts.password or parts.query or parts.fragment:
        return False
    here = host in ("localhost", "127.0.0.1", "::1")
    return parts.scheme == "https" or (parts.scheme == "http" and here)
