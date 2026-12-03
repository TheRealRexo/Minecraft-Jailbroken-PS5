# Minecraft-Jailbroken-PS5

Homebrew app for jailbroken PS5s that runs **Minecraft Bedrock (Android)** via the Hydroid Android runtime.

## About

This is a homebrew package that wraps the official Minecraft Bedrock APK to run on a modded PS5. The APK is not included — you must provide your own `minecraft.apk` and place it in the `game/` folder.

## Features (v1.2.1)

- 🎮 Full Minecraft Bedrock Edition experience on PS5 with native DualSense controller support
- 🏆 **51 trophies** from PSNProfiles (bronze/silver/gold/platinum)
- 🔐 **Xbox Live Achievement Polling** — Detects Minecraft achievements via Xbox Live REST API (titleId `1739947436`)
- 📱 **QR Code Authentication** — Device-code OAuth flow with on-screen QR code (400×400px), no controller typing needed
- 🔄 **Automatic Trophy Sync** — Background poller checks for new achievements every 5 minutes
- 🛡️ **First-Sync Flood Protection** — Existing unlocks marked silently, only new achievements trigger popups
- 🌐 **LAN Multiplayer** — Multicast passthrough initialized automatically at startup; other devices join via same WiFi without any manual configuration
- 🖼️ Custom icon0.png and screenshots (pic0.dds, pic1.dds)
- 🎯 NativeActivity based engine (not Unity/cocos)
- 📦 **Zero APK Modifications** — Trophy detection works with vanilla Minecraft APK

## Installation

1. Jailbreak your PS5
2. Copy this entire folder to your PS5 storage (`/data/homebrew/`)
3. Launch the shadowmountplus payload to install the homebrew app
4. Put your own APK in `/data/homebrew/PPSA26385/game/minecraft.apk`
5. Launch the app from the home screen
6. **On first launch**: A QR code (`auth_qr.png`) will appear on screen
   - Scan with your phone or visit the URL shown
   - Sign in with your Microsoft/Xbox account
   - Authorization completes automatically
7. Achievements sync in the background; new unlocks trigger PS5 trophy popups
8. **LAN multiplayer works out of the box** — start a world with "Visible to LAN Players" ON, then other devices on the same WiFi can join from the 「Friends」tab → 「Available Games」

## File Structure

```
PPSA26385/
├── app/
│   ├── eboot.bin                    ← Hydroid Android runtime
│   ├── sce_module/libc.prx
│   ├── sce_sys/
│   │   ├── icon0.png                ← 1024×1024 home screen icon
│   │   ├── pic0.dds                 ← Store screenshot 1
│   │   └── pic1.dds                 ← Store screenshot 2
│   ├── param.json                   ← PS5 app metadata (PPSA26385, v1.2.1)
│   ├── trophy/                      ← Trophy definitions (51 entries)
│   ├── qr_encoder.py                ← Pure-Python QR code generator
│   ├── xbl_auth.py                  ← Xbox Live OAuth2 device-code flow
│   ├── xbl_poller.py                ← Achievement polling engine
│   ├── trophy_popup.py              ← PS5 overlay renderer
│   ├── trophy_launcher.py           ← Startup entry point (auto-runs on launch)
│   ├── android_network.py           ← LAN multicast + UDP passthrough initializer
│   ├── trophy_map.json              ← 51-entry trophy ↔ achievement mapping
│   └── trophy_map.py                ← JSON loader
├── data/
│   └── games/MinecraftPE/           ← Runtime data directory
│       ├── xbl_tokens.json          ← OAuth tokens (mode 600)
│       ├── trophy_cache.json        ← Achievement cache
│       ├── .auth_prompt.json        ← Device-code prompt state
│       ├── auth_qr.png              ← Generated QR code (400×400)
│       └── trophy_poller.pid        ← Background poller PID
├── game/
│   └── minecraft.apk                ← Your Minecraft APK here
├── single_game.txt                  ← Package name matcher (com.mojang.minecraftpe)
└── eboot.bin                        ← Hydroid Android runtime loader
```

## APK Compatibility

**This is the most common source of launch failures.** Hydroid requires a **single, unified APK** — it does not support split APKs or Play Store app bundles.

### ✅ What Works

| Requirement | Detail |
|---|---|
| **APK format** | Single `.apk` file (not split/apkset/bundle) |
| **Source** | Sideloaded from your Android device via `adb pull`, or downloaded as a full APK from a trusted mirror |
| **Minecraft version** | Any Bedrock Edition version works — Hydroid loads the APK dynamically at runtime |
| **Architecture** | `arm64-v8a` only — do not use `armeabi-v7a` (32-bit) APKs |

### ❌ What Does Not Work

| Issue | Symptom | Fix |
|---|---|---|
| **Split APK / App Bundle** | `no game entry point in the APK libraries` | Download a single universal APK instead |
| **Wrong architecture** | Crash on launch / native library load failure | Use an `arm64-v8a` build |
| **Corrupt or incomplete APK** | Extraction succeeds but runtime fails | Re-download and verify file size |

### How to Get a Compatible APK

1. On your Android device (with USB debugging enabled):
   ```bash
   adb pull /data/app/com.mojang.minecraftpe-*/base.apk ~/Downloads/minecraft.apk
   ```
2. Verify it's a single file (not a directory or `.apkm`/`.xapk` bundle):
   ```bash
   file ~/Downloads/minecraft.apk
   # Should say: Zip archive data, ...
   ```
3. Rename/copy to `game/minecraft.apk` inside the package folder.

### Troubleshooting: "no game entry point in the APK libraries"

If you see this error in `android.log` (typically around line 445), follow these steps:

```
# Check android.log for the exact error
tail -n 20 /data/homebrew/PPSA26385/android.log
```

1. **Confirm it's a single APK** — run `unzip -l minecraft.apk | head -5`. If you see `split-base`, `split-configs`, etc., it's a split bundle and will not work.
2. **Try a different Minecraft version** — any Bedrock edition works with Hydroid; if an issue occurs, try another build from your device.
3. **Verify the APK isn't corrupt** — re-download from your device or a known-good source.
4. **Check that `minecraft.apk` is in the right place** — it must be at `game/minecraft.apk` relative to the package root.

### LAN Multiplayer Not Showing Up?

LAN is fully automatic when the app starts. If friends can't see your world:

1. **Verify both devices are on the same WiFi network** — guest networks and AP isolation block multicast
2. **Check the game settings** — in Minecraft, go to Settings → Multiplayer and confirm「Multiplayer Game」is ON and「Visible to LAN Players」is ON
3. **Try the direct connect method** — on the friend's device, use 「Add Friends」→「Search by ID」and enter the PS5's local IP address followed by `:19132`

---

## Requirements

- Jailbroken PS5 (any firmware supported by the Hydroid runtime)
- Minecraft Bedrock Edition APK (`minecraft.apk`) — obtain from your own device or the Mojang website
- Internet connection for Xbox Live authentication and achievement polling
- Microsoft/Xbox account with Minecraft Bedrock achievements

## How It Works

### Authentication Flow
1. App requests a device code from Microsoft OAuth (`login.microsoftonline.com`)
2. Generates QR code (`auth_qr.png`) containing the authorization URL
3. User scans QR code with phone, signs in, and authorizes
4. App polls for token → exchanges for Xbox Live token → exchanges for XSTS token
5. Tokens cached to `xbl_tokens.json` (mode 600); refreshed automatically

### Achievement Polling
- Polls `achievements.xboxlive.com` every 5 minutes (configurable)
- Queries title ID `1739947436` (Minecraft Bedrock)
- Matches achievements to trophies via `trophy_map.json` (name-first + Xbox ID fallback)
- "Benchmaking" achievement aliased to `MINE_BRONZE_003`
- Platinum trophy derived locally when all 50 base trophies achieved
- New unlocks trigger PS5 native trophy popup via `trophy_popup.py`

### LAN Multiplayer
On startup, `android_network.py` binds a multicast socket on `255.65.0.1:19132` and sets up UDP port passthrough so Minecraft Bedrock's built-in LAN discovery works transparently. No router configuration or manual setup needed — just ensure both devices share the same local network.

## Configuration

Edit `data/games/MinecraftPE/launcher.txt`:
```
poll_trophies=true      # Enable/disable achievement polling
auth_required=true      # Require Xbox Live auth on launch
```

## License

GNU General Public License v3.0

## Credits

- **Hydroid** — Android runtime for PS5
- **Xbox Live REST API** — Achievement data source
- **TrueTrophies** — Trophy icon reference images
- **PS5 Homebrew Community** — Tooling and documentation
