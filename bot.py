import asyncio
import logging
import os
import string
import tempfile
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, TelegramObject
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
import uvicorn

load_dotenv()

import ahk_bridge

BOT_TOKEN = os.environ["BOT_TOKEN"]
API_PORT = int(os.environ.get("API_PORT", "3847"))
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")

PROMPT_SUFFIX = f"""

The user is communicating via Telegram and cannot see this terminal. Send ALL responses using: python {PROJECT_DIR}/say.py your message here
To send files: python {PROJECT_DIR}/send_file.py path/to/file
For long tasks, send periodic status updates every 30-60 seconds so the user knows what's happening (e.g. "Working on X... 3/7 files done")."""

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# Lazy-load whisper model on first voice message
_whisper_model = None

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        from faster_whisper import WhisperModel
        log.info("Loading Whisper model (small)...")
        _whisper_model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        log.info("Whisper model loaded.")
    return _whisper_model

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# State
selected_console: dict[int, int] = {}  # chat_id -> console number
active_chat_id: int | None = None
launched_consoles: dict[int, str] = {}  # hwnd -> path (consoles we launched)
owner_user_id: int | None = None  # first user to /start becomes the owner


class OwnerOnlyMiddleware(BaseMiddleware):
    """Reject all messages/callbacks from non-owner users."""

    async def __call__(self, handler, event: TelegramObject, data: dict):
        global owner_user_id

        # Extract user from message or callback_query
        user = None
        if isinstance(event, types.Message):
            user = event.from_user
        elif isinstance(event, types.CallbackQuery):
            user = event.from_user

        if user is None:
            return await handler(event, data)

        # First /start sets the owner
        if owner_user_id is None:
            if isinstance(event, types.Message) and event.text and event.text.startswith("/start"):
                owner_user_id = user.id
                log.info(f"Owner set to user {user.id} ({user.full_name})")
                return await handler(event, data)
            # Ignore all messages until someone sends /start
            return

        # Block non-owner
        if user.id != owner_user_id:
            if isinstance(event, types.Message):
                await event.answer("Вам нельзя пользоваться этим ботом :)")
            elif isinstance(event, types.CallbackQuery):
                await event.answer("Вам нельзя пользоваться этим ботом :)", show_alert=True)
            return

        return await handler(event, data)


dp.message.middleware(OwnerOnlyMiddleware())
dp.callback_query.middleware(OwnerOnlyMiddleware())


MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Select"), KeyboardButton(text="Screenshot"), KeyboardButton(text="Files")],
    ],
    resize_keyboard=True,
    is_persistent=True,
)


class SendMessageRequest(BaseModel):
    text: str


INIT_PROMPT = f"""I'm communicating with you remotely via Telegram — I cannot see this terminal at all. \
All your responses must be sent using: python {PROJECT_DIR}/say.py your message here
To send files: python {PROJECT_DIR}/send_file.py path/to/file

Important: my messages go through voice transcription, so words may get lost or distorted. \
If something I say doesn't make sense, it's likely a transcription error — please ask me to clarify rather than guessing.

For long tasks, send status updates every 30-60 seconds so I know what's happening.

Confirm that you understood by saying hi."""


async def _send_init_prompt(path: str):
    await asyncio.sleep(3)
    try:
        consoles = ahk_bridge.list_consoles()
        # Find console by hwnd in launched_consoles
        for c in consoles:
            if launched_consoles.get(c["hwnd"]) == path:
                ahk_bridge.paste_to_console(c["number"], INIT_PROMPT)
                return
        # Fallback: newest console
        if consoles:
            ahk_bridge.paste_to_console(consoles[-1]["number"], INIT_PROMPT)
    except Exception:
        pass


async def _delete_later(msg: types.Message, delay: float):
    await asyncio.sleep(delay)
    try:
        await msg.delete()
    except Exception:
        pass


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


@app.post("/api/v1/send_file")
async def receive_file(file: UploadFile = File(...)):
    if active_chat_id is None:
        return {"status": "no active chat"}
    tmp_path = os.path.join(tempfile.gettempdir(), file.filename)
    with open(tmp_path, "wb") as f:
        f.write(await file.read())
    doc = types.FSInputFile(tmp_path, filename=file.filename)
    await bot.send_document(active_chat_id, doc)
    os.remove(tmp_path)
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
        "/screen [N] — screenshot console\n"
        "/create <path> — launch new claude\n"
        "/close <N> — close terminal\n"
        "/files — file browser",
        reply_markup=MAIN_KB,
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
        label = launched_consoles.get(c["hwnd"], c["title"])
        lines.append(f"{c['number']}. {label}")
    await message.answer("\n".join(lines))


@dp.message(Command("select"))
async def cmd_select(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) >= 2:
        try:
            num = int(args[1])
            selected_console[message.chat.id] = num
            await message.answer(f"Console {num} selected.")
            return
        except ValueError:
            pass
    # Show buttons
    try:
        consoles = ahk_bridge.list_consoles()
    except Exception as e:
        await message.answer(f"Error: {e}")
        return
    if not consoles:
        await message.answer("No terminal windows found.")
        return
    buttons = []
    for c in consoles:
        label = launched_consoles.get(c["hwnd"], c["title"])
        cb_data = f"sel:{c['number']}"
        buttons.append([InlineKeyboardButton(text=f"{c['number']}. {label}", callback_data=cb_data)])
    await message.answer("Select console:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.callback_query(F.data.startswith("sel:"))
async def select_callback(callback: types.CallbackQuery):
    num = int(callback.data.split(":")[1])
    selected_console[callback.message.chat.id] = num
    await callback.message.edit_text(f"Console {num} selected.")
    await callback.answer()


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


@dp.message(Command("create"))
async def cmd_create(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /create <path>\nExample: /create D:\\Temp")
        return
    path = args[1].strip()
    if not os.path.isdir(path):
        await message.answer(f"Directory not found: {path}")
        return
    try:
        hwnd = ahk_bridge.create_console(path)
        if hwnd:
            launched_consoles[hwnd] = path
    except Exception as e:
        await message.answer(f"Error: {e}")
        return
    await message.answer(f"Launched claude in: {path}")
    # Send initial prompt to the new console after a delay
    asyncio.create_task(_send_init_prompt(path))


@dp.message(Command("close"))
async def cmd_close(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: /close <number>")
        return
    try:
        num = int(args[1])
    except ValueError:
        await message.answer("Invalid number.")
        return
    try:
        ahk_bridge.close_console(num)
    except Exception as e:
        await message.answer(f"Error: {e}")
        return
    await message.answer(f"Console {num} closed.")


# --- File browser ---

ITEMS_PER_PAGE = 8


@dp.message(Command("files"))
async def cmd_files(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    # Show available drives
    drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    buttons = []
    for drive in drives:
        buttons.append([InlineKeyboardButton(text=drive, callback_data=f"fb:0:{drive}")])
    await message.answer("Select drive:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.callback_query(F.data.startswith("fb:"))
async def file_browser_callback(callback: types.CallbackQuery):
    parts = callback.data.split(":", 2)
    page = int(parts[1])
    path = parts[2]

    # If it's a file, send it
    if os.path.isfile(path):
        try:
            doc = types.FSInputFile(path)
            await callback.message.answer_document(doc)
        except Exception as e:
            await callback.message.answer(f"Error sending file: {e}")
        await callback.answer()
        return

    # It's a directory — list contents
    try:
        entries = sorted(os.listdir(path))
    except PermissionError:
        await callback.answer("Permission denied", show_alert=True)
        return
    except Exception as e:
        await callback.answer(str(e)[:200], show_alert=True)
        return

    # Separate dirs and files, dirs first
    dirs = [e for e in entries if os.path.isdir(os.path.join(path, e))]
    files = [e for e in entries if os.path.isfile(os.path.join(path, e))]
    all_items = dirs + files

    total = len(all_items)
    start = page * ITEMS_PER_PAGE
    end = start + ITEMS_PER_PAGE
    page_items = all_items[start:end]

    buttons = []
    # Parent directory
    parent = os.path.dirname(path.rstrip("\\/"))
    if parent and parent != path:
        buttons.append([InlineKeyboardButton(text=".. (up)", callback_data=f"fb:0:{parent}")])

    for item in page_items:
        full = os.path.join(path, item)
        is_dir = item in dirs
        label = f"[{item}]" if is_dir else item
        cb_data = f"fb:0:{full}"
        # Telegram callback_data max 64 bytes — truncate if needed
        if len(cb_data.encode()) > 64:
            continue
        buttons.append([InlineKeyboardButton(text=label, callback_data=cb_data)])

    # Bottom row: prev | launch | next (always 3 buttons)
    prev_text = "<<" if page > 0 else " "
    prev_cb = f"fb:{page-1}:{path}" if page > 0 else "noop"
    next_text = ">>" if end < total else " "
    next_cb = f"fb:{page+1}:{path}" if end < total else "noop"
    launch_data = f"launch:{path}"
    nav = [
        InlineKeyboardButton(text=prev_text, callback_data=prev_cb),
    ]
    if len(launch_data.encode()) <= 64:
        nav.append(InlineKeyboardButton(text="Launch Claude", callback_data=launch_data))
    nav.append(InlineKeyboardButton(text=next_text, callback_data=next_cb))
    buttons.append(nav)

    text = f"{path}\n({start+1}-{min(end,total)} of {total})"
    try:
        await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    except Exception:
        await callback.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@dp.callback_query(F.data == "noop")
async def noop_callback(callback: types.CallbackQuery):
    await callback.answer()


@dp.callback_query(F.data.startswith("launch:"))
async def launch_claude_callback(callback: types.CallbackQuery):
    path = callback.data.split(":", 1)[1]
    try:
        hwnd = ahk_bridge.create_console(path)
        if hwnd:
            launched_consoles[hwnd] = path
        await callback.answer(f"Launched claude in {path}", show_alert=True)
        asyncio.create_task(_send_init_prompt(path))
    except Exception as e:
        await callback.answer(f"Error: {e}", show_alert=True)


@dp.message(F.voice)
async def handle_voice(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    num = selected_console.get(message.chat.id)
    if num is None:
        await message.answer("No console selected. Use /select <N> first.")
        return
    status_msg = await message.answer("Transcribing...")
    try:
        file = await bot.get_file(message.voice.file_id)
        ogg_path = os.path.join(tempfile.gettempdir(), f"voice_{message.message_id}.ogg")
        await bot.download_file(file.file_path, ogg_path)
        model = get_whisper_model()
        segments, _ = model.transcribe(ogg_path, beam_size=5)
        text = "".join(seg.text for seg in segments).strip()
        os.remove(ogg_path)
        if not text:
            await status_msg.edit_text("Could not transcribe voice message.")
            return
        await status_msg.delete()
        await message.reply(f"Transcribed: {text}")
        prompt = text + PROMPT_SUFFIX
        ahk_bridge.paste_to_console(num, prompt)
    except Exception as e:
        await status_msg.edit_text(f"Error: {e}")


@dp.message(F.text.in_({"Select", "Screenshot", "Files"}))
async def handle_keyboard_buttons(message: types.Message):
    global active_chat_id
    active_chat_id = message.chat.id
    if message.text == "Select":
        try:
            consoles = ahk_bridge.list_consoles()
        except Exception as e:
            await message.answer(f"Error: {e}", reply_markup=MAIN_KB)
            return
        if not consoles:
            await message.answer("No terminal windows found.", reply_markup=MAIN_KB)
            return
        buttons = []
        for c in consoles:
            label = launched_consoles.get(c["hwnd"], c["title"])
            buttons.append([InlineKeyboardButton(text=f"{c['number']}. {label}", callback_data=f"sel:{c['number']}")])
        await message.answer("Select console:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    elif message.text == "Screenshot":
        num = selected_console.get(message.chat.id)
        if num is None:
            await message.answer("No console selected.", reply_markup=MAIN_KB)
            return
        try:
            path = ahk_bridge.screenshot_console(num)
        except Exception as e:
            await message.answer(f"Error: {e}", reply_markup=MAIN_KB)
            return
        photo = types.FSInputFile(path)
        await message.answer_photo(photo, reply_markup=MAIN_KB)
    elif message.text == "Files":
        drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        buttons = []
        for drive in drives:
            buttons.append([InlineKeyboardButton(text=drive, callback_data=f"fb:0:{drive}")])
        await message.answer("Select drive:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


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
    sent_msg = await message.answer(f"Sent to console {num}.")
    # Auto-delete "Sent to console" confirmation after 3 seconds
    asyncio.create_task(_delete_later(sent_msg, 3))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=API_PORT)
