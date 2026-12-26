#!/usr/bin/env python3
"""Put the music player into a finished Chinese disc, without a music file.

The player stays inactive until BGM/VOCAL.BIN is on the disc (has_music in player.c), so a music pack only
has to add that file. This is the last step of a release build, after tools/widescreen/build.py, because
the player's address depends on the widescreen segment.

Usage: builtin.py {original,best,sp} INPUT.iso OUTPUT.iso [--replace]
"""
from pathlib import Path
import argparse, hashlib, json, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
for folder in (HERE, TOOLS):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
from build_image import has_player, install_player, relocate_executable
from build_prebuilt import PREBUILT, check
from profiles import PROFILES
from special_disc.iso_relocation import verify_untouched
from srwz.iso9660 import member_map, scan_iso9660

GAMES = {'original': 'z', 'best': 'best', 'sp': 'sp'}
SINGLE_LAYER = 4_700_000_000


def members(path):
    return member_map(scan_iso9660(path))


def read(path, member):
    with path.open('rb') as source:
        source.seek(member.extent_lba * 2048)
        return source.read(member.size)


def verify(elf, table, edition, music):
    """Check a disc's executable (assemble_dual.Elf) and member table against the receipt."""
    player = music['player']
    if music['edition'] != edition or 'BGM/VOCAL.BIN' in table:
        raise ValueError('unexpected music file or edition')
    sites = {hex(address + 4 * i) for address, _, _ in PROFILES[GAMES[edition]]['hooks'] for i in (0, 1)}
    if not sites <= set(music['elf_words']):
        raise ValueError('music player hooks missing from the receipt')
    if any(elf.word(int(address, 16)) != value for address, value in music['elf_words'].items()):
        raise ValueError('music player ELF words differ')
    if hashlib.sha256(elf.get(player['address'], player['size'])).hexdigest() != player['sha256']:
        raise ValueError('music player differs')
    if [segment[5] for segment in elf.loads if segment[2] == player['address']] != [player['end'] - player['address']]:
        raise ValueError('music player reserve differs')


def build(edition, source, output, *, replace=False):
    from zh_hant.assemble_dual import Elf, disc_identity, publish
    if source.resolve() == output.resolve():
        raise ValueError('output aliases the input disc')
    if output.exists() and not replace:
        raise FileExistsError(output)
    check()
    game = GAMES[edition]
    table = members(source)
    if 'BGM/VOCAL.BIN' in table:
        raise ValueError('the disc already has a music file')
    original = read(source, table[PROFILES[game]['executable']])
    if has_player(original, game):
        raise ValueError('the disc already has a music player')
    executable, info = install_player(PREBUILT / game, original, game)
    payload = executable[-info['payload_bytes']:]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / 'image.iso'
        subprocess.run(['cp', '-c', str(source), str(staged)], check=True)
        record, _ = relocate_executable(staged, table, game, executable)
        verify_untouched(source, staged, record['touched_spans'])
        if staged.stat().st_size > SINGLE_LAYER:
            raise ValueError('the disc no longer fits a single layer')
        report = {'edition': edition, 'input': disc_identity(source), 'output': disc_identity(staged),
                  'elf_words': {hex(a): w for a, w in sorted(info['words'].items())},
                  'player': {'address': info['player_base'], 'size': len(payload), 'end': info['private_end'],
                             'sha256': hashlib.sha256(payload).hexdigest()}}
        final = members(staged)
        verify(Elf(read(staged, final[PROFILES[game]['executable']])), final, edition, report)
        receipt = Path(temp) / 'verified.json'
        receipt.write_text(json.dumps(report, indent=2) + '\n')
        publish(staged, output, receipt, output.with_suffix('.receipt.json'))
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('edition', choices=GAMES)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--replace', action='store_true')
    args = parser.parse_args()
    build(args.edition, args.source, args.output, replace=args.replace)
