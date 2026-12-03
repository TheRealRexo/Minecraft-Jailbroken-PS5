# Minecraft Bedrock PS5 — Xbox Live Achievement Poller (v1.2.0)

Detects Minecraft Bedrock achievements via Xbox Live REST API and maps them to custom PS5 trophies.

## Architecture

```
Hydroid Launcher → trophy_launcher.py → xbl_poller.py → achievements.xboxlive.com
                                        ↓
                                   xbl_auth.py (OAuth2 + QR code)
                                        ↓
                                   trophy_popup.py (overlay)
                                        ↓
                               sce_sys/trophy/icons/*.png
```

## Files

| File | Purpose |
|------|---------|
| `qr_encoder.py` | Pure-Python QR code generator (zero dependencies, works offline) |
| `xbl_auth.py` | Microsoft OAuth2 device-code flow + QR code display + XBL token exchange |
| `xbl_poller.py` | Core polling engine with ID/name matching & state tracking |
| `trophy_popup.py` | Renders PS5-style trophy notification overlay |
| `trophy_map.py` | Thin wrapper over `trophy_map.json` data |
| `trophy_map.json` | 51-entry mapping table (Xbox IDs auto-populated on first sync) |
| `trophy_launcher.py` | Boot entry point — starts poller when game launches |

## v1.2.0 Changes

### New: QR Code Authentication
- On first launch, generates a **400×400 PNG QR code** of the Microsoft device-auth URL (with `user_code` pre-filled)
- Writes `data/games/MinecraftPE/.auth_prompt.json` for the PS5 overlay renderer
- ASCII fallback shown in terminal when running CLI tests (`--test-qr`)
- Auto-cleans `auth_qr.png` and `.auth_prompt.json` on success or expiry
- Zero external dependencies — bundled pure-Python QR encoder

### Version Bump
- `param.json`: `masterVersion` → `01.12`, `contentVersion` → `01.012.001`

## Data Directory (runtime-created)

All files are written to `data/games/MinecraftPE/`:

| File | Purpose |
|------|---------|
| `xbl_tokens.json` | Saved OAuth/XBL tokens (created after first auth, mode 600) |
| `auth_qr.png` | Active QR code during login (auto-deleted after auth) |
| `.auth_prompt.json` | Auth prompt JSON for PS5 overlay renderer |
| `trophy_cache.json` | Resolved Xbox ID ↔ trophy ID mappings |
| `last_achievements.json` | Full achievement state dump (debug) |
| `.notify_trigger.json` | Active notification payload for renderer |
| `.trophy_overlay.json` | Overlay state for PS5 display |
| `trophy_poller.pid` | Our process ID for lifecycle management |

## Auth Flow (one-time per account)

1. First launch: **QR code appears on screen** (also shown as ASCII in terminals)
2. User scans QR with phone camera → opens Microsoft login page with code pre-filled
3. MS returns access_token → chained to XSTS token + XUID
4. Tokens saved to `xbl_tokens.json` (mode 600)
5. Future launches reuse tokens automatically (~1 hour TTL, refreshed silently)
6. QR artifacts (`auth_qr.png`, `.auth_prompt.json`) deleted on success

## Polling Logic

- Interval: **45 seconds** (configurable via `POLL_INTERVAL` in `xbl_poller.py`)
- Only polls while game APK is active (detected via `launcher.txt` / PID check)
- Match priority: cached Xbox ID → normalized display name ("Benchmaking" alias handled)
- On first sync: marks all existing unlocks silently (no popup spam)
- Platinum: derived from detecting all 50 base trophies unlocked

## Debug Mode

Set `MC_TROPHY_DEBUG=1` env var to enable verbose logging:
```bash
MC_TROPHY_DEBUG=1 python3 trophy_launcher.py
```

Or use CLI helpers:
```bash
python3 xbl_poller.py --dump           # Print raw Xbox achievements JSON
python3 xbl_poller.py --once           # Single poll, show results
python3 xbl_poller.py --clear-cache    # Remove saved tokens/cache
python3 xbl_auth.py --test-qr          # Generate test QR code (no network needed)
```
