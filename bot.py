import json
import os
import re
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

BOT_TOKEN = os.getenv("BOT_TOKEN", "9283608461:AAGOmn1PhWztP6QYSzn1K5RVDGVJLFxseMw")
ADMIN_ID = int(os.getenv("ADMIN_ID", "9106921316"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://skanindanll-hub.github.io/DrosGraph/")

WEBHOOK_BASE_URL = os.getenv("RENDER_EXTERNAL_URL") or os.getenv("WEBHOOK_URL", "")
WEBHOOK_PATH = "/webhook"
HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class SupportStates(StatesGroup):
    waiting_user_message = State()
    waiting_admin_reply = State()


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Открыть DrosGraph", web_app=WebAppInfo(url=WEBAPP_URL))],
            [
                InlineKeyboardButton(text="Поддержка", callback_data="menu:support"),
                InlineKeyboardButton(text="О боте", callback_data="menu:about"),
            ],
        ]
    )


def back_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Открыть DrosGraph", web_app=WebAppInfo(url=WEBAPP_URL))],
            [InlineKeyboardButton(text="В меню", callback_data="menu:home")],
        ]
    )


def admin_reply_kb(target_user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"Ответить ({target_user_id})", callback_data=f"admin_reply:{target_user_id}")]
        ]
    )


def parse_clean_graph(raw_text: str) -> dict | None:
    try:
        data = json.loads(raw_text)
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    nodes = data.get("nodes")
    edges = data.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return None

    clean_nodes = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        node_obj = {
            "id": str(n.get("id", "")),
            "type": str(n.get("type", "doc")),
            "label": str(n.get("label", "Блок")),
            "x": int(n.get("x", 0)),
            "y": int(n.get("y", 0)),
        }
        if n.get("photo"):
            node_obj["photo"] = n["photo"]
        clean_nodes.append(node_obj)

    clean_edges = [
        {"from": str(e["from"]), "to": str(e["to"])}
        for e in edges
        if isinstance(e, dict) and "from" in e and "to" in e
    ]

    return {"nodes": clean_nodes, "edges": clean_edges}


async def send_graph_file(message: Message, raw_text: str) -> None:
    clean_graph = parse_clean_graph(raw_text)
    if clean_graph is None:
        await message.answer("Не удалось прочитать граф связей.")
        return

    content = json.dumps(clean_graph, ensure_ascii=False, indent=2).encode("utf-8")
    await message.answer_document(BufferedInputFile(content, filename="graph.json"))


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "🤠Приветствую юзер , DrosGraph тут ты можешь сделать граф связей",
        reply_markup=main_menu_kb(),
    )


@dp.callback_query(F.data == "menu:home")
async def cb_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "🤠Приветствую юзер , DrosGraph тут ты можешь сделать граф связей",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@dp.callback_query(F.data == "menu:about")
async def cb_about(callback: CallbackQuery) -> None:
    text = (
        "<b>DrosGraph — граф связей</b>\n\n"
        "• Свободные блоки, ветки снизу вверх и крупные фото-карточки\n"
        "• Автосохранение на устройстве и несколько страниц\n"
        "• Выгрузка чистого графа связей (<code>nodes</code> и <code>edges</code>) файлом"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_menu_kb())
    await callback.answer()


@dp.callback_query(F.data == "menu:support")
async def cb_support(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SupportStates.waiting_user_message)
    await callback.message.edit_text(
        "<b>Поддержка DrosGraph</b>\n\n"
        "Напиши сообщение — оно придёт напрямую в чат поддержки, и тебе ответят здесь же.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Отмена", callback_data="menu:home")]]
        ),
    )
    await callback.answer()


@dp.message(SupportStates.waiting_user_message)
async def handle_support_user_message(message: Message, state: FSMContext) -> None:
    user = message.from_user
    user_label = f"@{user.username}" if user and user.username else "пользователь"
    admin_text = (
        f"📩 <b>Новое обращение в поддержку</b>\n"
        f"От: {user_label} | ID: <code>{user.id}</code>\n\n"
        f"{message.text or '[вложение / нетекстовое сообщение]'}"
    )

    try:
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=admin_text,
            parse_mode="HTML",
            reply_markup=admin_reply_kb(user.id),
        )
        if message.photo:
            await bot.send_photo(chat_id=ADMIN_ID, photo=message.photo[-1].file_id, caption=f"Фото от ID {user.id}")
        elif message.document:
            await bot.send_document(chat_id=ADMIN_ID, document=message.document.file_id, caption=f"Файл от ID {user.id}")
    except Exception:
        pass

    await state.clear()
    await message.answer(
        "Сообщение отправлено в поддержку. Ожидай ответ прямо в этом чате.",
        reply_markup=back_menu_kb(),
    )


@dp.callback_query(F.data.startswith("admin_reply:"))
async def cb_admin_reply_start(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    target_id = int(callback.data.split(":", 1)[1])
    await state.set_state(SupportStates.waiting_admin_reply)
    await state.update_data(reply_target_user_id=target_id)
    await callback.message.answer(
        f"Напиши текст ответа для пользователя <code>{target_id}</code> (или /cancel для отмены):",
        parse_mode="HTML",
    )
    await callback.answer()


@dp.message(SupportStates.waiting_admin_reply)
async def handle_admin_reply_text(message: Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return

    if message.text == "/cancel":
        await state.clear()
        await message.answer("Ответ отменён.")
        return

    data = await state.get_data()
    target_id = data.get("reply_target_user_id")
    if not target_id:
        await state.clear()
        return

    try:
        await bot.send_message(
            chat_id=int(target_id),
            text=f"💬 <b>Ответ поддержки DrosGraph:</b>\n\n{message.text or ''}",
            parse_mode="HTML",
        )
        await message.answer(f"Ответ отправлен пользователю <code>{target_id}</code>.", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"Не удалось отправить сообщение пользователю: <code>{exc}</code>", parse_mode="HTML")

    await state.clear()


@dp.message(F.reply_to_message & (F.from_user.id == ADMIN_ID))
async def handle_admin_direct_reply(message: Message) -> None:
    src_text = message.reply_to_message.text or message.reply_to_message.caption or ""
    match = re.search(r"ID:\s*(\d+)", src_text)
    if not match:
        return
    target_id = int(match.group(1))
    try:
        await bot.send_message(
            chat_id=target_id,
            text=f"💬 <b>Ответ поддержки DrosGraph:</b>\n\n{message.text or ''}",
            parse_mode="HTML",
        )
        await message.answer(f"Отправлено пользователю <code>{target_id}</code>.", parse_mode="HTML")
    except Exception as exc:
        await message.answer(f"Ошибка отправки: <code>{exc}</code>", parse_mode="HTML")


@dp.message(F.web_app_data)
async def handle_webapp_data(message: Message) -> None:
    await send_graph_file(message, message.web_app_data.data)


@dp.message(F.text & F.text.startswith("{"))
async def handle_pasted_json_text(message: Message) -> None:
    await send_graph_file(message, message.text)


async def on_startup(app: web.Application) -> None:
    if WEBHOOK_BASE_URL:
        webhook_url = f"{WEBHOOK_BASE_URL.rstrip('/')}{WEBHOOK_PATH}"
        await bot.set_webhook(webhook_url, drop_pending_updates=True)


async def on_shutdown(app: web.Application) -> None:
    await bot.session.close()


async def healthcheck(request: web.Request) -> web.Response:
    return web.Response(text="OK")


def main() -> None:
    app = web.Application()
    app.router.add_get("/", healthcheck)
    app.router.add_get("/health", healthcheck)

    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)

    web.run_app(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
