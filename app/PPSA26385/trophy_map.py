#!/usr/bin/env python3
"""
Trophy map data loader — thin wrapper around trophy_map.json
Used by xbl_poller.py and trophy_popup.py.
"""

import json
from pathlib import Path

APP_DIR = Path(__file__).parent
MAP_FILE = APP_DIR / "trophy_map.json"


def load() -> dict:
    return json.loads(MAP_FILE.read_text())["trophies"]


def get(trophy_id: str) -> dict | None:
    return load().get(trophy_id)


def all_ids() -> list[str]:
    return list(load().keys())


def base_count() -> int:
    return len([t for t in load().values() if not t.get("derived")])
