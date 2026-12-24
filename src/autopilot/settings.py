"""Settings from the single `.env` in the project root. Values are never printed."""

from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True, env_ignore_empty=True
    )

    openrouter_api_key: SecretStr | None = None
    autopilot_model: str | None = None

    @field_validator("autopilot_model")
    @classmethod
    def only_free_models(cls, value: str | None) -> str | None:
        if value is not None and not (value.endswith(":free") and len(value) > len(":free")):
            raise ValueError("AUTOPILOT_MODEL must end in ':free'. Paid models are not allowed.")
        return value

    def status(self) -> dict[str, str]:
        return {
            "key": "set" if self.openrouter_api_key else "missing",
            "model": self.autopilot_model or "missing",
        }
