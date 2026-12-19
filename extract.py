#!/usr/bin/env python3
"""Extract PvZ2 GE's Electron application without launching the Windows installer."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time


ROOT = Path(__file__).resolve().parent


def extract_member(seven_zip, archive, member, destination):
    # Only write to our chosen path, regardless of filenames stored by the installer.
    with destination.open('xb') as output:
        subprocess.run([seven_zip, 'x', '-so', '-spd', '--', str(archive.resolve()), member],
                       check=True, stdout=output, stdin=subprocess.DEVNULL)
    if not destination.stat().st_size:
        raise ValueError(f'Missing or empty {member} in {archive.name}')


def unpack_asar(archive, destination, progress=None):
    length = archive.stat().st_size
    with archive.open('rb') as stream:
        # The first pickle holds the byte length of the second, a JSON string pickle.
        tag, header, payload, size = struct.unpack('<4I', stream.read(16))
        start = 8 + header
        if (tag != 4 or header != payload + 4 or not 0 <= payload - 4 - size <= 3
                or start > length or size > 64 * 1024 * 1024):
            raise ValueError('Invalid or oversized ASAR header')
        tree = json.loads(stream.read(size))

        def total_size(entries):
            return sum(total_size(entry['files']) if 'files' in entry else int(entry['size'])
                       for entry in entries.values())

        total = total_size(tree['files'])
        completed = 0
        last_reported = 0
        last_time = time.monotonic()
        report_step = max(1, total // 200)
        if progress:
            progress(0, total)

        def unpack(folder, entries):
            nonlocal completed, last_reported, last_time
            count = 0
            folder.mkdir()
            for name, entry in entries.items():
                if (name in ('', '.', '..') or '/' in name or '\\' in name or '\x00' in name
                        or 'link' in entry or entry.get('unpacked')):
                    raise ValueError(f'Unsupported ASAR entry {name!r}')
                path = folder / name
                if 'files' in entry:
                    count += unpack(path, entry['files'])
                    continue

                offset, remaining = int(entry['offset']), entry['size']
                if offset < 0 or remaining < 0 or start + offset + remaining > length:
                    raise ValueError(f'Invalid ASAR range for {path}')
                stream.seek(start + offset)
                digest = hashlib.sha256()
                with path.open('xb') as output:
                    while remaining:
                        chunk = stream.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            raise ValueError(f'Truncated ASAR file {path}')
                        digest.update(chunk)
                        output.write(chunk)
                        completed += len(chunk)
                        remaining -= len(chunk)
                        if progress and completed - last_reported >= report_step:
                            now = time.monotonic()
                            if now - last_time >= 0.1 or completed == total:
                                progress(completed, total)
                                last_reported = completed
                                last_time = now
                integrity = entry['integrity']
                if integrity['algorithm'] != 'SHA256' or digest.hexdigest() != integrity['hash']:
                    raise ValueError(f'SHA-256 verification failed for {path}')
                count += 1
            return count

        count = unpack(destination, tree['files'])
        if progress and last_reported != total:
            progress(total, total)
        return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('installer', type=Path, nargs='?', default=ROOT / 'PvZ2_GE.Setup.0.16.44.exe')
    parser.add_argument('-o', '--output', type=Path, default=ROOT / 'game',
                        help='new output directory (defaults to game next to this script)')
    args = parser.parse_args()
    seven_zip = shutil.which('7z') or shutil.which('7zz')
    if not seven_zip:
        parser.error('Install 7-Zip with NSIS support (7z or 7zz)')
    if not args.installer.is_file():
        parser.error(f'Installer not found at {args.installer}')
    dest = args.output
    if dest.exists() or dest.is_symlink():
        parser.error(f'{dest} already exists. Choose a new directory with --output')
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.pvz2-') as temp:
            nested = Path(temp) / 'app-64.7z'
            asar = Path(temp) / 'app.asar'
            stage = Path(temp) / 'game'
            print('Reading the installer and application archives...', flush=True)
            extract_member(seven_zip, args.installer, '$PLUGINSDIR/app-64.7z', nested)
            extract_member(seven_zip, nested, 'resources/app.asar', asar)
            nested.unlink()
            count = unpack_asar(asar, stage)
            if not (stage / 'renderer/index.html').is_file():
                raise ValueError('Missing renderer/index.html')
            if dest.exists() or dest.is_symlink():
                raise FileExistsError(f'{dest} already exists')
            stage.rename(dest)
    except (OSError, ValueError, KeyError, TypeError, struct.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Extraction failed ({exc})\n')
    print(f'Extracted and verified {count:,} files in {dest}')


if __name__ == '__main__':
    main()
