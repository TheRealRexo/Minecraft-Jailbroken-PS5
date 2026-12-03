# Minecraft-Jailbroken-PS5

Homebrew app for jailbroken PS5s that runs **Minecraft Bedrock (Android)** via the Hydroid Android runtime.

## About

This is a homebrew package that wraps the official Minecraft Bedrock APK to run on a modded PS5. The APK is not included — you must provide your own `minecraft.apk` and place it in the `game/` folder.

## Features
- 🎮 Native controller support
- 🏆 51 trophies from PSNProfiles (bronze/silver/gold/platinum)
- ✅ Fully working Trophie Detection Sytem based on Minecraft/xbox achievement system
- 🖼️ Custom icon0.png and screenshots (pic0.dds, pic1.dds)
- 🎯 NativeActivity based engine (not Unity/cocos)

## Installation

1. Jailbreak your PS5
2. Copy this entire folder to your PS5 storage (/data/homebrew/)
3. Launch the shadowmountplus payload to install the homebrew app
4. Put your own apk in `/data/homebrew/PPSA26385/game/minecraft.apk`
5. Launch the app from the home screen

## File Structure

```
PPSA26385/
├── app/
│   ├── eboot.bin          ← Hydroid Android runtime
│   ├── sce_module/libc.prx
│   ├── sce_sys/
│   │   ├── icon0.png      ← 1024×1024 home screen icon
│   │   ├── pic0.dds       ← Store screenshot 1
│   │   └── pic1.dds       ← Store screenshot 2
│   ├── param.json         ← PS5 app metadata (PPSA26385)
│   └── trophy/            ← Trophy definitions (51 entries)
├── game/
│   └── minecraft.apk      ← Your Minecraft APK here
├── single_game.txt        ← Package name matcher (com.mojang.minecraftpe)
└── eboot.bin              ← Hydroid Android runtime loader
```

## Requirements

- Jailbroken PS5 (any firmware supported by the Hydroid runtime)
- Minecraft Bedrock Edition APK (`minecraft.apk`)

## License

GNU General Public License v3.0
