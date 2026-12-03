#!/usr/bin/env python3
"""
Trophy Popup Renderer for Minecraft Bedrock PS5 Homebrew

Displays custom trophy notification overlays on the PS5 home screen
when a new achievement is detected by the Xbox Live poller.

Uses SceSys notification APIs available through the Hydroid runtime.
"""

import json
import time
import subprocess
import sys
from pathlib import Path
from typing import Optional

# ── Paths ─────────────────────────────────────────────────────────────────────
APP_DIR = Path(__file__).parent
TROPHY_DIR = APP_DIR / "sce_sys" / "trophy" / "icons"
ICON_FILES = {
    "Platinum": "trophy_mine_plat_001.png",
    "Gold": "trophy_mine_gold_001.png",
    "Silver": "trophy_mine_silver_001.png",
    "Bronze": "trophy_mine_bronze_001.png",
}

# ── Configuration ─────────────────────────────────────────────────────────────
POPUP_DURATION = 10  # seconds
NOTIFICATION_ID_BASE = 1000
_current_id = NOTIFICATION_ID_BASE


# ── PS5 Notification Helpers ──────────────────────────────────────────────────
def send_notification(title: str, message: str, icon_path: str = "", sound: str = "trophy") -> int:
    """
    Send a PS5 system notification via sceKernelSendNotificationRequest.
    
    Args:
        title:     Short title (e.g., "Trophy Unlocked!")
        message:   Description text
        icon_path: Optional path to PNG icon for the notification
        sound:     Sound effect ("trophy", "none", etc.)
    
    Returns:
        Notification request ID (for tracking/canceling)
    """
    global _current_id
    nid = _current_id
    _current_id += 1

    params = {
        "type": "text_notification",
        "title": title,
        "message": message,
        "sound": sound,
    }

    if icon_path and Path(icon_path).exists():
        params["icon_path"] = str(icon_path)

    # Write params to a temp file that the C stub can read
    param_file = APP_DIR / ".notify_tmp.json"
    param_file.write_text(json.dumps(params, indent=2))
    param_file.write_text(f"{json.dumps(params)}")

    # Call the C import (injected by Hydroid at runtime)
    # In practice this calls: sceKernelSendNotificationRequest(nid, &params)
    try:
        # This will be called through the C binding layer
        # For now we write the trigger file; the C startup code reads it
        trigger_file = APP_DIR / ".notify_trigger.json"
        trigger_file.write_text(json.dumps({
            "id": nid,
            **params,
        }))
    except Exception as e:
        print(f"[popup] notification error: {e}")

    return nid


def play_trophy_sound():
    """Play the classic PS5 trophy sound via libdroid_game.so audio channel."""
    try:
        # hydroid has an audio event system; trigger the trophy sound
        sound_file = APP_DIR / "assets" / "sounds" / "trophy.ogg"
        if sound_file.exists():
            subprocess.Popen(["ffplay", "-nodisp", "-autoexit", str(sound_file)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def render_overlay(trophy_info: dict):
    """
    Render the full trophy popup overlay.
    
    trophy_info should contain:
        - trophy_id: str
        - name: str  
        - description: str
        - icon: str (filename in sce_sys/trophy/icons/)
        - type: str ("Platinum" | "Gold" | "Silver" | "Bronze")
    """
    trophy_type = trophy_info.get("type", "Bronze")
    trophy_name = trophy_info.get("name", "Unknown Trophy")
    trophy_desc = trophy_info.get("description", "")
    icon_filename = trophy_info.get("icon", "")

    # Resolve icon path
    if icon_filename:
        icon_path = TROPHY_DIR / icon_filename
    else:
        # Fallback to generic tier icon
        icon_path = TROPHY_DIR / ICON_FILES.get(trophy_type, "trophy_mine_bronze_001.png")

    if not icon_path.exists():
        icon_path = TROPHY_DIR / "trophy_mine_bronze_001.png"

    # Build overlay payload
    overlay = {
        "trophy_id": trophy_info.get("trophy_id", ""),
        "type": trophy_type,
        "name": trophy_name,
        "description": trophy_desc,
        "icon": str(icon_path),
        "duration_ms": POPUP_DURATION * 1000,
    }

    # Write overlay payload for the C renderer to consume
    overlay_file = APP_DIR / ".trophy_overlay.json"
    overlay_file.write_text(json.dumps(overlay, indent=2))

    # Trigger notification
    send_notification(
        title=f"🏆 {trophy_type} Trophy!",
        message=trophy_name,
        icon_path=str(icon_path),
        sound="trophy",
    )

    # Auto-clear overlay after duration
    time.sleep(POPUP_DURATION)
    clear_overlay()

    return overlay


def clear_overlay():
    """Remove any active overlay state."""
    for f in [APP_DIR / ".trophy_overlay.json", APP_DIR / ".notify_trigger.json"]:
        if f.exists():
            f.unlink()


def auto_handle_unlock(info: dict):
    """
    Main entry point — called by the poller when a new trophy unlocks.
    Handles both visual popup and tracking.
    """
    print(f"\n{'='*50}")
    print(f"🏆 TROPHY UNLOCKED")
    print(f"{'='*50}")
    print(f"  Type:    {info.get('type', '?')}")
    print(f"  Name:    {info.get('name', '?')}")
    print(f"  Detail:  {info.get('description', '?')}")
    print(f"  Icon:    {info.get('icon', '?')}")
    print(f"{'='*50}\n")

    render_overlay(info)


# ── CLI Standalone Tester ─────────────────────────────────────────────────────
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Test trophy popup rendering")
    parser.add_argument("--test", action="store_true", help="Show a test popup")
    parser.add_argument("--trophy-id", help="Specific trophy ID to test")
    parser.add_argument("--clear", action="store_true", help="Clear overlay state")
    args = parser.parse_args()

    if args.clear:
        clear_overlay()
        print("Overlay cleared.")
        return

    if args.test:
        from .trophy_map import TrophyMap
        tmap = TrophyMap()
        target = args.trophy_id or "MINE_GOLD_001"
        info = tmap.get_trophy(target)
        if info:
            auto_handle_unlock({
                "trophy_id": target,
                "type": info["type"],
                "name": info["name"],
                "description": info["description"],
                "icon": f"trophy_mine_{info['type'].lower()}_{target.split('_')[2]}.png",
            })
        else:
            print(f"Trophy {target} not found.")
        return

    print("Usage:")
    print("  python trophy_popup.py --test              # Show gold trophy test")
    print("  python trophy_popup.py --test --trophy-id MINE_SILVER_001")
    print("  python trophy_popup.py --clear             # Clear overlay state")


if __name__ == "__main__":
    main()
