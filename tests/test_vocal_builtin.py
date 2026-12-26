"""The player in release discs: fresh payloads, and a receipt that proves what is on the disc."""
from pathlib import Path
import copy
import hashlib
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tools/special_disc/vocal_bgm')]
import build_prebuilt  # noqa: E402
import builtin  # noqa: E402
from profiles import PROFILES, player_source  # noqa: E402
from srwz.multilang_release import EDITIONS, REGIONS, verify as verify_release  # noqa: E402


class Prebuilt(unittest.TestCase):
    def test_payloads_match_the_sources(self):
        build_prebuilt.check()

    def test_changed_source_or_payload_is_refused(self):
        sources = {**build_prebuilt.source_digests(), 'player.c': '0'}
        with mock.patch.object(build_prebuilt, 'source_digests', lambda: sources), \
                self.assertRaisesRegex(ValueError, 'older than player.c'):
            build_prebuilt.check()
        with mock.patch.object(build_prebuilt, 'payload_digests', lambda _: {}), \
                self.assertRaisesRegex(ValueError, 'payloads differ'):
            build_prebuilt.check()

    def test_file_table_address_is_relocated(self):
        line = 'const char *row=*(const char*volatile*)0x4ed188;'
        self.assertIn(line, (ROOT / 'tools/special_disc/vocal_bgm/player.c').read_text())
        self.assertIn('0x46df08', player_source(line, 'z'))
        self.assertIn('0x46e708', player_source(line, 'best'))


class Elf:
    def __init__(self, words, player, data, end):
        self.words, self.player, self.data = dict(words), player, data
        self.loads = [(1, 0, player, player, len(data), end - player, 7, 64)]

    def word(self, address):
        return self.words[address]

    def get(self, address, size):
        assert address == self.player
        return self.data[:size]


class Receipt(unittest.TestCase):
    def setUp(self):
        self.words = {a + 4 * i: a + i for a, _, _ in PROFILES['sp']['hooks'] for i in (0, 1)}
        self.words[0x44E734] = 0xA20000
        self.music = {'edition': 'sp', 'elf_words': {hex(a): w for a, w in self.words.items()},
                      'player': {'address': 0x8E0000, 'size': 8, 'end': 0xA20000,
                                 'sha256': hashlib.sha256(b'payload!').hexdigest()}}
        self.elf = Elf(self.words, 0x8E0000, b'payload!', 0xA20000)

    def test_disc_matches(self):
        builtin.verify(self.elf, {}, 'sp', self.music)

    def test_differences_are_refused(self):
        def fails(message, table={}, edition='sp', music=self.music):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                builtin.verify(self.elf, table, edition, music)
        fails('unexpected music file', table={'BGM/VOCAL.BIN': None})
        fails('unexpected music file or edition', edition='best')
        short = copy.deepcopy(self.music)
        del short['elf_words'][hex(PROFILES['sp']['hooks'][0][0])]
        fails('hooks missing', music=short)
        self.elf.words[0x44E734] += 4
        fails('ELF words differ')
        self.elf.words[0x44E734] -= 4
        self.elf.data = b'payload?'
        fails('music player differs')
        self.elf.data = b'payload!'
        self.elf.loads = [(1, 0, 0x8E0000, 0x8E0000, 8, 0x1000, 7, 64)]
        fails('reserve differs')

    def test_new_releases_require_the_player(self):
        """v0.5.2.1 and earlier discs do not have it; nothing later may be released without it."""
        lock = {'size': 1, 'sha256': 'x'}
        for tag, message in (('v0.5.2.1', 'release disc chain mismatch'), ('v0.5.3', 'v0.5.3 original lacks the music player')):
            config = {'tag': tag, 'validation': f'manifests/releases/{tag}/validation.json', 'skip': 'built_in', 'editions': {
                e: {'edition_config': f'config/editions/{e}/edition.json', 'source_iso': 0,
                    'patch_filename': f'srwz-zh-{tag}-{e}.xdelta',
                    'target_iso': {'path': f'build/iso/{tag}/srwz-zh-{tag}-{e}.iso', **lock}} for e in EDITIONS}}
            validation = {'status': 'multilang_widescreen_readback_passed', 'batches': dict.fromkeys(REGIONS),
                          'editions': {e: {n: {'path': f'manifests/releases/{tag}/{e}-{n}.json', **lock}
                                           for n in ('assembly', 'wide')} for e in EDITIONS}}
            from srwz.edition import json_bytes
            validation['input_digest'] = hashlib.sha256(json_bytes(validation['batches'])).hexdigest()
            read = {'source_iso': 0, 'languages': 0}
            with self.subTest(tag), mock.patch('srwz.multilang_release.read', lambda _: read), \
                    mock.patch('srwz.multilang_release.file_lock', lambda *_: lock), \
                    self.assertRaisesRegex(ValueError, message):
                verify_release(Path('/r'), config, validation)


if __name__ == '__main__':
    unittest.main()
