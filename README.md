# Telegram-Claude Bridge

Remote control for Claude Code terminals via Telegram. Send prompts, get responses, take screenshots, browse files, launch new sessions — all from your phone.

## Setup

```bash
git clone <repo-url>
cd TelegramClaude
cp .env.template .env   # fill in your values
uv sync
uv run python bot.py
```

## Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Activate bot (required after each restart) |
| `/consoles` | List open terminals |
| `/select <N>` | Select terminal by number |
| `/screen [N]` | Screenshot terminal |
| `/create <path>` | Launch new Claude session in directory |
| `/close <N>` | Close terminal |
| `/files` | File browser |

Text and voice messages are forwarded to the selected terminal. Voice is transcribed via Whisper.

## Environment Variables

| Variable | Required | Default | Description |
|----------|:---:|---------|-------------|
| `BOT_TOKEN` | yes | — | Telegram Bot API token |
| `AHK_EXE` | no | `C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe` | Path to AutoHotkey v2 |
| `API_PORT` | no | `3847` | FastAPI server port |
| `WHISPER_MODEL` | no | `small` | faster-whisper model |
