# Telegram-Claude-Code Bridge Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers-extended-cc:subagent-driven-development (if subagents available) or superpowers-extended-cc:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Telegram bot that sends prompts to Claude Code terminal instances via AutoHotkey and receives responses back through a local HTTP endpoint.

**Architecture:** Single Python process runs FastAPI (HTTP endpoint for Claude Code responses) + aiogram (Telegram bot with long polling). AutoHotkey script is invoked via subprocess to list terminals, paste text, and take screenshots.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, aiogram 3.x, AutoHotkey v2

---

## File Structure

```
D:\TelegramClaude\
├── bot.py              # Entry point: FastAPI + aiogram startup
├── ahk_bridge.py       # Python wrapper for AHK subprocess calls
├── console_bridge.ahk  # AutoHotkey v2 script (list/paste/screen)
├── requirements.txt    # Python dependencies
```

- `bot.py` — all bot logic, FastAPI routes, and Telegram handlers in one file. Single responsibility: glue everything together.
- `ahk_bridge.py` — thin wrapper that calls AHK via subprocess and parses stdout. Isolates AHK interaction from bot logic.
- `console_bridge.ahk` — AHK v2 script handling all window automation. Three modes: list, paste, screen.

---

### Task 0: Project setup and dependencies

**Files:**
- Create: `requirements.txt`

- [ ] **Step 1: Install AutoHotkey v2**

Download and install AutoHotkey v2 from https://www.autohotkey.com/
After install, verify:

```bash
where AutoHotkey64.exe
# or check: "C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
```

- [ ] **Step 2: Create requirements.txt**

```
aiogram==3.15.0
fastapi==0.104.1
uvicorn==0.24.0
```

- [ ] **Step 3: Install Python dependencies**

Run: `pip install -r requirements.txt`
Expected: all packages install successfully

- [ ] **Step 4: Commit**

```bash
git init
git add requirements.txt
git commit -m "chore: init project with dependencies"
```

---

### Task 1: AutoHotkey script — list mode

**Files:**
- Create: `console_bridge.ahk`

- [ ] **Step 1: Write the AHK script with `list` command**

```autohotkey
#Requires AutoHotkey v2.0
#SingleInstance Force

; Parse command line arguments
action := A_Args.Length >= 1 ? A_Args[1] : ""

if (action = "list") {
    ListConsoles()
} else if (action = "paste") {
    if (A_Args.Length < 3) {
        FileAppend("Error: paste requires <number> <text>`n", "*")
        ExitApp(1)
    }
    num := Integer(A_Args[2])
    text := ""
    Loop A_Args.Length - 2 {
        if (A_Index > 1)
            text .= " "
        text .= A_Args[A_Index + 2]
    }
    PasteToConsole(num, text)
} else if (action = "screen") {
    if (A_Args.Length < 2) {
        FileAppend("Error: screen requires <number>`n", "*")
        ExitApp(1)
    }
    num := Integer(A_Args[2])
    ScreenConsole(num)
} else {
    FileAppend("Usage: console_bridge.ahk <list|paste|screen> [args]`n", "*")
    ExitApp(1)
}
ExitApp(0)

ListConsoles() {
    windows := []
    for hwnd in WinGetList() {
        cls := ""
        try cls := WinGetClass(hwnd)
        title := ""
        try title := WinGetTitle(hwnd)
        if (title = "")
            continue
        if (cls = "CASCADIA_HOSTING_WINDOW_CLASS" || cls = "ConsoleWindowClass") {
            windows.Push({hwnd: hwnd, title: title, cls: cls})
        }
    }
    ; Output as JSON
    json := "["
    for i, w in windows {
        if (i > 1)
            json .= ","
        escapedTitle := StrReplace(w.title, "\", "\\")
        escapedTitle := StrReplace(escapedTitle, '"', '\"')
        json .= '{"number":' . i . ',"title":"' . escapedTitle . '","hwnd":' . w.hwnd . '}'
    }
    json .= "]"
    FileAppend(json, "*")
}

PasteToConsole(num, text) {
    ; Placeholder — implemented in Task 2
}

ScreenConsole(num, savePath := "") {
    ; Placeholder — implemented in Task 3
}
```

- [ ] **Step 2: Test list mode manually**

Run: `"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe" console_bridge.ahk list`
Expected: JSON array of open terminal windows, e.g. `[{"number":1,"title":"...","hwnd":12345}]`

- [ ] **Step 3: Commit**

```bash
git add console_bridge.ahk
git commit -m "feat: add AHK script with list mode"
```

---

### Task 2: AutoHotkey script — paste mode

**Files:**
- Modify: `console_bridge.ahk` (replace `PasteToConsole` placeholder)

- [ ] **Step 1: Implement PasteToConsole function**

Replace the `PasteToConsole` placeholder with:

```autohotkey
PasteToConsole(num, text) {
    windows := GetWindowList()
    if (num < 1 || num > windows.Length) {
        FileAppend("Error: invalid console number " . num . "`n", "*")
        ExitApp(1)
    }
    hwnd := windows[num].hwnd
    ; Save and restore clipboard
    prevClip := A_Clipboard
    A_Clipboard := text
    ClipWait(2)
    ; Activate window and paste
    WinActivate(hwnd)
    WinWaitActive(hwnd, , 3)
    Sleep(100)
    Send("^v")
    Sleep(100)
    Send("{Enter}")
    Sleep(100)
    ; Restore clipboard
    A_Clipboard := prevClip
    FileAppend("OK", "*")
}
```

Also extract window listing into a shared helper `GetWindowList()` so both `ListConsoles` and `PasteToConsole` can use it:

```autohotkey
GetWindowList() {
    windows := []
    for hwnd in WinGetList() {
        cls := ""
        try cls := WinGetClass(hwnd)
        title := ""
        try title := WinGetTitle(hwnd)
        if (title = "")
            continue
        if (cls = "CASCADIA_HOSTING_WINDOW_CLASS" || cls = "ConsoleWindowClass") {
            windows.Push({hwnd: hwnd, title: title, cls: cls})
        }
    }
    return windows
}
```

Update `ListConsoles()` to use `GetWindowList()`.

- [ ] **Step 2: Test paste mode manually**

Open a terminal window (e.g. notepad or cmd). Run:
```
"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe" console_bridge.ahk paste 1 "hello world"
```
Expected: "hello world" appears in the first terminal and Enter is pressed.

- [ ] **Step 3: Commit**

```bash
git add console_bridge.ahk
git commit -m "feat: add paste mode to AHK script"
```

---

### Task 3: AutoHotkey script — screen mode

**Files:**
- Modify: `console_bridge.ahk` (replace `ScreenConsole` placeholder)

- [ ] **Step 1: Implement ScreenConsole function**

Replace the `ScreenConsole` placeholder with:

```autohotkey
ScreenConsole(num, savePath := "") {
    windows := GetWindowList()
    if (num < 1 || num > windows.Length) {
        FileAppend("Error: invalid console number " . num . "`n", "*")
        ExitApp(1)
    }
    hwnd := windows[num].hwnd
    if (savePath = "")
        savePath := A_Temp . "\console_screen_" . num . ".png"

    WinActivate(hwnd)
    WinWaitActive(hwnd, , 3)
    Sleep(200)

    ; Get window position and size
    WinGetPos(&x, &y, &w, &h, hwnd)

    ; Create GDI+ bitmap and capture
    hBitmap := CaptureWindow(hwnd, w, h)
    SaveBitmapToPNG(hBitmap, savePath)
    DllCall("DeleteObject", "Ptr", hBitmap)

    FileAppend(savePath, "*")
}

CaptureWindow(hwnd, w, h) {
    hdcSrc := DllCall("GetDC", "Ptr", hwnd, "Ptr")
    hdcDest := DllCall("CreateCompatibleDC", "Ptr", hdcSrc, "Ptr")
    hBitmap := DllCall("CreateCompatibleBitmap", "Ptr", hdcSrc, "Int", w, "Int", h, "Ptr")
    hOld := DllCall("SelectObject", "Ptr", hdcDest, "Ptr", hBitmap, "Ptr")
    DllCall("BitBlt", "Ptr", hdcDest, "Int", 0, "Int", 0, "Int", w, "Int", h
        , "Ptr", hdcSrc, "Int", 0, "Int", 0, "UInt", 0x00CC0020) ; SRCCOPY
    DllCall("SelectObject", "Ptr", hdcDest, "Ptr", hOld)
    DllCall("DeleteDC", "Ptr", hdcDest)
    DllCall("ReleaseDC", "Ptr", hwnd, "Ptr", hdcSrc)
    return hBitmap
}

SaveBitmapToPNG(hBitmap, filePath) {
    ; GDI+ startup
    si := Buffer(24, 0)
    NumPut("UInt", 1, si, 0)
    token := 0
    DllCall("gdiplus\GdiplusStartup", "Ptr*", &token, "Ptr", si, "Ptr", 0)

    ; Create bitmap from HBITMAP
    pBitmap := 0
    DllCall("gdiplus\GdipCreateBitmapFromHBITMAP", "Ptr", hBitmap, "Ptr", 0, "Ptr*", &pBitmap)

    ; Get PNG encoder CLSID
    clsid := Buffer(16)
    DllCall("ole32\CLSIDFromString", "WStr", "{557CF406-1A04-11D3-9A73-0000F81EF32E}", "Ptr", clsid)

    ; Save
    DllCall("gdiplus\GdipSaveImageToFile", "Ptr", pBitmap, "WStr", filePath, "Ptr", clsid, "Ptr", 0)

    ; Cleanup
    DllCall("gdiplus\GdipDisposeImage", "Ptr", pBitmap)
    DllCall("gdiplus\GdiplusShutdown", "Ptr", token)
}
```

- [ ] **Step 2: Test screen mode manually**

Open a terminal. Run:
```
"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe" console_bridge.ahk screen 1
```
Expected: outputs path like `C:\Users\...\AppData\Local\Temp\console_screen_1.png`. Open the PNG and verify it shows the terminal.

- [ ] **Step 3: Commit**

```bash
git add console_bridge.ahk
git commit -m "feat: add screenshot mode to AHK script"
```

---

### Task 4: Python AHK bridge wrapper

**Files:**
- Create: `ahk_bridge.py`

- [ ] **Step 1: Write ahk_bridge.py**

```python
import json
import subprocess
import os

# Path to AutoHotkey v2 executable
AHK_EXE = r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe"
SCRIPT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "console_bridge.ahk")


def _run_ahk(*args: str) -> str:
    result = subprocess.run(
        [AHK_EXE, SCRIPT_PATH, *args],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode != 0:
        raise RuntimeError(f"AHK error: {result.stdout}{result.stderr}")
    return result.stdout


def list_consoles() -> list[dict]:
    output = _run_ahk("list")
    return json.loads(output)


def paste_to_console(number: int, text: str) -> str:
    return _run_ahk("paste", str(number), text)


def screenshot_console(number: int) -> str:
    """Returns path to saved PNG screenshot."""
    return _run_ahk("screen", str(number)).strip()
```

- [ ] **Step 2: Quick smoke test**

Run: `python -c "import ahk_bridge; print(ahk_bridge.list_consoles())"`
Expected: prints list of terminal windows (or empty list if none open)

- [ ] **Step 3: Commit**

```bash
git add ahk_bridge.py
git commit -m "feat: add Python AHK bridge wrapper"
```

---

### Task 5: Telegram bot + FastAPI server

**Files:**
- Create: `bot.py`

- [ ] **Step 1: Write bot.py**

```python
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
curl -s -X POST http://localhost:8080/api/v1/send_message -H "Content-Type: application/json" -d '{{"text": "your message here"}}'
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
    # Start polling in background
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
```

- [ ] **Step 2: Test bot starts**

Run: `python bot.py`
Expected: uvicorn starts on port 8080, no errors in log. Bot responds to /start in Telegram.

- [ ] **Step 3: Test /consoles command**

In Telegram send `/consoles`. Expected: numbered list of open terminal windows.

- [ ] **Step 4: Test full flow**

1. `/select 1` in Telegram
2. Send any text message
3. Verify text appears in the terminal + Enter is pressed
4. In the terminal, Claude Code should eventually `curl` the endpoint
5. Verify the response appears in Telegram

- [ ] **Step 5: Test /screen command**

Send `/screen` in Telegram. Expected: screenshot of selected console appears as photo.

- [ ] **Step 6: Commit**

```bash
git add bot.py
git commit -m "feat: add Telegram bot with FastAPI endpoint"
```

---

### Task 6: End-to-end verification

- [ ] **Step 1: Start the server**

```bash
python bot.py
```

- [ ] **Step 2: Open a terminal with Claude Code running**

- [ ] **Step 3: In Telegram, run the full flow**

1. `/start`
2. `/consoles` — verify terminals listed
3. `/select 1`
4. `/screen` — verify screenshot
5. Send a prompt like "Say hello"
6. Verify prompt lands in Claude Code terminal
7. Verify Claude Code response comes back to Telegram via curl

- [ ] **Step 4: Test curl endpoint directly**

```bash
curl -X POST http://localhost:8080/api/v1/send_message -H "Content-Type: application/json" -d '{"text": "test from curl"}'
```
Expected: "test from curl" appears in Telegram chat.
