import base64
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from srwz.ui_text_clarity import apply_atlas,apply_native_select,apply_native_title_atlas,sha

class ClarityGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.atlas=bytearray(b'h'*64+bytes([0x55])*32768+b'p'*512)
        # Odd-aligned cell: its two outside neighbour nibbles must survive.
        self.before=bytes([1,15,7,8]);self.after=bytes([2,14,6,9]);self.pos=[257,258,513,514]
        for i,v in zip(self.pos,self.before):
            s=i%2*4;self.atlas[64+i//2]=(self.atlas[64+i//2]&~(15<<s))|(v<<s)
        enc=lambda b:base64.b64encode(zlib.compress(b)).decode()
        cell=dict(id='test',page=0,rect=[1,1,2,2],container_sha256=sha(self.atlas[:64]+self.atlas[32832:]),before_sha256=sha(self.before),after_sha256=sha(self.after),before_zlib_base64=enc(self.before),after_zlib_base64=enc(self.after))
        path=self.root/'config/assets/ui-text-clarity.json';path.parent.mkdir(parents=True);path.write_text(json.dumps(dict(profiles=dict(original=dict(size=len(self.atlas),cells=[cell])))))
        parser=patch('srwz.ui_text_clarity.parse_tim2',return_value=SimpleNamespace(pictures=[SimpleNamespace(width=256,height=256,image_type=4,offset=16,header_size=48,image_size=32768)]));parser.start();self.addCleanup(parser.stop)
    def test_only_owned_nibbles_change_and_roundtrip_is_exact(self):
        result,_=apply_atlas(bytes(self.atlas),self.root)
        old=[v for b in self.atlas[64:32832] for v in (b&15,b>>4)];new=[v for b in result[64:32832]for v in(b&15,b>>4)]
        self.assertEqual([i for i in range(len(old))if old[i]!=new[i]],self.pos)
        self.assertEqual(result[:64]+result[32832:],self.atlas[:64]+self.atlas[32832:])
        self.assertEqual(apply_atlas(result,self.root)[0],result)
        self.assertEqual(apply_atlas(result,self.root,reverse=True,strict=True)[0],self.atlas)
    def test_preimage_and_clut_drift_fail_closed(self):
        for offset,error in [(64+257//2,'preimage'),(32832,'palette')]:
            bad=bytearray(self.atlas);bad[offset]^=255
            with self.assertRaisesRegex(ValueError,error):apply_atlas(bytes(bad),self.root)
    def test_verifier_rejects_old_pixels(self):
        with self.assertRaisesRegex(ValueError,'preimage'):apply_atlas(bytes(self.atlas),self.root,reverse=True,strict=True)

    def test_native_atlas_preserves_outside_nibbles_and_reverses(self):
        cell=json.loads((self.root/'config/assets/ui-text-clarity.json').read_text())['profiles']['original']['cells'][0]
        (self.root/'config/assets/ui-select-native.json').write_text(json.dumps({'profiles':{'original':{'atlas_cell':cell}}}))
        out=apply_native_title_atlas(bytes(self.atlas),self.root)
        self.assertEqual(out,apply_atlas(bytes(self.atlas),self.root)[0])
        self.assertEqual(apply_native_title_atlas(out,self.root),out)
        self.assertEqual(apply_native_title_atlas(out,self.root,reverse=True,strict=True),self.atlas)
        bad=bytearray(out);bad[64+257//2]^=16
        with self.assertRaisesRegex(ValueError,'preimage'):apply_native_title_atlas(bytes(bad),self.root)

    def test_native_select_restores_records_and_preserves_other_bytes(self):
        config=json.loads((Path(__file__).resolve().parents[1]/'config/assets/ui-select-native.json').read_text())
        (self.root/'config/assets/ui-select-native.json').write_text(json.dumps(config))
        for ed,c in config['profiles'].items():
            data=bytearray(c['size']);owned=set()
            for p in c['patches']:
                off=p['offset'];before=bytes.fromhex(p['before_hex']);data[off:off+34]=before;owned.update(range(off,off+34))
            out,_=apply_native_select(bytes(data),self.root,ed)
            self.assertTrue(all(i in owned for i,(a,b)in enumerate(zip(data,out))if a!=b))
            self.assertEqual(apply_native_select(out,self.root,ed,reverse=True,strict=True)[0],data)
            bad=bytearray(out);bad[c['patches'][0]['offset']]^=1
            with self.assertRaisesRegex(ValueError,'preimage'):apply_native_select(bytes(bad),self.root,ed)


class GlyphCellTests(unittest.TestCase):
    """Leftover Japanese UI words redrawn by tools/author_ui_glyph_cells.py (2026-12-04)."""
    ROOT=Path(__file__).resolve().parents[1]
    SC={'confirm','attack-strike','graviton-critical','charge-complete','squad-deployed','ticker-episode','ticker-sortie','ticker-squad'}
    TC={'attack-strike','charge-complete','squad-deployed','combine','ticker-sortie','ticker-squad'}
    VIEWER={'viewer-battleship-tab','viewer-battleship','viewer-battle-start','viewer-attack','viewer-mass-production'}
    SP_ONLY={'sc':VIEWER|{'viewer-support','viewer-all-types','viewer-category'},
             'tc':VIEWER|{'viewer-defense'}}     # battle viewer, Special Disc only (援護/全種/分類 are already right in Traditional)
    def cells(self,path):
        doc=json.loads((self.ROOT/path).read_text())
        return {ed:{c['id']:c for c in p['cells'] if 'glyph' in c} for ed,p in doc['profiles'].items()}
    def test_each_language_redraws_only_the_words_that_differ(self):
        for lang,path,ids,texts in (('sc','config/assets/ui-text-clarity.json',self.SC,{'attack-strike':'击','ticker-sortie':'出击','squad-deployed':'已出击'}),
                                    ('tc','config/zh-hant/overlay/config/assets/ui-text-clarity.json',self.TC,{'attack-strike':'擊','combine':'合體','squad-deployed':'已出擊'})):
            for ed,cells in self.cells(path).items():
                self.assertEqual(set(cells),ids|(self.SP_ONLY[lang] if ed=='sp' else set()),(path,ed))
                for k,t in texts.items():self.assertEqual(cells[k]['glyph']['text'],t)
                for c in cells.values():
                    self.assertEqual(c['page']==11,'chunk_offset' in c)
                    after=zlib.decompress(base64.b64decode(c['after_zlib_base64']))
                    self.assertEqual((len(after),sha(after)),(c['rect'][2]*c['rect'][3],c['after_sha256']))
    def test_confirm_leaves_the_sub_column_and_ticker_offsets_match_the_disc(self):
        for ed,cells in self.cells('config/assets/ui-text-clarity.json').items():
            self.assertEqual(cells['confirm']['rect'][0],161)
            self.assertEqual(cells['ticker-episode']['chunk_offset'],{'original':335984,'sp':336000}[ed])
    def test_chunk_offset_moves_the_cell(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        atlas=bytearray(100+33344);chunk=bytearray(b'h'*64+bytes(32768)+b'p'*512);atlas[100:]=chunk
        enc=lambda b:base64.b64encode(zlib.compress(b)).decode()
        cell=dict(id='t',page=11,chunk_offset=100,rect=[0,0,2,1],container_sha256=sha(bytes(chunk[:64]+chunk[32832:])),
                  before_sha256=sha(bytes(2)),after_sha256=sha(bytes([3,9])),before_zlib_base64=enc(bytes(2)),after_zlib_base64=enc(bytes([3,9])))
        path=root/'config/assets/ui-text-clarity.json';path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(profiles=dict(original=dict(size=len(atlas),cells=[cell])))))
        with patch('srwz.ui_text_clarity.parse_tim2',return_value=SimpleNamespace(pictures=[SimpleNamespace(width=256,height=256,image_type=4,offset=16,header_size=48,image_size=32768)])):
            out,_=apply_atlas(bytes(atlas),root)
        self.assertEqual(out[164],0x93);self.assertEqual(out[:164]+out[165:],bytes(atlas[:164]+atlas[165:]))

if __name__=='__main__':unittest.main()
