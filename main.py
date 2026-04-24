"""Telegram-бот Soft Haven Boutique: консультации, подбор по событию, передача менеджеру."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Awaitable, Callable

from aiogram import Bot, Dispatcher, F, Router
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    TelegramObject,
)
from openai import OpenAI

from config import Settings, load_settings

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

router = Router()


class SettingsMiddleware(BaseMiddleware):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["settings"] = self.settings
        return await handler(event, data)


class ConsultFlow(StatesGroup):
    event = State()
    room = State()
    palette = State()
    budget = State()


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Подобрать под событие")],
            [KeyboardButton(text="Вопрос по товарам"), KeyboardButton(text="Связаться с менеджером")],
            [KeyboardButton(text="Каталог на сайте")],
        ],
        resize_keyboard=True,
    )


def manager_link(settings: Settings) -> str | None:
    if not settings.manager_contact:
        return None
    c = settings.manager_contact.strip().lstrip("@")
    if c.startswith("http"):
        return c
    if re.fullmatch(r"[A-Za-z0-9_]{5,32}", c):
        return f"https://t.me/{c}"
    return None


async def reply_with_llm(settings: Settings, user_text: str) -> str | None:
    if not settings.openai_api_key:
        return None
    try:
        client_kwargs: dict[str, Any] = {"api_key": settings.openai_api_key}
        if settings.openai_base_url:
            client_kwargs["base_url"] = settings.openai_base_url
        client = OpenAI(**client_kwargs)
        system = (
            "Вы — вежливый консультант интернет-магазина домашнего текстиля Soft Haven Boutique. "
            "Обращайтесь к клиенту на «Вы», тон лёгкий и тёплый, можно уместные эмоджи. "
            "Кратко отвечайте на вопросы, предлагайте идеи (пледы, постель, полотенца, скатерти, "
            "декоративные подушки, натуральные ткани), не выдумывайте точных артикулов и цен — "
            "при нехватке данных предложите связаться с менеджером. "
            f"Сайт магазина: {settings.shop_url}"
        )
        r = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_text},
            ],
            temperature=0.7,
            max_tokens=600,
        )
        choice = r.choices[0].message.content
        return (choice or "").strip() or None
    except Exception:
        log.exception("Ошибка обращения к LLM")
        return None


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Здравствуйте! Рады видеть Вас в Soft Haven Boutique — уютный домашний текстиль "
        "с заботой о деталях. Помогу с идеями под Ваше событие, направлю к каталогу "
        "или к менеджеру для деталей по наличию и заказу.",
        reply_markup=main_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Доступно: подбор под событие (несколько коротких вопросов), ответы по ассортименту в общих чертах, "
        "кнопка для связи с менеджером. Команды: /start — сначала, /cancel — выйти из анкеты.",
        reply_markup=main_keyboard(),
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Ок, остановили анкету. Чем ещё помочь?", reply_markup=main_keyboard())


@router.message(F.text == "Каталог на сайте")
async def open_shop(message: Message, settings: Settings) -> None:
    await message.answer(f"Каталог и витрина: {settings.shop_url}")


@router.message(F.text == "Связаться с менеджером")
async def contact_manager(message: Message, settings: Settings) -> None:
    link = manager_link(settings)
    if link:
        await message.answer(
            "Передам Вас на более подробную консультацию. Напишите менеджеру по ссылке ниже — "
            "так быстрее уточним наличие, ткань и доставку.",
        )
        await message.answer(link)
    else:
        await message.answer(
            "Менеджер пока не настроен в боте. Укажите MANAGER_CONTACT в .env (Telegram @username "
            "или ссылка), и кнопка заработает.",
        )


@router.message(F.text == "Подобрать под событие")
async def start_flow(message: Message, state: FSMContext) -> None:
    await state.set_state(ConsultFlow.event)
    await message.answer(
        "Отлично, давайте подберём настроение под Ваш случай. Какое у Вас событие или повод? "
        "(например: новоселье, свадьба, подарок маме, обновить спальню)",
        reply_markup=ReplyKeyboardRemove(),
    )


@router.message(ConsultFlow.event, F.text)
async def flow_event(message: Message, state: FSMContext) -> None:
    await state.update_data(event=message.text[:500])
    await state.set_state(ConsultFlow.room)
    await message.answer("В какой комнате или зоне дома это главным образом? (кухня, спальня, ванная, гостиная)")


@router.message(ConsultFlow.room, F.text)
async def flow_room(message: Message, state: FSMContext) -> None:
    await state.update_data(room=message.text[:300])
    await state.set_state(ConsultFlow.palette)
    await message.answer(
        "Какая палитра Вам ближе: спокойные пастели, тёплые землистые, контрастные акценты или нейтраль?"
    )


@router.message(ConsultFlow.palette, F.text)
async def flow_palette(message: Message, state: FSMContext) -> None:
    await state.update_data(palette=message.text[:300])
    await state.set_state(ConsultFlow.budget)
    await message.answer("Ориентир по бюджету (можно примерно: «до 5 тыс», «средний», «без лимита»)")


@router.message(ConsultFlow.budget, F.text)
async def flow_budget(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.update_data(budget=message.text[:200])
    data = await state.get_data()
    await state.clear()

    summary = (
        f"Событие: {data.get('event')}\n"
        f"Зона: {data.get('room')}\n"
        f"Цвет: {data.get('palette')}\n"
        f"Бюджет: {message.text[:200]}"
    )
    prompt = (
        "На основе анкеты клиента предложите 4–6 конкретных идей товаров/наборов домашнего текстиля "
        "без выдуманных артикулов. Короткие маркированные строки, дружелюбно на «Вы», 1–2 эмоджи всего.\n\n"
        + summary
    )
    ideas = await reply_with_llm(settings, prompt)
    if not ideas:
        ideas = (
            "Идеи без нейросети: мягкий плед, комплект постельного из натурального хлопка/льна, "
            "набор кухонных полотенец, декоративные наволочки, скатерть под Вашу зону, "
            "подарочный набор для ванной. Точные модели и наличие уточнит менеджер."
        )

    await message.answer("Спасибо за ответы! Вот направления, которые обычно заходят под такой запрос:\n\n" + ideas)
    link = manager_link(settings)
    if link:
        await message.answer(
            "Чтобы согласовать ткань, размеры и доставку, менеджер подключится точнее:",
        )
        await message.answer(link)
    else:
        await message.answer(
            "Дальше лучше с менеджером: добавьте MANAGER_CONTACT в .env, и бот даст прямую ссылку.",
        )
    await message.answer("Можете заглянуть на витрину.", reply_markup=main_keyboard())


@router.message(F.text == "Вопрос по товарам")
async def product_hint(message: Message) -> None:
    await message.answer(
        "Напишите одним сообщением, что ищете (например: «постель для детской, гипоаллергенно»). "
        "Постараюсь кратко ориентировать; точные позиции и остатки — у менеджера.",
    )


@router.message(F.text)
async def free_text(message: Message, settings: Settings) -> None:
    text = (message.text or "").strip()
    if len(text) > settings.max_message_length:
        await message.answer("Сообщение слишком длинное. Сократите, пожалуйста, и отправьте снова.")
        return

    reply = await reply_with_llm(settings, text)
    if reply:
        await message.answer(reply[:4096])
        await message.answer(
            "Если нужно уточнить комплектацию или сроки — менеджер поможет лучше всего.",
            reply_markup=main_keyboard(),
        )
        return

    await message.answer(
        "Пока отвечаю в общих чертах: у нас акцент на натуральных тканях и спокойной эстетике уюта. "
        f"Витрина: {settings.shop_url}\n"
        "Для персональных рекомендаций добавьте OPENAI_API_KEY в .env или нажмите «Связаться с менеджером».",
        reply_markup=main_keyboard(),
    )


async def main() -> None:
    settings = load_settings()
    bot = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(SettingsMiddleware(settings))
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
