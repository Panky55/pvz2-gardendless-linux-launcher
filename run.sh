#!/usr/bin/env bash
set -euo pipefail
if [[ -n "${PVZ_INSTALL:-}" ]]; then
    PVZ_INSTALL=$(realpath -- "$PVZ_INSTALL")
fi
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
data=${PVZ_INSTALL:-$PWD}
if [[ ! -f "$data/game/renderer/index.html" ]]; then
    ./extract.py "$data/PvZ2_GE.Setup.0.16.44.exe" --output "$data/game"
fi
if [[ -n "${PVZ_INSTALL:-}" ]]; then
    if [[ ! -f "$data/audio.json" ]]; then
        node linux/audio-manifest.js
    fi
elif [[ ! -f linux/audio.json ]]; then
    python3 linux/audio.py
fi
if [[ -z "${ELECTRON:-}" ]]; then
    for candidate in electron43 electron /usr/bin/electron[0-9][0-9]; do
        if command -v "$candidate" >/dev/null; then
            ELECTRON=$candidate
            break
        fi
    done
fi
if [[ -z "${ELECTRON:-}" ]]; then
    echo 'Install Linux Electron or set ELECTRON to the Electron executable.' >&2
    exit 1
fi
unset ELECTRON_RUN_AS_NODE
exec "$ELECTRON" "$PWD/linux" "$@"
