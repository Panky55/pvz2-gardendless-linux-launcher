import io
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import setup_game as game
from extract import unpack_asar


def release(tag, asset='org.pvzge.Launcher.flatpak', **extra):
    return dict(tag_name=tag, assets=[{'name': asset}], **extra)


def make_asar(files):
    entries = {}
    payload = bytearray()
    for name, content in files.items():
        entries[name] = {
            'size': len(content),
            'offset': str(len(payload)),
            'integrity': {'algorithm': 'SHA256', 'hash': hashlib.sha256(content).hexdigest()},
        }
        payload.extend(content)
    header = json.dumps({'files': entries}, separators=(',', ':')).encode()
    padding = (-len(header)) % 4
    payload_size = 4 + len(header) + padding
    return (struct.pack('<4I', 4, payload_size + 4, payload_size, len(header)) + header
            + b'\0' * padding + payload)


class SetupTests(unittest.TestCase):
    @patch('setup_game.subprocess.run')
    def test_archive_member_size(self, run):
        run.return_value.stdout = '-rw-r--r--  0 0 0 1024 Dec 31 1969 resources/app.asar\n'
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'test.asar'
            progress = []
            with patch('setup_game.subprocess.Popen') as popen:
                process = popen.return_value
                process.stdout.read.side_effect = [b'a' * 1024, b'']
                process.stderr.read.return_value = b''
                process.wait.return_value = 0
                game.extract_archive_member(Path('installer.exe'), 'resources/app.asar', destination,
                                            lambda *values: progress.append(values))
            run.assert_called_once_with(['bsdtar', '-tvf', Path('installer.exe'), 'resources/app.asar'],
                                        check=True, capture_output=True, text=True)
            self.assertEqual(destination.stat().st_size, 1024)
            self.assertEqual(progress[0], ('Reading the game archive…', 0, 1024))
            self.assertEqual(progress[-1], ('Reading the game archive…', 1024, 1024))

    def test_asar_extraction_reports_byte_progress(self):
        files = {'first.bin': b'a' * 150_000, 'second.bin': b'b' * 80_000}
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            archive = base / 'test.asar'
            archive.write_bytes(make_asar(files))
            updates = []
            count = unpack_asar(archive, base / 'game', lambda done, total: updates.append((done, total)))
            expected = sum(map(len, files.values()))
            self.assertEqual(count, len(files))
            self.assertTrue(updates)
            self.assertEqual(updates[0], (0, expected))
            self.assertEqual(updates[-1], (expected, expected))
            self.assertEqual([done for done, _ in updates], sorted(done for done, _ in updates))
            for name, content in files.items():
                self.assertEqual((base / 'game' / name).read_bytes(), content)

    @patch('setup_game.urlopen')
    @patch('setup_game.LAUNCHER_VERSION', '0.1.0')
    def test_launcher_updates(self, fetch):
        fetch.return_value = io.BytesIO(json.dumps([
            release('v0.10.0'), release('0.2.0'), release('invalid'),
            release('v2.0.0', prerelease=True), release('v2.0.1', draft=True),
            release('v3.0.0-beta'), release('v4.0.0', 'PvZ2_GE.Setup.0.16.44.exe'),
        ]).encode())
        self.assertEqual(game.check_launcher_updates(), 'v0.10.0')
        fetch.assert_called_once()
        self.assertEqual(fetch.call_args.args[0].full_url,
                         'https://api.github.com/repos/Panky55/pvz2-gardendless-linux-launcher/releases?per_page=100')

    def test_no_launcher_update(self):
        self.assertIsNone(game.newest_launcher_release([], '0.1.0'))
        tags = [release('v0.1.0'), release('v0.0.9')]
        self.assertIsNone(game.newest_launcher_release(tags, '0.1.0'))

    @patch('setup_game.urlopen')
    def test_launcher_releases_unavailable(self, fetch):
        fetch.side_effect = HTTPError('url', 404, 'Not Found', {}, None)
        with self.assertRaisesRegex(RuntimeError, 'unavailable'):
            game.check_launcher_updates()
        fetch.side_effect = TimeoutError()
        with self.assertRaisesRegex(RuntimeError, 'Could not reach GitHub'):
            game.check_launcher_updates()

    @patch('setup_game.urlopen')
    def test_game_check_uses_only_saved_hash(self, fetch):
        self.assertFalse(game.untested_game(None))
        self.assertFalse(game.untested_game(dict(version=game.TESTED, sha256=game.TESTED_SHA256)))
        for version in (game.TESTED, '0.1.0', '1.0.0'):
            self.assertTrue(game.untested_game(dict(version=version, sha256='0' * 64)))
        fetch.assert_not_called()

    def test_stable_and_beta_order(self):
        self.assertGreater(game.version_key('v0.16.42'), game.version_key('v0.16.42-beta'))
        self.assertGreater(game.version_key('v0.16.42-beta.10'), game.version_key('0.16.42-beta.2'))

    def test_bad_replacement_keeps_current(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            current = data / 'build-previous'
            (current / 'game/renderer').mkdir(parents=True)
            (current / 'game/renderer/index.html').touch()
            (current / 'game/renderer.js').touch()
            (current / 'audio.json').write_text('{}')
            (current / 'game/app-info.json').write_text('{"Version":"0.16.40","IsBeta":true}')
            state = dict(version='0.16.40-beta', sha256='0' * 64)
            (current / 'install.json').write_text(json.dumps(state))
            (data / 'current').symlink_to(current.name)
            invalid = data / 'invalid.exe'
            invalid.write_bytes(b'MZbroken')
            with self.assertRaises(ValueError):
                game.install(invalid, game.installer_hash(invalid), lambda *_: None, data=data)
            self.assertEqual(game.installed(data), state)
            self.assertEqual(list(data.glob('import-*')), [])
            (current / 'audio.json').unlink()
            self.assertIsNone(game.installed(data))
