"""Local installer import and optional GitHub version checks for the Flatpak."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from extract import unpack_asar

APP_ID = 'org.pvzge.Launcher'
TESTED = '0.16.44-beta'
TESTED_SHA256 = 'b222a710c527680701c1198c37128d3d95e42c59dff572b7c1e897de96971621'
GAME_RELEASES = 'https://github.com/NanGarden31415926/PvZ2-Gardendless-GitHubLevels/releases'
LAUNCHER_VERSION = '0.1.0'
LAUNCHER_REPO = 'Panky55/pvz2-gardendless-linux-launcher'
DATA = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'gardendless'
HOST = Path(__file__).resolve().parent / 'linux'
ELECTRON = Path('/app/electron/electron')


def version_key(tag):
    match = re.fullmatch(r'[vV]?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)(?:[.-]?(\d+))?)?', tag, re.I)
    if not match:
        raise ValueError('Unrecognized version')
    major, minor, patch, stage, number = match.groups()
    return (int(major), int(minor), int(patch),
            ('alpha', 'beta', 'rc', 'stable').index((stage or 'stable').lower()), int(number or 0))


def untested_game(state):
    return state is not None and state['sha256'] != TESTED_SHA256


def check_launcher_updates():
    request = Request(f'https://api.github.com/repos/{LAUNCHER_REPO}/releases?per_page=100',
                      headers={'User-Agent': APP_ID, 'Accept': 'application/vnd.github+json'})
    try:
        with urlopen(request, timeout=12) as response:
            releases = json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError('Launcher releases are unavailable on GitHub.') from exc
        raise RuntimeError(f'Could not check launcher updates (HTTP {exc.code}).') from exc
    except OSError as exc:
        raise RuntimeError('Could not reach GitHub. Check your connection and try again.') from exc
    except ValueError as exc:
        raise RuntimeError('Could not read launcher releases from GitHub.') from exc
    return newest_launcher_release(releases, LAUNCHER_VERSION)


def newest_launcher_release(releases, current):
    best, result = version_key(current), None
    for release in releases:
        tag = release.get('tag_name', '')
        if release.get('draft') or release.get('prerelease'):
            continue
        if not re.fullmatch(r'[vV]?\d+\.\d+\.\d+', tag):
            continue
        if not any(a.get('name') == f'{APP_ID}.flatpak' for a in release.get('assets', [])):
            continue
        key = version_key(tag)
        if key > best:
            best, result = key, tag
    return result


def installer_hash(path):
    if not path.is_file() or path.suffix.lower() != '.exe':
        raise ValueError('Choose the Windows setup .exe file.')
    with path.open('rb') as stream:
        if stream.read(2) != b'MZ':
            raise ValueError('This file is not a Windows installer.')
        stream.seek(0)
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def extract_archive_member(source, member, destination, progress):
    try:
        listing = subprocess.run(['bsdtar', '-tvf', source, member], check=True,
                                 capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, 'stderr', '') or ''
        detail = detail.strip()[:250]
        raise ValueError(detail or f'Could not read {member} from the installer.') from exc
    size = None
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) >= 6 and fields[-1] == member:
            try:
                size = int(fields[-5])
            except ValueError:
                continue
            break
    if size is None or size <= 0:
        raise ValueError(f'Could not determine the size of {member} in the installer.')

    progress('Reading the game archive…', 0, size)
    result = subprocess.Popen(['bsdtar', '-xOf', source, member],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
    completed = 0
    last_reported = 0
    last_time = time.monotonic()
    report_step = max(1, size // 200)
    try:
        with destination.open('xb') as output:
            while chunk := result.stdout.read(1024 * 1024):
                output.write(chunk)
                completed += len(chunk)
                if completed - last_reported >= report_step:
                    now = time.monotonic()
                    if now - last_time >= 0.1 or completed >= size:
                        progress('Reading the game archive…', completed, size)
                        last_reported, last_time = completed, now
        error = result.stderr.read()
        returncode = result.wait()
    except BaseException:
        result.kill()
        result.communicate()
        raise
    if returncode or completed != size:
        detail = error.decode(errors='replace').strip()[:250]
        raise ValueError(detail or 'The game archive could not be read completely.')
    if last_reported != size:
        progress('Reading the game archive…', size, size)


def game_version(game):
    info = json.loads((game / 'app-info.json').read_text(encoding='utf-8'))
    version = info['Version']
    if '-' not in version:
        if info.get('IsAlpha'):
            version += '-alpha'
        elif info.get('IsBeta'):
            version += '-beta'
    version_key(version)
    return version


def installed(data=DATA):
    base = data / 'current'
    try:
        state = json.loads((base / 'install.json').read_text())
        if (state['version'] == game_version(base / 'game')
                and re.fullmatch('[a-f0-9]{64}', state['sha256'])
                and all((base / name).is_file() for name in
                        ['game/renderer/index.html', 'game/renderer.js', 'audio.json'])):
            return state
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return None


def install(path, digest, progress, data=DATA, electron=ELECTRON):
    data.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(data).free < 3 * 1024**3:
        raise OSError('Setup needs at least 3 GiB of free space.')
    with tempfile.TemporaryDirectory(dir=data, prefix='import-') as tmp:
        temp = Path(tmp)
        stage = temp / 'build'
        stage.mkdir()
        # Freeze the selected bytes before parsing, even for a mutable portal file.
        source = temp / 'setup.exe'
        progress('Preparing the installer…')
        shutil.copyfile(path, source)
        if installer_hash(source) != digest:
            raise ValueError('The installer changed during setup. Please select it again.')
        asar = temp / 'app.asar'
        # libarchive can read the embedded 7z directly. Only accept the ASAR on stdout.
        extract_archive_member(source, 'resources/app.asar', asar, progress)
        if asar.stat().st_size < 16:
            raise ValueError('No readable game archive found. Select the full PvZ2_GE.Setup installer.')
        source.unlink()
        progress('Extracting and verifying game files…')
        game = stage / 'game'
        count = unpack_asar(asar, game,
                            lambda completed, total: progress('Extracting and verifying game files…',
                                                              completed, total))
        asar.unlink()
        version = game_version(game)
        if not all((game / name).is_file() for name in ('renderer/index.html', 'renderer.js', 'renderer/src/settings.json')):
            raise ValueError('This build is missing required game files.')
        progress('Checking music and sound effects…')
        result = subprocess.run([electron, HOST / 'audio-manifest.js'], text=True, capture_output=True,
                                env=dict(os.environ, ELECTRON_RUN_AS_NODE='1', PVZ_INSTALL=str(stage)))
        if result.returncode:
            raise ValueError('Could not prepare audio. ' + result.stderr.strip()[:250])
        state = {'version': version, 'sha256': digest, 'files': count}
        (stage / 'install.json').write_text(json.dumps(state) + '\n')
        # Publish the complete game and its matching audio index in a single operation.
        current = data / 'current'
        old = current.resolve() if current.is_symlink() else None
        target = data / ('build-' + temp.name.removeprefix('import-'))
        stage.rename(target)
        link = temp / 'current'
        link.symlink_to(target.name, target_is_directory=True)
        link.replace(current)
        if old and old.parent == data and old.name.startswith('build-'):
            shutil.rmtree(old, ignore_errors=True)
        return state
