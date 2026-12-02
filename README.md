# Minecraft-Jailbroken-PS5

This is a homebrew app for jailbroken PS5s that runs the **Minecraft Bedrock (Android)** port via the Hydroid Android runtime.

## About

This is a homebrew application that allows you to play Minecraft Bedrock Edition on a jailbroken PS5. It uses the official Minecraft PE APK wrapped with the Hydroid Android runtime to run on PS5 firmware.

## Features

- 🎮 Full Minecraft Bedrock Edition gameplay on PS5
- 🏆 Trophy support (51 trophies from PSNProfiles)
- 🖼️ Custom icon0.png and screenshots (pic0.dds, pic1.dds)
- 🎯 NativeActivity based engine (not Unity/cocos)

## Installation

1. Jailbreak your PS5 (firmware supported by Hydroid runtime)
2. Copy this entire folder to your PS5 storage (via USB or web flash method)
3. Ensure `app0/` or the Hydroid entry point is accessible from the PS5 home menu
4. Launch the app from the PS5 home screen

**Note:** The actual `minecraft.apk` file is NOT included in this repository — you must obtain your own copy of Minecraft Bedrock Edition and place it in the appropriate location for the Hydroid runtime to load.

## File Structure

```
Minecraft-Jailbroken-PS5/
├── app/
│   ├── eboot.bin          ← Hydroid Android runtime
│   ├── sce_module/libc.prx
│   ├── sce_sys/
│   │   ├── icon0.png      ← 512×512 home screen icon
│   │   ├── pic0.dds       ← Store screenshot 1
│   │   └── pic1.dds       ← Store screenshot 2
│   ├── param.json         ← PS5 app metadata (PPSA26385)
│   └── trophy/
│       ├── trophy00.trp   ← Trophy definitions (51 entries)
│       └── trophy/icons/  ← 51 real trophy icons from PSNProfiles
├── single_game.txt        ← Package name matcher (com.mojang.minecraftpe)
└── imports.txt
└── LICENSE                ← MIT license
```

## Requirements

- Jailbroken PS5 (any firmware supported by the Hydroid runtime)
- Minecraft Bedrock Edition APK (`minecraft.apk`) — must be placed in `app0/` or the runtime's APK directory

## Building / Deploying Locally

```
# Convert and deploy using your PS5 developer setup
# - Replace icons with minecraftlogo.jpeg (512×512 PNG)
# - Update param.json: titleId=PPSA26385, conceptId=26385
# - Trophy system needs real PSN registration for full functionality
```

## License

MIT License
