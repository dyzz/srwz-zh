"""Music install and update on widescreen discs, driven through synthetic executables."""
import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
VOCAL = ROOT / 'tools/special_disc/vocal_bgm'
sys.path[:0] = [str(ROOT / 'tools'), str(VOCAL)]
import build_image as bi  # noqa: E402
import container  # noqa: E402
from profiles import PROFILES  # noqa: E402
from special_disc import iso_relocation  # noqa: E402
from srwz import iso9660  # noqa: E402

STOCK = {'sp': 0x81C600, 'best': 0x78A500, 'z': 0x789D00}
# Heap start before the widescreen builder runs, also the widescreen segment's address.
CHINESE = {'sp': 0x8C0000, 'best': 0x7A0000, 'z': 0x7A0000}
LOW_WORDS = {'sp': (0x1001D8, 0x141100), 'best': (0x1001D8, 0x140650), 'z': (0x1001D8, 0x140650)}
TEXT, TEXT_SIZE = 0x100000, 0x360000
CAPACITY = 1 << 20


def heap_values(game, end):
    """Independent copy of what tools/widescreen/build.py leaves in the executable."""
    pointer = bi.heap_addresses(game)[-1]
    his = (0x1001D0, 0x1410F4 if game == 'sp' else 0x140644)
    values = {pointer: end + 0x10000 if game == 'sp' else end}
    for hi, lo in zip(his, LOW_WORDS[game]):
        values[hi] = 0x3C040000 | (end + 0x8000) >> 16
        values[lo] = 0x24840000 | end & 0xFFFF
    return values


def executable(game, wide=None, end=None, base=None, extra=()):
    """An ELF with the real hook and heap sites; wide is the segment's size in the program header."""
    text = bytearray(TEXT_SIZE)

    def put(address, *words):
        struct.pack_into(f'<{len(words)}I', text, address - TEXT, *words)

    for address, words, _ in PROFILES[game]['hooks']:
        put(address, *words)
    if wide is None:
        start = CHINESE[game]
        values = heap_values(game, start)
        if game == 'sp':  # The gallery build keeps the scratch area below 0x8c0000.
            values = {0x1001D0: 0x3C04008B, 0x1410F4: 0x3C04008B, 0x44E734: start,
                      0x1001D8: 0x24840000, 0x141100: 0x24840000}
    else:
        values = heap_values(game, end)
    for address, word in values.items():
        put(address, word)
    segments = [(TEXT, bytes(text), TEXT_SIZE)]
    if wide is not None:
        data = b'SRWZAR01' + bytes(range(256)) * (wide // 256 + 1)
        segments.append((base or CHINESE[game], data[:wide], wide))
    segments.extend(extra)
    image = bytearray(4096)
    image[:4] = b'\x7fELF'
    struct.pack_into('<I', image, 28, 52)
    struct.pack_into('<HH', image, 42, 32, len(segments))
    for i, (address, data, memory) in enumerate(segments):
        image.extend(bytes(-len(image) % 4096))
        struct.pack_into('<8I', image, 52 + 32 * i, 1, len(image), address, address, len(data), memory, 7, 64)
        image.extend(data)
    return bytes(image)


def loads(image):
    offset, count = struct.unpack_from('<I', image, 28)[0], struct.unpack_from('<H', image, 44)[0]
    return [struct.unpack_from('<8I', image, offset + 32 * i) for i in range(count)]


def word(image, address):
    for _, offset, start, _, size, *_ in loads(image):
        if start <= address < start + size:
            return struct.unpack_from('<I', image, offset + address - start)[0]
    raise AssertionError(hex(address))


class MusicDisc(unittest.TestCase):
    """The "disc" is the executable, padded, optionally followed by the music member."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.discs = self.root / 'build/iso/test'
        self.discs.mkdir(parents=True)
        self.work = self.root / 'payload'
        self.work.mkdir()
        self.members = {}
        for variant, base in (('', 0x8C0000), ('-wide', 0x8E0000)):
            names = ['hook_stop', 'hook_update', 'hook_load', 'hook_loaded', 'hook_native', 'telemetry']
            lines = [f'{base + 64 * i:08x} T {name}' for i, name in enumerate(names)]
            lines += [f'{base:08x} T __player_base', f'{base + 0x100000:08x} B __end']
            (self.work / f'symbols{variant}.txt').write_text('\n'.join(lines))
            (self.work / f'payload{variant}.bin').write_bytes(bytes([1 + len(variant)]) * 0x2000)

        def append(target, members, replaced, **_):
            (image,) = replaced.values()
            self.installed = image
            return {'touched_spans': []}

        patches = [
            mock.patch.object(bi, '__file__', str(self.root / 'tools/special_disc/vocal_bgm/build_image.py')),
            mock.patch.object(bi.subprocess, 'run', lambda args, **_: shutil.copyfile(args[2], args[3])),
            mock.patch.object(iso9660, 'scan_iso9660', lambda path: path),
            mock.patch.object(iso9660, 'member_map', lambda path: self.members[path.name]),
            mock.patch.object(iso_relocation, 'append_members', append),
            mock.patch.object(iso_relocation, 'verify_relocation', lambda *_: True),
            mock.patch.object(iso_relocation, 'verify_untouched', lambda *_: True),
            mock.patch.object(container, 'CAPACITY', CAPACITY),
            mock.patch('iso_member.add_music', lambda *_: {'lba': 0, 'metadata_spans': []}),
            mock.patch('builtins.print'),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))

    def disc(self, name, game, image, music=None):
        path = self.discs / name
        size = (len(image) + 2047) // 2048 * 2048
        member = SimpleNamespace
        members = {PROFILES[game]['executable']: member(extent_lba=0, size=len(image))}
        with path.open('wb') as stream:
            stream.write(image)
            stream.seek(size)
            if music is not None:
                members['BGM/VOCAL.BIN'] = member(extent_lba=size // 2048, size=CAPACITY)
                stream.write(music)
                stream.truncate(size + CAPACITY)
        self.members[name] = members
        return path

    def install(self, game, image, music=None, prefix=None):
        source = self.disc('source.iso', game, image, music)
        self.installed = None
        bi.build_image(self.work, source, self.discs / 'output.iso', True, prefix, game)
        self.assertEqual(source.read_bytes()[:len(image)], image)
        return self.installed

    def assert_installed(self, game, before, after, player):
        end = 0xA00000
        self.assertEqual([word(after, a) for a in bi.heap_addresses(game)], bi.heap_words(game, end))
        self.assertEqual([word(after, a) for a in LOW_WORDS[game]], [0x24840000] * 2)
        segment = loads(after)[-1]
        self.assertEqual((segment[2], segment[2] + segment[5]), (player, end))
        self.assertEqual(after[segment[1]], 6 if player == 0x8E0000 else 1)
        for old, new in zip(loads(before)[1:], loads(after)[1:]):
            self.assertEqual(old[2:6], new[2:6])
            self.assertEqual(before[old[1]:old[1] + old[4]], after[new[1]:new[1] + new[4]])
            self.assertLessEqual(new[2] + new[5], player)

    def test_known_and_grown_segments_install(self):
        cases = [
            ('sp', 0x8C10, 0x8C8C10, 0x8E0000),    # v0.5.2.1
            ('sp', 0x94D4, 0x8C9C10, 0x8E0000),    # with the HUD program, 2026-12-10
            ('sp', 0x9C10, 0x8C9C10, 0x8E0000),    # its reserved space completely used
            ('sp', 0x9C14, 0x8CAC10, 0x8E0000),    # a second unit
            ('z', 0x8C10, 0x7A8C10, 0x8C0000),
            ('best', 0x8C10, 0x7A8C10, 0x8C0000),
            ('z', 0x98F8, 0x7A9C10, 0x8C0000),     # if Original and Best grow too
            ('best', 0xAC10, 0x7AAC10, 0x8C0000),
        ]
        for game, size, end, player in cases:
            with self.subTest(game=game, size=hex(size)):
                image = executable(game, size, end)
                self.assert_installed(game, image, self.install(game, image), player)

    def test_plain_disc_keeps_the_normal_player_address(self):
        for game in PROFILES:
            with self.subTest(game=game):
                image = executable(game)
                self.assert_installed(game, image, self.install(game, image), 0x8C0000)

    def test_segment_reaching_the_player_is_refused(self):
        for game, size, end in (('sp', 0x1FC10, 0x8DFC10), ('z', 0x11FC10, 0x8BFC10)):
            with self.subTest(game=game, fits=True):
                self.assertIsNotNone(self.install(game, executable(game, size, end)))
            with self.subTest(game=game, fits=False), self.assertRaisesRegex(ValueError, 'overlaps the music player'):
                self.install(game, executable(game, size + 4, end + 0x1000))
            self.assertIsNone(self.installed)

    def test_other_segment_in_the_player_reserve_is_refused(self):
        image = executable('sp', 0x94D4, 0x8C9C10, extra=[(0x8F0000, b'x' * 64, 64)])
        with self.assertRaisesRegex(ValueError, 'overlaps the music player reserve'):
            self.install('sp', image)

    def test_unknown_layouts_are_refused(self):
        cases = [
            ('heap below the program', executable('sp', 0x94D4, 0x8C8C10)),
            ('heap above the program', executable('sp', 0x8C10, 0x8C9600)),  # another segment follows
            ('segment too short', executable('sp', 0x8C00, 0x8C8C10)),
            ('segment moved', executable('sp', 0x94D4, 0x8C9C10, base=0x8D0000)),
            ('second marker', executable('sp', 0x94D4, 0x8C9C10, extra=[(0x8D0000, b'SRWZAR01' + bytes(56), 64)])),
        ]
        for name, image in cases:
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'Unsupported sp'):
                self.install('sp', image)
        with self.assertRaisesRegex(ValueError, 'Unsupported z heap layout'):
            self.install('z', executable('z', 0x98F8, 0x7A8C10))
        for address in LOW_WORDS['sp']:
            image = bytearray(executable('sp', 0x94D4, 0x8C9C10))
            struct.pack_into('<I', image, loads(image)[0][1] + address - TEXT, 0x24848C10)
            with self.subTest(low=hex(address)), self.assertRaisesRegex(ValueError, 'heap low word'):
                self.install('sp', bytes(image))

    def test_installed_music_can_be_replaced(self):
        first = container.build_tracks({19: dict(ogg=b'OggS' + b'a' * 9000, frames=48000)})
        second = container.build_tracks({97: dict(ogg=b'OggS' + b'b' * 100, frames=48000)})
        for game, size, end in (('sp', 0x8C10, 0x8C8C10), ('sp', 0x94D4, 0x8C9C10), ('z', 0x8C10, 0x7A8C10),
                                ('best', 0x98F8, 0x7A9C10), ('sp', None, None), ('z', None, None)):
            with self.subTest(game=game, size=size):
                installed = self.install(game, executable(game, size, end))
                self.assertIsNone(self.install(game, installed, first, second))  # executable left alone
                receipt = json.loads((self.work / 'build-receipt.json').read_text())
                self.assertTrue(receipt['update_existing'])
                self.assertFalse(receipt['player_upgraded'])
                start = (len(installed) + 2047) // 2048 * 2048
                music = (self.discs / 'output.iso').read_bytes()[start:]
                self.assertEqual(music, second.ljust(CAPACITY, b'\0'))

    def test_previous_player_is_upgraded_in_place(self):
        """v6 has the same reserve, but its own hooks and, on SP widescreen, its own base."""
        import hashlib
        import profiles
        for game, wide, player in (('sp', 0x94D4, 0x8E0000), ('sp', None, 0x8C0000), ('z', 0x8C10, 0x8C0000), ('best', None, 0x8C0000)):
            with self.subTest(game=game, player=hex(player)):
                image = executable(game) if wide is None else executable(game, wide, {'sp': 0x8C9C10, 'z': 0x7A8C10}[game])
                first = container.build_tracks({3: dict(ogg=b'OggS' + bytes(4096), frames=48000)})
                old = self.install(game, image)
                hooks = {name: player + 64 * i for i, name in enumerate(['hook_stop', 'hook_update', 'hook_load', 'hook_loaded', 'hook_native'])}
                variant = '-wide' if player == 0x8E0000 else ''
                payload, symbols = self.work / f'payload{variant}.bin', self.work / f'symbols{variant}.txt'
                saved = payload.read_bytes(), symbols.read_text()
                try:
                    payload.write_bytes(b'\7' * 0x2180)
                    symbols.write_text(saved[1].replace(f'{hooks["hook_native"]:08x} T hook_native', f'{player + 0x400:08x} T hook_native'))
                    with self.assertRaisesRegex(ValueError, '播放器版本不匹配'):
                        self.install(game, old, first, first)
                    known = dict(version=6, sha256=hashlib.sha256(saved[0]).hexdigest(), size=len(saved[0]), hooks=hooks, reserve_end=0xA00000)
                    with mock.patch.dict(profiles.LEGACY_PLAYERS, {game: [known]}):
                        new = self.install(game, old, first, first)
                finally:
                    payload.write_bytes(saved[0])
                    symbols.write_text(saved[1])
                receipt = json.loads((self.work / 'build-receipt.json').read_text())
                self.assertEqual((receipt['player_upgraded'], receipt['upgraded_from']), (True, 6))
                segment = loads(new)[-1]
                self.assertEqual((segment[2], segment[2] + segment[5]), (player, 0xA00000))
                self.assertEqual(new[segment[1]:segment[1] + segment[4]], b'\7' * 0x2180)
                self.assertEqual([word(new, a) for a in bi.heap_addresses(game)], bi.heap_words(game, 0xA00000))
                native = next(a for a, _, name in PROFILES[game]['hooks'] if name == 'hook_native')
                self.assertEqual(word(new, native), 0x08000000 | (player + 0x400) >> 2)

    def test_builtin_player_only_needs_the_music_file(self):
        """Release discs have the player but no music file: a pack must not touch the executable."""
        for game, wide in (('sp', 0x94D4), ('z', 0x8C10), ('best', None)):
            with self.subTest(game=game):
                image = executable(game) if wide is None else executable(game, wide, {'sp': 0x8C9C10, 'z': 0x7A8C10}[game])
                self.assertFalse(bi.has_player(image, game))
                builtin, _ = bi.install_player(self.work, image, game)
                self.assertTrue(bi.has_player(builtin, game))
                prefix = container.build_tracks({3: dict(ogg=b'OggS' + bytes(4096), frames=48000)})
                with mock.patch('iso_member.add_music', return_value={'lba': 0, 'metadata_spans': []}) as add:
                    self.assertIsNone(self.install(game, builtin, prefix=prefix))
                self.assertEqual(add.call_args.args[1], prefix)
                receipt = json.loads((self.work / 'build-receipt.json').read_text())
                self.assertEqual((receipt['player_builtin'], receipt['player_upgraded'], receipt['relocation']),
                                 (True, False, None))
                # A modified hook is not taken for a player of ours.
                damaged = bytearray(builtin)
                address = PROFILES[game]['hooks'][1][0]
                struct.pack_into('<I', damaged, bi.file_offset(loads(builtin), address), 0x08000000)
                with self.assertRaisesRegex(ValueError, 'hook was modified'):
                    self.install(game, bytes(damaged), prefix=prefix)

    def test_released_v6_payloads_are_known(self):
        import hashlib
        import profiles
        for folder, game, end in (('sp', 'sp', 0xA00000), ('z', 'z', 0xA00000), ('best', 'best', 0xA00000)):
            path = ROOT / 'work/analysis/vocal-v6-20261116' / folder / 'payload'
            if not (path / 'payload.bin').exists():
                self.skipTest('v6 payloads not available')
            data = (path / 'payload.bin').read_bytes()
            entry = next(p for p in profiles.LEGACY_PLAYERS[game] if p['sha256'] == hashlib.sha256(data).hexdigest())
            symbols = {f[2]: int(f[0], 16) for f in map(str.split, (path / 'symbols.txt').read_text().splitlines()) if len(f) == 3}
            self.assertEqual((entry['version'], entry['size'], entry['reserve_end']), (6, len(data), end))
            self.assertEqual(entry['hooks'], {k: symbols[k] for k in entry['hooks']})
            self.assertEqual(bi.reserve_end(symbols), end)


class WidescreenBuilderAgreement(unittest.TestCase):
    def test_every_earlier_player_is_known(self):
        """Discs with any player built since 2026-11-06 can be updated; dropping an entry locks their owners out."""
        import profiles
        sizes = [(1, 139460), (2, 139780), (3, 142916), (3, 143300), (4, 144004), (5, 146756), (6, 146180)]
        for game, known in profiles.LEGACY_PLAYERS.items():
            with self.subTest(game=game):
                self.assertEqual([(p['version'], p['size']) for p in known], sizes + [(6, 146180)] * (game == 'sp'))
                self.assertEqual(len({p['sha256'] for p in known}), len(known))

    def test_reader_matches_the_builder(self):
        """The expected heap words come from the widescreen builder itself."""
        from widescreen import build as wide
        from zh_hant.assemble_dual import Elf
        for game, edition in (('sp', 'sp'), ('best', 'best'), ('z', 'original')):
            for budget, used in ((0, 0), (4096, 1), (4096, 0x8C4), (4096, 4096), (8192, 4097)):
                with self.subTest(game=game, budget=budget, used=used):
                    elf = Elf(executable(game))
                    base, writes = wide.reserve(elf, edition, 0x8C10 + budget)
                    self.assertEqual(base, CHINESE[game])
                    image = executable(game, 0x8C10 + used, base + 0x8C10 + budget)
                    end = bi.wide_reserve_end(image, loads(image), game)
                    self.assertEqual(end, base + 0x8C10 + budget)
                    words, low = bi.wide_heap(game, end)
                    self.assertEqual(words, tuple(writes[a] for a in bi.heap_addresses(game)))
                    self.assertEqual({writes[a] for a in LOW_WORDS[game]}, {low})


if __name__ == '__main__':
    unittest.main()
