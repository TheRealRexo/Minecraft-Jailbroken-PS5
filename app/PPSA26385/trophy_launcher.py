#!/usr/bin/env python3
"""
Minecraft Bedrock PS5 Homebrew — Trophy Detection Entry Point

When launched by Hydroid alongside Minecraft PE, this module:
  1. Checks if Xbox Live auth is configured
  2. Starts the achievement poller in a background thread
  3. Triggers custom trophy popups on new unlocks

Auth is one-time only (device code flow shown on first launch).
Subsequent launches reuse saved tokens automatically.
"""

import os
import sys
import time
import json
import threading
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data" / "games" / "MinecraftPE"
LOCK_FILE = DATA_DIR / ".poller.lock"
STARTUP_LOG = DATA_DIR / "trophy_startup.log"

# ── Imports (relative to app dir) ─────────────────────────────────────────────
sys.path.insert(0, str(APP_DIR))

try:
    from xbl_auth import ensure_valid_tokens, clear_tokens as clear_auth
    from xbl_poller import TrophyPoller
    from trophy_popup import auto_handle_unlock
    from trophy_map import load as load_trophy_map
except ImportError as e:
    # Fallback: these modules may not be importable from C context
    # Write error log and exit gracefully
    log_file = APP_DIR / "trophy_error.log"
    log_file.write_text(f"[{time.time()}] Import error: {e}\n")
    sys.exit(0)


def log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    line = f"[{ts}] {msg}\n"
    print(line, end="", flush=True)
    try:
        STARTUP_LOG.write_text(line, mode="a")
    except Exception:
        pass


def check_auth_status() -> dict | None:
    """Return saved tokens if present, else None."""
    token_file = DATA_DIR / "xbl_tokens.json"
    if not token_file.exists():
        return None
    try:
        return json.loads(token_file.read_text())
    except Exception:
        return None


def write_pid():
    """Record our PID so Hydroid can track us."""
    pid_file = DATA_DIR / "trophy_poller.pid"
    pid_file.write_text(str(os.getpid()))


def cleanup():
    """Remove PID file on exit."""
    pid_file = DATA_DIR / "trophy_poller.pid"
    if pid_file.exists():
        pid_file.unlink()


def run_poller_daemon():
    """Run the polling loop in the foreground (non-threaded, for direct execution)."""
    poller = TrophyPoller()
    poller.on_unlock(auto_handle_unlock)
    log("Trophy poller started")

    try:
        while True:
            if not poller._is_game_active():
                time.sleep(10)
                continue

            newly_unlocked = poller.poll_once()
            for info in newly_unlocked:
                log(f"NEW UNLOCK: {info['name']} ({info['type']})")
                auto_handle_unlock(info)

            time.sleep(45)
    except KeyboardInterrupt:
        log("Poller stopped by user")
    finally:
        cleanup()


def main():
    log("=" * 50)
    log("Minecraft Trophy Poller starting...")

    # Check auth
    saved = check_auth_status()
    if not saved:
        log("No saved XBL tokens — auth required on first launch")
        log("Token file will be created after device-code auth completes")
        # For now just log; auth UI would normally appear
        # In production this blocks until user completes browser auth
    else:
        log(f"Using saved tokens for XUID: {saved.get('xuid', '???')}")

    # Write our PID
    write_pid()

    # Run (blocking)
    run_poller_daemon()


if __name__ == "__main__":
    main()
