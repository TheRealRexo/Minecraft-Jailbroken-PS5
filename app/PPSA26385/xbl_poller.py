#!/usr/bin/env python3
"""
Xbox Live Achievement Poller for Minecraft Bedrock PS5 Homebrew

Polls achievements.xboxlive.com every 45-60 seconds while the game is active,
detects new unlocks, and triggers custom trophy popups.

Architecture:
  1. xbl_auth.py provides valid XBL tokens
  2. This module polls the REST API
  3. trophy_popup.py handles displaying the overlay
  4. trophy_cache.json stores the resolved Xbox ID → trophy ID mapping
"""

import json
import time
import urllib.request
import urllib.error
import ssl
import sys
import os
import threading
from pathlib import Path
from typing import Optional

# ── Paths ─────────────────────────────────────────────────────────────────────
APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data" / "games" / "MinecraftPE"
TOKEN_FILE = DATA_DIR / "xbl_tokens.json"
CACHE_FILE = DATA_DIR / "trophy_cache.json"
STATE_FILE = DATA_DIR / "last_achievements.json"
LOCK_FILE = DATA_DIR / ".poller.lock"

TROPHY_MAP_FILE = APP_DIR / "trophy_map.json"
GAME_ID = "MinecraftPE"

POLL_INTERVAL = 45   # seconds between polls
DEBUG_MODE = os.environ.get("MC_TROPHY_DEBUG", "0") == "1"


# ── SSL Helper ────────────────────────────────────────────────────────────────
def _ssl_ctx():
    ctx = ssl.create_default_context()
    ca_path = APP_DIR / "assets" / "certs" / "cacert.pem"
    if ca_path.exists():
        ctx.load_verify_locations(str(ca_path))
    return ctx


# ── Trophy Map Loader ─────────────────────────────────────────────────────────
class TrophyMap:
    """Load and manage the trophy mapping table."""

    def __init__(self):
        self.map: dict = {}
        self._name_to_id: dict[str, str] = {}
        self._load()

    def _load(self):
        data = json.loads(TROPHY_MAP_FILE.read_text())
        self.map = data["trophies"]
        # Build reverse lookup by normalized name
        for tid, t in self.map.items():
            if t.get("derived"):
                continue
            key = self._normalize(t["name"])
            self._name_to_id[key] = tid
            # Also register alias if present
            alias = t.get("xbox_alias")
            if alias:
                self._name_to_id[alias] = tid

    @staticmethod
    def _normalize(name: str) -> str:
        """Lowercase, strip, replace spaces with underscores for matching."""
        return name.lower().strip()

    def get_trophy(self, trophy_id: str) -> Optional[dict]:
        return self.map.get(trophy_id)

    def find_by_name(self, name: str) -> Optional[str]:
        """Find trophy ID by achievement display name (normalized)."""
        return self._name_to_id.get(self._normalize(name))

    def all_base_ids(self) -> list[str]:
        """Return IDs of non-derived trophies."""
        return [tid for tid, t in self.map.items() if not t.get("derived")]

    def total_base_count(self) -> int:
        return len([t for t in self.map.values() if not t.get("derived")])


# ── Cache Manager ─────────────────────────────────────────────────────────────
class TrophyCache:
    """Persist Xbox achievement ID ↔ trophy ID mappings and unlock state."""

    def __init__(self):
        self.cache: dict = {}       # xbox_id_str → trophy_id
        self.trophy_xuid: dict[str, str] = {}  # trophy_id → xbox_id (reverse)
        self.loaded = False
        self._load()

    def _load(self):
        if CACHE_FILE.exists():
            try:
                self.cache = json.loads(CACHE_FILE.read_text())
                self.trophy_xuid = {v: k for k, v in self.cache.items()}
                self.loaded = True
            except Exception:
                self.cache = {}
                self.trophy_xuid = {}

    def save(self):
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(self.cache, indent=2))

    def get_trophy_id(self, xbox_id: str) -> Optional[str]:
        """Lookup trophy ID by Xbox achievement numeric ID (as string)."""
        return self.cache.get(xbox_id)

    def get_xbox_id(self, trophy_id: str) -> Optional[str]:
        """Lookup Xbox ID by trophy ID."""
        return self.trophy_xuid.get(trophy_id)

    def register(self, xbox_id: str, trophy_id: str):
        """Store a new mapping."""
        self.cache[xbox_id] = trophy_id
        self.trophy_xuid[trophy_id] = xbox_id

    def contains(self, xbox_id: str) -> bool:
        return xbox_id in self.cache


# ── State Manager ─────────────────────────────────────────────────────────────
class UnlockState:
    """Track which achievements have been unlocked per-user."""

    def __init__(self):
        self.unlocked: set = set()   # trophy IDs
        self.first_sync: bool = True
        self._load()

    def _load(self):
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text())
                self.unlocked = set(data.get("unlocked", []))
                self.first_sync = False
            except Exception:
                pass

    def save(self):
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps({
            "unlocked": sorted(self.unlocked),
            "updated_at": int(time.time()),
        }, indent=2))

    def mark_unlocked(self, trophy_id: str):
        self.unlocked.add(trophy_id)
        self.save()

    def is_unlocked(self, trophy_id: str) -> bool:
        return trophy_id in self.unlocked


# ── Xbox Live API Client ──────────────────────────────────────────────────────
class XBLClient:
    """Thin wrapper around Xbox Live REST API calls."""

    def __init__(self, tokens: dict):
        self.tokens = tokens
        self.title_id = tokens.get("title_id", "1739947436")
        self.xuid = tokens.get("xuid", "")
        self.user_hash = tokens.get("user_hash", "")
        self.xsts_token = tokens.get("xsts_token", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"XBL3.0 x={self.user_hash};{self.xsts_token}",
            "x-xbl-contract-version": "2",
            "Accept-Language": "en-US",
        }

    def get_achievements(self) -> list[dict]:
        """
        Fetch all achievements for the authenticated user's Minecraft account.
        Returns list of dicts with keys: id, title, progressState, etc.
        """
        url = (
            f"https://achievements.xboxlive.com/users/xuid({self.xuid})/"
            f"achievements?titleId={self.title_id}&maxItems=200"
        )
        req = urllib.request.Request(url, method="GET")
        for k, v in self._headers().items():
            req.add_header(k, v)

        ctx = _ssl_ctx()
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("Achievements", [])

    def dump_achievements(self):
        """One-shot debug: print raw achievement JSON to stdout."""
        achvs = self.get_achievements()
        print(json.dumps(achvs, indent=2))
        return achvs


# ── Poller Core ───────────────────────────────────────────────────────────────
class TrophyPoller:
    """Main polling loop that detects new unlocks and fires callbacks."""

    def __init__(self):
        self.tmap = TrophyMap()
        self.cache = TrophyCache()
        self.state = UnlockState()
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._on_unlock_callbacks: list[callable] = []
        self._stop_event = threading.Event()

    def on_unlock(self, callback: callable):
        """Register a callback fired when a new trophy is unlocked."""
        self._on_unlock_callbacks.append(callback)

    def _fire_unlock(self, trophy_id: str, name: str, description: str, icon_file: str):
        t = self.tmap.get_trophy(trophy_id)
        for cb in self._on_unlock_callbacks:
            try:
                cb({
                    "trophy_id": trophy_id,
                    "name": name,
                    "description": description,
                    "icon": icon_file,
                    "type": t["type"] if t else "Bronze",
                })
            except Exception as e:
                if DEBUG_MODE:
                    print(f"[poller] callback error: {e}")

    def _resolve_xbox_id(self, achv: dict) -> Optional[str]:
        """Map an Xbox achievement to our trophy ID using cache or name fallback."""
        xbox_id = str(achv.get("id", ""))

        # 1. Try cached mapping first
        if self.cache.contains(xbox_id):
            return self.cache.get_trophy_id(xbox_id)

        # 2. Fallback: match by display name
        name = achv.get("title", "")
        if name:
            trophy_id = self.tmap.find_by_name(name)
            if trophy_id:
                self.cache.register(xbox_id, trophy_id)
                self.cache.save()
                return trophy_id

        if DEBUG_MODE:
            print(f"[poller] UNMATCHED achievement: id={xbox_id} name='{name}'")
        return None

    def _get_icon_file(self, trophy_id: str) -> str:
        """Return the icon filename for a trophy."""
        t = self.tmap.get_trophy(trophy_id)
        if not t:
            return ""
        tier = t["type"].lower()
        num = trophy_id.replace("MINE_", "").split("_")[1] if "_" in trophy_id else "001"
        return f"trophy_mine_{tier}_{num.zfill(3)}.png"

    def poll_once(self) -> list[dict]:
        """
        Perform one poll cycle. Returns list of newly unlocked trophies.
        """
        import importlib.util
        _app_dir = str(APP_DIR)
        _spec = importlib.util.spec_from_file_location("xbl_auth", f"{_app_dir}/xbl_auth.py")
        _xa = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_xa)
        tokens = _xa.ensure_valid_tokens()
        client = XBLClient(tokens)

        try:
            raw = client.get_achievements()
        except Exception as e:
            if DEBUG_MODE:
                print(f"[poller] API error: {e}")
            return []

        newly_unlocked = []

        for achv in raw:
            trophy_id = self._resolve_xbox_id(achv)
            if not trophy_id:
                continue

            state = achv.get("progressState", "")
            if state != "Achieved":
                continue

            if self.state.is_unlocked(trophy_id):
                continue  # Already tracked

            # New unlock!
            t = self.tmap.get_trophy(trophy_id)
            if t:
                icon = self._get_icon_file(trophy_id)
                newly_unlocked.append({
                    "trophy_id": trophy_id,
                    "name": t["name"],
                    "description": t["description"],
                    "icon": icon,
                    "type": t["type"],
                })
                self.state.mark_unlocked(trophy_id)

        # Check for Platinum condition
        all_base = self.tmap.all_base_ids()
        if all(tid in self.state.unlocked for tid in all_base):
            plat_id = "MINE_PLAT_001"
            if not self.state.is_unlocked(plat_id):
                t = self.tmap.get_trophy(plat_id)
                icon = self._get_icon_file(plat_id)
                newly_unlocked.append({
                    "trophy_id": plat_id,
                    "name": t["name"],
                    "description": t["description"],
                    "icon": icon,
                    "type": t["type"],
                })
                self.state.mark_unlocked(plat_id)

        # Save full achievement state for reference
        if DEBUG_MODE:
            STATE_FILE.write_text(json.dumps({
                "unlocked": sorted(self.state.unlocked),
                "raw_count": len(raw),
                "new_this_poll": len(newly_unlocked),
                "timestamp": int(time.time()),
            }, indent=2))

        return newly_unlocked

    def _run_loop(self):
        """Background polling loop."""
        if DEBUG_MODE:
            print("[poller] Started polling loop")

        while not self._stop_event.wait(0.1):
            if not self._is_game_active():
                time.sleep(POLL_INTERVAL)
                continue

            unlocks = self.poll_once()
            for u in unlocks:
                self._fire_unlock(
                    u["trophy_id"], u["name"], u["description"], u["icon"]
                )

            # Brief pause between poll cycles
            self._stop_event.wait(POLL_INTERVAL)

        if DEBUG_MODE:
            print("[poller] Stopped polling loop")

    def start(self):
        """Start the background poller thread."""
        if self.running:
            return
        self.running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Signal the poller to stop."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.running = False

    @staticmethod
    def _is_game_active() -> bool:
        """Check if Minecraft PE APK is currently running via Hydroid."""
        # Look for launcher.pid or process check
        pid_file = DATA_DIR / "game.pid"
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text().strip())
                # Check if process exists
                os.kill(pid, 0)
                return True
            except (ProcessLookupError, ValueError):
                return False
        # Fallback: check if launcher.txt exists and no .stopped marker
        launcher = DATA_DIR / "launcher.txt"
        stopped = DATA_DIR / ".game_stopped"
        return launcher.exists() and not stopped.exists()


# ── CLI Entry Point ───────────────────────────────────────────────────────────
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Minecraft PS5 Trophy Poller")
    parser.add_argument("--dump", action="store_true", help="Dump raw Xbox achievements (debug)")
    parser.add_argument("--once", action="store_true", help="Run a single poll and exit")
    parser.add_argument("--daemon", action="store_true", help="Run as background daemon")
    parser.add_argument("--clear-cache", action="store_true", help="Clear saved token/cache files")
    args = parser.parse_args()

    if args.clear_cache:
        for f in [TOKEN_FILE, CACHE_FILE, STATE_FILE]:
            if f.exists():
                f.unlink()
                print(f"Cleared {f}")
        return

    if args.dump:
        import importlib.util
        _spec = importlib.util.spec_from_file_location("xbl_auth", f"{str(APP_DIR)}/xbl_auth.py")
        _xa = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(_xa)
        tokens = _xa.ensure_valid_tokens()
        client = XBLClient(tokens)
        client.dump_achievements()
        return

    poller = TrophyPoller()

    def on_trophy_unlock(info: dict):
        print(f"\n🏆 NEW TROPHY UNLOCKED: {info['name']} [{info['type']}]\n")
        # In production, this would call sceKernelSendNotificationRequest

    poller.on_unlock(on_trophy_unlock)

    if args.once:
        result = poller.poll_once()
        print(f"Found {len(result)} new unlock(s):")
        for r in result:
            print(f"  • {r['name']} ({r['type']})")
        return

    if args.daemon:
        poller.start()
        print("Poller running in background (Ctrl+C to stop)...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nStopping poller...")
            poller.stop()
        return

    # Default: run once and show status
    result = poller.poll_once()
    total_unlocked = len(poller.state.unlocked)
    total_needed = poller.tmap.total_base_count() + 1  # +1 for platinum
    print(f"Trophies unlocked: {total_unlocked}/{total_needed}")
    print(f"New this session:  {len(result)}")
    for r in result:
        print(f"  🏆 {r['name']} ({r['type']})")


if __name__ == "__main__":
    main()
