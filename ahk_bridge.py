import json
import subprocess
import os

AHK_EXE = os.environ.get("AHK_EXE", r"C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe")
SCRIPT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "console_bridge.ahk")


def _run_ahk(*args: str) -> str:
    result = subprocess.run(
        [AHK_EXE, SCRIPT_PATH, *args],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(f"AHK error: {result.stdout.strip()} {result.stderr.strip()}")
    return result.stdout.strip()


def list_consoles() -> list[dict]:
    output = _run_ahk("list")
    return json.loads(output)


def paste_to_console(number: int, text: str) -> str:
    return _run_ahk("paste", str(number), text)


def screenshot_console(number: int) -> str:
    """Returns path to saved PNG screenshot."""
    return _run_ahk("screen", str(number))


def close_console(number: int) -> None:
    """Close a console window by number using AHK WinClose."""
    return _run_ahk("close", str(number))


def create_console(path: str) -> int | None:
    """Launch a new claude --dangerously-skip-permissions. Returns hwnd of new window or None."""
    import time
    before = {c["hwnd"] for c in list_consoles()}
    subprocess.Popen(
        f'start cmd /k "cd /d {path} && claude --dangerously-skip-permissions --chrome"',
        shell=True,
    )
    for _ in range(10):
        time.sleep(0.5)
        after = list_consoles()
        for c in after:
            if c["hwnd"] not in before:
                return c["hwnd"]
    return None
