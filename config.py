"""Загрузка настроек из окружения. Секреты только из .env, не из кода."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if not value:
        raise RuntimeError(f"Не задана переменная окружения {name}. См. .env.example")
    return value


def _optional(name: str, default: str | None = None) -> str | None:
    v = (os.getenv(name) or "").strip()
    return v if v else default


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    shop_url: str
    manager_contact: str | None
    openai_api_key: str | None
    openai_base_url: str | None
    max_message_length: int


def load_settings() -> Settings:
    token = _require("TELEGRAM_BOT_TOKEN")
    if token in ("ВСТАВЬТЕ_ТОКЕН_ОТ_BOTFATHER", "your_token_here"):
        raise RuntimeError("Укажите реальный TELEGRAM_BOT_TOKEN в файле .env")

    max_len_raw = _optional("MAX_MESSAGE_LENGTH", "4000") or "4000"
    try:
        max_len = max(500, min(int(max_len_raw), 12000))
    except ValueError:
        max_len = 4000

    return Settings(
        telegram_bot_token=token,
        shop_url=_optional("SHOP_URL", "https://soft-haven-boutique.lovable.app")
        or "https://soft-haven-boutique.lovable.app",
        manager_contact=_optional("MANAGER_CONTACT"),
        openai_api_key=_optional("OPENAI_API_KEY"),
        openai_base_url=_optional("OPENAI_BASE_URL"),
        max_message_length=max_len,
    )
