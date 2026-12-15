"""Rebuild linux/audio.json from the extracted encrypted desktop manifest.

The manifest key and AES-GCM payload are shipped in the extracted game files.
The small Node helper performs the decryption with the standard-library crypto
implementation, so no package installation or Windows runtime is needed.
"""

import shutil
import subprocess

import json
from pathlib import Path
import re
import sys

GAME = Path(__file__).resolve().parent.parent / 'game'
HELPER = Path(__file__).with_name('audio-manifest.js')

# Match the names used by the renderer and MusicFeatures. Numbered variants
# share an event unless the game explicitly selects each variant itself.
EVENTS = {
    'Music_Beach_MG': 'Big Wave Beach - Minigame',
    'Music_Cowboy_MG': 'Wild West - Minigame',
    'Music_Sky_LEAVE': 'LEAVE_Sky',
    'Game_PlantEvolve': 'plant_evolve',
    'Game_PlantUnevolve': 'plant_unevolve',
    'Game_SandStormWarn': 'sandstormWarn',
    'Game_ZombossHPRising': r'zombossHPRising[12]',
    'UI_Tick_0': 'tick_0',
    'UI_Tick_1': 'tick_1',
    'Plant_Lotorpedo_Launch': r'Launching a torpedo from a ship \(under water\)',
    'Plant_SnapDragon_Flap': r'Flap[01]',
    'Plant_DarkMatterDragonfruit_RayEndSay': 'ray_end_say_0',
    'Plant_DarkMatterDragonfruit_RayStartSay': 'ray_start_say_0',
    'Plant_DarkMatterDragonfruit_ChargeSay': r'charge_say_[01]',
    'Zombie_Birthday_Gargantuar_Blow': 'blow',
    'Zombie_Birthday_Gargantuar_BlowEnd': 'blow_end',
    'Zombie_Dino_Gargantuar_Smash': r'ZOMBIE_DINO_GARGANTUAR \(636021814\)',
    'Zombie_Future_Gargantuar_RayEnd': 'RayEnd',
    'Zombie_Future_Gargantuar_RayLoop': 'RayLoop',
    'Zombie_Future_Gargantuar_RayStart': 'RayStart',
    'Zombie_Kongfu_Bronze_SmashStrong': r'smash_strong[01]',
    'Zombie_Kongfu_Bronze_SwingStrong': r'swing_strong[012]',
    'Zombie_Modern_Newspaper_Read': r'Read[0-3]',
    'Zombie_Modern_Newspaper_SpeedUp': r'SpeedUp[0-2]',
    'Zombie_Pirate_Basic_Groan': r'groan_pirate[0-9]+',
    'Zombie_Sky_Gargantuar_DrillLoop': 'drill_lp',
    'Zombie_Sky_Gargantuar_DrillOff': 'drill_off',
    'Zombie_Sky_Gargantuar_DrillOn': 'drill_on',
}


def syncsafe(data):
    value = 0
    for byte in data:
        value = (value << 7) | (byte & 127)
    return value


def read_title(path):
    """Read the title from the ID3v2.3 and v2.4 headers used in this build."""
    with path.open('rb') as file:
        header = file.read(10)
        if header[:4] not in (b'ID3\x03', b'ID3\x04') or header[5] != 0:
            return ''
        tag = file.read(min(syncsafe(header[6:]), 65536))
    while len(tag) >= 10 and tag[0]:
        size = syncsafe(tag[4:8]) if header[3] == 4 else int.from_bytes(tag[4:8], 'big')
        if size > len(tag) - 10:
            break
        if tag[:4] == b'TIT2' and size > 1 and tag[10] < 4:
            encoding = ('latin1', 'utf-16', 'utf-16be', 'utf-8')[tag[10]]
            return tag[11:10 + size].decode(encoding, errors='replace').rstrip('\0')
        tag = tag[10 + size:]
    return ''


def main():
    node = shutil.which('node')
    if node:
        result = subprocess.run([node, str(HELPER)], check=False)
        raise SystemExit(result.returncode)
    print('node is required to decrypt the extracted audio manifest', file=sys.stderr)
    raise SystemExit(1)


def rebuild_readable_fallback():
    """Retained for older payloads that do not include audio-manifest.enc."""
    titles = {path.relative_to(GAME).as_posix(): read_title(path)
              for path in sorted((GAME / 'audio-obfuscated').glob('*/*.mp3'))}
    manifest = {}
    count = 0
    for event, pattern in EVENTS.items():
        matches = [path for path, title in titles.items() if re.fullmatch(pattern, title)]
        if not matches:
            raise SystemExit(f'Missing audio for {event}. Check that the correct build is extracted.')
        count += len(matches)
        manifest[event] = matches[0] if len(matches) == 1 else matches
    Path(__file__).with_suffix('.json').write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'Mapped {count} of {len(titles)} external sound files to {len(manifest)} events.')


if __name__ == '__main__':
    if (GAME / 'audio-obfuscated' / 'audio-manifest.enc').is_file() and (GAME / 'manifest-key.jsc').is_file():
        main()
    else:
        rebuild_readable_fallback()
