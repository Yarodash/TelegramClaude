import asyncio
import logging
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

import ahk_bridge

BOT_TOKEN = "8110275215:AAF9rV6OzeHrEsGJPOQQjX3WiO2dnbDc0gQ"

PROMPT_SUFFIX = """

<system>
When you need to communicate with the user (ask a question, report results, share information), send it via:
curl -s -X POST http://localhost:8080/api/v1/send_message -H "Content-Type: application/json" -d '{"text": "your message here"}'
Do your work as usual. Only use curl when you have something to tell or ask the user.
</system>"""

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# State
selected_console: dict[int, int] = {}  # chat_id -> console number
active_chat_id: int | None = None


class SendMessageRequest(BaseModel):
    text: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    polling_task = asyncio.create_task(dp.start_polling(bot))
    yield
    polling_task.cancel()
    try:
        await polling_task
    except asyncio.CancelledError:
        pass

app = FastAPI(lifespan=lifespan)


@app.post("/api/v1/send_message")
async def receive_message(req: SendMessageRequest):
    if active_chat_id is None:
        return {"status": "no active chat"}
    await bot.send_message(active_chat_id, req.text)
    return {"status": "ok"}


# --- Telegram handlers ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    await message.answer(
        "Telegram-Claude Bridge active.\n"
        "/consoles — list terminals\n"
        "/select <N> — select console\n"
        "/screen [N] — screenshot console"
    )


@dp.message(Command("consoles"))
async def cmd_consoles(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    try:
        consoles = ahk_bridge.list_consoles()
    except Exception as e:
        await message.answer(f"Error: {e}")
        return
    if not consoles:
        await message.answer("No terminal windows found.")
        return
    lines = []
    for c in consoles:
        lines.append(f"{c['number']}. {c['title']}")
    await message.answer("\n".join(lines))


@dp.message(Command("select"))
async def cmd_select(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /select <number>")
        return
    try:
        num = int(args[1])
    except ValueError:
        await message.answer("Invalid number.")
        return
    selected_console[message.chat.id] = num
    await message.answer(f"Console {num} selected.")


@dp.message(Command("screen"))
async def cmd_screen(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) >= 2:
        try:
            num = int(args[1])
        except ValueError:
            await message.answer("Invalid number.")
            return
    else:
        num = selected_console.get(message.chat.id)
        if num is None:
            await message.answer("No console selected. Use /select <N> first.")
            return
    try:
        path = ahk_bridge.screenshot_console(num)
    except Exception as e:
        await message.answer(f"Error: {e}")
        return
    photo = types.FSInputFile(path)
    await message.answer_photo(photo)


@dp.message(F.text)
async def handle_prompt(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    num = selected_console.get(message.chat.id)
    if num is None:
        await message.answer("No console selected. Use /select <N> first.")
        return
    prompt = message.text + PROMPT_SUFFIX
    try:
        ahk_bridge.paste_to_console(num, prompt)
    except Exception as e:
        await message.answer(f"Error sending to console: {e}")
        return
    await message.answer(f"Sent to console {num}.")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
