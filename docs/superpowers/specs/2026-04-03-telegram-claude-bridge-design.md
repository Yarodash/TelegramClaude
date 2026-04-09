# Telegram-to-Claude-Code Bridge

## Summary

A system that lets the user send prompts to Claude Code terminal instances via Telegram, and receive responses back. Uses AutoHotkey to interact with terminal windows, and a local HTTP endpoint for Claude Code to send messages back via curl.

## Architecture

```
Telegram <-> Python (FastAPI + aiogram) <-> AHK script <-> Terminal with Claude Code
                  ^
                  └── HTTP endpoint /api/v1/send_message <- curl from Claude Code
```

Single Python process runs:
1. **FastAPI server** on `localhost:8080` — receives responses from Claude Code via curl
2. **Telegram bot** (aiogram, long polling) — receives commands from the user

**AHK script** (`console_bridge.ahk`) — invoked via `subprocess.run()`, handles:
- Listing all terminal windows
- Pasting text into a window + pressing Enter
- Taking screenshots of a window

## Telegram Bot Commands

- `/consoles` — scan and list all terminal windows (numbered)
- `/select <number>` — select active console (stored in memory)
- `/screen` or `/screen <number>` — screenshot of selected (or specified) console
- **Any text message** — treated as prompt, sent to selected console

## Prompt Injection

Each prompt sent to the terminal gets this appended:

```
<system>
When you need to communicate with the user (ask a question, report results, share information),
send it via: curl -X POST http://localhost:8080/api/v1/send_message -H "Content-Type: application/json" -d '{"text": "your message here"}'
Do your work as usual. Only use curl when you have something to tell or ask the user.
</system>
```

## HTTP Endpoint

- `POST /api/v1/send_message` — accepts `{"text": "..."}`, forwards to Telegram chat. Returns 200 OK.

## AutoHotkey Script

Single file `console_bridge.ahk`, called with CLI arguments:

```
AutoHotkey.exe console_bridge.ahk list                    -> JSON list of windows to stdout
AutoHotkey.exe console_bridge.ahk paste <number> <text>   -> paste text + Enter
AutoHotkey.exe console_bridge.ahk screen <number>         -> screenshot, outputs PNG path
```

**Window detection:**
- Searches for `CASCADIA_HOSTING_WINDOW_CLASS` (Windows Terminal) and `ConsoleWindowClass` (cmd/PowerShell)
- Numbers windows sequentially
- Extracts window title (usually contains directory path)

**Text pasting:**
- Activates target window
- Uses clipboard (`Clipboard := text` -> `Send ^v`) for reliability
- Presses Enter after paste

**Screenshot:**
- Activates window, captures via PrintWindow/WinCapture
- Saves PNG to `%TEMP%\console_screen_<number>.png`
- Outputs path to stdout

## File Structure

```
D:\TelegramClaude\
├── bot.py              # FastAPI + aiogram, entry point
├── ahk_bridge.py       # wrapper for AHK subprocess calls
├── console_bridge.ahk  # AutoHotkey script
├── requirements.txt    # aiogram, fastapi, uvicorn
```

## Tech Stack

- Python 3.12
- FastAPI + uvicorn (HTTP server)
- aiogram (Telegram bot, long polling)
- AutoHotkey v1 or v2 (window automation)

## Constraints

- Single user, no auth
- Bot token: provided by user (stored in config/env)
- Local-only: everything runs on the user's machine
