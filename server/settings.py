from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./accesspath.db"))
    allowed_origins: list[str] = field(
        default_factory=lambda: _env("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    )
    refresh_minutes: int = field(default_factory=lambda: int(_env("REFRESH_MINUTES", "15")))
    requests_per_minute: int = field(default_factory=lambda: int(_env("REQUESTS_PER_MINUTE", "30")))
    llm_url: str = field(default_factory=lambda: _env("LLM_BASE_URL"))
    llm_key: str = field(default_factory=lambda: _env("LLM_API_KEY"))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL"))
    smtp_url: str = field(default_factory=lambda: _env("SMTP_URL"))
    mail_from: str = field(default_factory=lambda: _env("MAIL_FROM"))
