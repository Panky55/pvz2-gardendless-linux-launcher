# PvZ2 Gardendless for Linux

Unofficial Flatpak launcher for x86-64 Linux. Developed mainly due to the other launcher performing terrible on my nvidia gpu

## Setup

Check [Releases](https://github.com/Panky55/pvz2-gardendless-linux-launcher/releases) for current builds.

Install the Flatpak, then select [`PvZ2_GE.Setup.0.16.44.exe`](https://github.com/NanGarden31415926/PvZ2-Gardendless-GitHubLevels/releases/tag/v0.16.44-beta) under **Choose Installer**. Setup needs 3 GiB of free space.

## Playing offline

Press **F4** or **F11** for fullscreen. The community levels button opens local JSON files. Accounts, PvP, online levels, leaderboards and music pack management are unavailable.

## Saves and updates

Back up your saves before switching game versions. The Flatpak stores saves and settings in `~/.var/app/org.pvzge.Launcher/config/pvz2-ge-linux/Partitions/game/`.

Use **Replace** to switch game builds. The launcher warns you during setup and at startup if the installer’s SHA-256 hash differs from the [tested build](setup_game.py#L17).

**Check for Updates** looks for stable launcher releases on GitHub.

## Build the Flatpak

Requires Flatpak with Flathub enabled, Python 3, curl and unzip.

~~~sh
flatpak install --user flathub org.gnome.Platform//51
flatpak install --user --no-deps --no-related flathub org.electronjs.Electron2.BaseApp//26.08
./build-flatpak.sh
flatpak install --user ./dist/org.pvzge.Launcher.flatpak
flatpak run org.pvzge.Launcher
~~~

<details>
<summary>Development and tests</summary>

To run outside Flatpak, install Python 3, 7-Zip with NSIS support, Node.js and Electron. Put the installer next to `run.sh` and run `./run.sh`. Set `ELECTRON` to choose a specific executable or `PVZ_INSTALL` to use a separate directory for the installer and extracted files.

The native launcher keeps its saves in `~/.config/pvz2-ge-linux/Partitions/game/`. Run `node linux/check.js` after extraction to check the game files and audio index.

Run the unit tests with Python 3.11+ and bsdtar installed.

~~~sh
python3 -m unittest discover -s tests -v
~~~

The Flatpak smoke test uses a temporary profile to check setup, audio, profile renaming and the tutorial. Install the Flatpak first.

~~~sh
./tests/smoke-flatpak.sh ~/Downloads/PvZ2_GE.Setup.0.16.44.exe
~~~

</details>
