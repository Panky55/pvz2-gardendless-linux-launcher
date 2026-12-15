#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
id=org.pvzge.Launcher
version=45.0.0
archive=electron-v$version-linux-x64.zip
sha=22f6a10bd3f7fef987ddbb379d3375ce664ad0c98a9a50f80c89f1718a0c3e3a
mkdir -p .build dist
python3 -m py_compile launcher.py setup_game.py extract.py
if [[ ! -f .build/$archive ]]; then
    curl -fL --retry 3 -o ".build/$archive.part" "https://github.com/electron/electron/releases/download/v$version/$archive"
    mv ".build/$archive.part" ".build/$archive"
fi
echo "$sha  .build/$archive" | sha256sum --check
work=$(mktemp -d "$PWD/.build/work-XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
app=$work/app
# Only prebuilt components. No compilation or SDK is needed.
flatpak build-init --arch=x86_64 --base=org.electronjs.Electron2.BaseApp --base-version=26.08 \
    "$app" "$id" org.gnome.Platform org.gnome.Platform 51
prefix=$app/files
unzip -q ".build/$archive" -x chrome-sandbox -d "$prefix/electron"
install -Dm755 flatpak/gardendless "$prefix/bin/gardendless"
install -Dm644 flatpak/"$id.desktop" "$prefix/share/applications/$id.desktop"
install -Dm644 flatpak/"$id.png" "$prefix/share/icons/hicolor/256x256/apps/$id.png"
# Explicit list only. A developer checkout may contain an installer and full game.
install -Dm644 -t "$prefix/host" launcher.py setup_game.py extract.py
install -Dm644 -t "$prefix/host/linux" linux/{assets,audio-manifest,audio-server,check,docs,main,paths,preload,profile,smoke}.js linux/package.json
flatpak build-finish --command=gardendless --socket=wayland --socket=fallback-x11 --share=ipc \
    --device=dri --socket=pulseaudio --share=network --talk-name=org.freedesktop.Flatpak "$app"
flatpak build-export "$work/repo" "$app" stable
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    "$work/repo" "$work/$id.flatpak" "$id" stable
mv "$work/$id.flatpak" dist/
sha256sum "dist/$id.flatpak"
