#!/usr/bin/env bash
# Exercise the installed bundle with only the specified installer and temporary data.
set -euo pipefail
installer=$(realpath -- "$1")
flatpak run --filesystem="$installer:ro" --command=python3 org.pvzge.Launcher - "$installer" <<'PY'
import os, sys, tempfile, subprocess, time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, '/app/host')
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(XDG_DATA_HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp)
    import launcher as ui
    from setup_game import *
    assert not Path('/app/host/game').exists()
    assert not (HOST / 'audio.json').exists()
    assert Path('/app/electron/version').read_text().strip() == '45.0.0'
    app = ui.Launcher()
    app.set_flags(ui.Gio.ApplicationFlags.NON_UNIQUE)
    app.register(None)
    def settle():
        loop = ui.GLib.MainLoop()
        deadline = time.monotonic() + 5
        def ready():
            if app.busy and time.monotonic() < deadline:
                return True
            loop.quit()
            return False
        ui.GLib.timeout_add(50, ready, priority=ui.GLib.PRIORITY_LOW)
        loop.run()
        assert not app.busy

    app.activate()
    settle()
    assert not app.launch.get_sensitive() and app.check.get_sensitive()
    assert not app.window.get_visible_dialog()
    with patch.object(ui, 'check_launcher_updates', return_value='v1.2.3') as check:
        app.check.emit('clicked')
        settle()
        check.assert_called_once_with()
    update = app.window.get_visible_dialog()
    assert update.get_extra_child().get_uri() == f'https://github.com/{LAUNCHER_REPO}/releases/tag/v1.2.3'
    assert app.link.get_uri() == f'{GAME_RELEASES}/tag/v{TESTED}'
    update.force_close()
    settle()
    path = Path(sys.argv[1])
    digest = installer_hash(path)
    assert digest == TESTED_SHA256
    app.confirm(path, '0' * 64)
    dialog = app.window.get_visible_dialog()
    assert dialog and dialog.get_default_response() == 'cancel'
    dialog.force_close()
    app.window.destroy()
    state = install(path, digest, lambda s: print(s, flush=True))
    print(state)
    app.activate()
    settle()
    assert app.launch.get_sensitive() and app.check.get_sensitive()
    assert not app.window.get_visible_dialog()
    app.window.destroy()
    record = DATA / 'current/install.json'
    record.write_text(json.dumps(dict(state, sha256='0' * 64)))
    with patch('setup_game.urlopen') as network:
        app.activate()
        settle()
        network.assert_not_called()
    warning = app.window.get_visible_dialog()
    assert warning and warning.get_heading() == 'Untested game build'
    warning.force_close()
    app.activate()
    app.refresh()
    settle()
    assert not app.window.get_visible_dialog()
    assert app.launch.get_sensitive() and app.check.get_sensitive()
    app.window.destroy()
    record.write_text(json.dumps(state))
    print('Launcher updates and startup warnings passed', flush=True)
    assert (DATA / 'current/game/icons/icon.png').read_bytes() == Path('/app/share/icons/hicolor/256x256/apps/org.pvzge.Launcher.png').read_bytes()
    subprocess.run([ELECTRON, HOST / 'check.js'], check=True,
                   env=dict(os.environ, ELECTRON_RUN_AS_NODE='1', PVZ_INSTALL=str(DATA / 'current')))
    ui.play('--smoke-test')
PY
