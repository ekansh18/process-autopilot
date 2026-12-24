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

    @field_validator("autopilot_base_url")
    @classmethod
    def only_known_services(cls, value: str | None) -> str | None:
        """The key may only ever be sent to these addresses."""
        if value is None:
            return None
        tidy = value.strip().rstrip("/").removesuffix("/chat/completions")
        if tidy not in (KICONNECT, OPENROUTER):
            raise ValueError(f"AUTOPILOT_BASE_URL must be {KICONNECT}")
        return tidy

    @model_validator(mode="after")
    def only_free_models(self) -> "Settings":
        host = urlsplit(self.autopilot_base_url or "").hostname
        if host == "openrouter.ai" and not (self.autopilot_model or ":free").endswith(":free"):
            raise ValueError("On OpenRouter, AUTOPILOT_MODEL must end in ':free'.")
        return self

    def missing(self, *names: str) -> list[str]:
        return [n.upper() for n in names if not getattr(self, n)]

    def status(self) -> dict[str, str]:
        return {
            "key": "set" if self.autopilot_api_key else "missing",
            "address": self.autopilot_base_url or "missing",
            "model": self.autopilot_model or "missing",
        }
