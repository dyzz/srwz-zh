#!/usr/bin/env python3
"""Compile the player for every disc type into prebuilt/, the copy that release builds and the web tool use.

The PS2 toolchain is only needed here. prebuilt/manifest.json binds each payload to the sources it was
compiled from; check() refuses payloads that are older than the sources.

Usage: build_prebuilt.py [--toolchain work/toolchain/ps2dev] | --check
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse, hashlib, json, shutil, tempfile

HERE = Path(__file__).resolve().parent
PREBUILT = HERE / 'prebuilt'
# (game, file suffix): build_image.player_files picks the file that fits the disc's memory layout.
VARIANTS = [('sp', ''), ('sp', '-wide'), ('z', ''), ('best', '')]
SOURCES = ['player.c', 'seek.c', 'arena.c', 'hooks.S', 'payload.ld', 'compile_payload.py', 'upstream.lock.json',
           'iop/pcm.c', 'iop/imports.lst', 'iop/irx_imports.h', 'iop/Makefile']


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digests():
    from profiles import BEST_HOOK_RELOCATIONS, BEST_PLAYER_RELOCATIONS, Z_HOOK_RELOCATIONS, Z_PLAYER_RELOCATIONS
    addresses = [sorted(table.items()) for table in
                 (Z_PLAYER_RELOCATIONS, Z_HOOK_RELOCATIONS, BEST_PLAYER_RELOCATIONS, BEST_HOOK_RELOCATIONS)]
    return {**{name: digest(HERE / name) for name in SOURCES},
            'profiles.py addresses': hashlib.sha256(json.dumps(addresses).encode()).hexdigest()}


def payload_digests(root):
    return {name: digest(root / name) for game, suffix in VARIANTS
            for name in (f'{game}/payload{suffix}.bin', f'{game}/symbols{suffix}.txt')}


def check():
    manifest = json.loads((PREBUILT / 'manifest.json').read_text())
    changed = [name for name, value in source_digests().items() if manifest['sources'].get(name) != value]
    if changed:
        raise ValueError('Music player payloads are older than ' + ', '.join(changed) +
                         ': run tools/special_disc/vocal_bgm/build_prebuilt.py')
    if manifest['payloads'] != payload_digests(PREBUILT):
        raise ValueError('Music player payloads differ from prebuilt/manifest.json')
    return manifest


def build(toolchain):
    from bootstrap_tremor import ensure_tremor
    from compile_payload import compile_payload
    tremor = Path(ensure_tremor()).resolve()
    sources = source_digests()
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp).resolve()

        def one(variant):
            game, suffix = variant
            compile_payload(temp / (game + suffix), toolchain, tremor, temp / 'unused.ogg', game, wide_sp=bool(suffix))
        with ThreadPoolExecutor(len(VARIANTS)) as pool:
            list(pool.map(one, VARIANTS))
        if source_digests() != sources:
            raise ValueError('Player sources changed during the build')
        for game, suffix in VARIANTS:
            (PREBUILT / game).mkdir(parents=True, exist_ok=True)
            for name in (f'payload{suffix}.bin', f'symbols{suffix}.txt'):
                shutil.copyfile(temp / (game + suffix) / name.replace(suffix or '\0', ''), PREBUILT / game / name)
    (PREBUILT / 'manifest.json').write_text(
        json.dumps({'sources': sources, 'payloads': payload_digests(PREBUILT)}, indent=1) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--toolchain', type=Path, default=HERE.parents[2] / 'work/toolchain/ps2dev')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if not args.check:
        build(args.toolchain.resolve())
    print(json.dumps(check()['payloads'], indent=1))
