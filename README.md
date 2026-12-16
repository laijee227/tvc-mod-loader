# TvC Mod Loader

TvC Stars dropped, and I wanted to run some mods without manually putting everything into folders. So here's a mod loader.

This is AI slop — a vibe-coded hobby project. I'm not claiming to be a programmer or presenting this as professional software. I just wanted to make something useful for the community. The source is included, so feel free to suggest improvements. Have fun. AI assistance: OpenAI ChatGPT.

I'll keep updating it until somebody comes up with something better.

## Official project repository

This is the canonical public repository for TvC Mod Loader, its public source, documentation and validated releases.

## What it does

- Browse, download and import mods from [GameBanana](https://gamebanana.com/games/9832).
- Manage mods, textures, profiles and load order.
- Check conflicts and recover interrupted deployments.
- Apply mods and launch the game.
- Customise themes and typography.

## Getting started

Download the Windows x64 ZIP from Releases when available, extract it and run TvC Mod Loader.exe. Keep the data folder beside it. Install 7-Zip if you need RAR or 7z support. Close the game before applying mods.

This is an experimental, unsigned alpha. Use at your own risk, keep backups and report bugs. Linux support is planned for later. Optional diagnostics are local only and recording is off by default.

## Credits

Unofficial companion to [TvC Stars by ilesraider](https://github.com/kensaiken/TvC-Stars). Not affiliated with or endorsed by its creator, Capcom, Tatsunoko Production or Nintendo. No game files or TvC Stars runtime are distributed.

Earlier private builds used artwork obtained from [SteamDB](https://steamdb.info/). Credit belongs to the original artist and applicable rights holders. That artwork is not included in the public build because redistribution permission has not been verified.

## Build and package

Run build-windows.ps1, then run the virtual environment's Python with package-windows.py. The build and packaging scripts validate the executables and source archive.

## Licence

The original mod loader source is offered under the Zero-Clause BSD (0BSD) licence. No attribution is required. Third-party dependencies, game assets and trademarks are not covered by that licence.
