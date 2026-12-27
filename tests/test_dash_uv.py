"""Exercise the emitted dash selector and both packet shapes, including slot reuse."""
import json
from pathlib import Path
import struct
import unittest

from tools.srwz.tag_free_integrated import build_payload
try:
    from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN
    from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A3, UC_MIPS_REG_S0,
                                    UC_MIPS_REG_SP, UC_MIPS_REG_PC)
except ImportError:
    raise unittest.SkipTest("requires Unicorn MIPS64")

ROOT = Path(__file__).resolve().parents[1]


class DashUvTests(unittest.TestCase):
    def test_only_localized_dash_at_last_column_changes_right_u(self):
        text = (ROOT/'shared/text-layout/proportional-metrics.mjs').read_text()
        registry = json.loads(text.split(' = ', 1)[1].rstrip(';\n'))
        for edition in ('original', 'best', 'sp'):
            payload, _, report = build_payload(registry, edition, scene_dispatch=True)
            sections = {s['name']: s for s in report['sections']}
            vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
            vm.mem_map(0, 32 << 20)
            vm.mem_map(0x70000000, 4096)
            vm.reg_write(UC_MIPS_REG_SP, 0x1ff0000)
            record, packet = 0x9a22d0, 0x4a1990
            vm.reg_write(UC_MIPS_REG_S0, record)
            vm.reg_write(UC_MIPS_REG_A3, record)

            def execute(name, stop):
                section = sections[name]
                start = section['address']
                pos = start - report['base']
                # Unicorn has 64-bit GPRs. Model EE stack SQ/LQ as SD/LD
                # at the same 16-byte spacing, retaining the native arithmetic.
                code = bytearray(payload[pos:pos + section['size']])
                for i in range(0, len(code), 4):
                    w, = struct.unpack_from('<I', code, i)
                    if w >> 26 in (30, 31):
                        self.assertEqual((w >> 21) & 31, 29)
                        op = 55 if w >> 26 == 30 else 63
                        struct.pack_into('<I', code, i, op << 26 | (w & 0x3ffffff))
                vm.mem_write(start, bytes(code))
                vm.emu_start(start, stop, count=100)
                self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), stop)

            delta = 0xaa0 if edition == 'sp' else 0
            for code, u, inset in [(0x8fdd,480,8), (0x815c,480,0), (0x8fdd,456,0),
                                   (0x8fdd,480,8), (0x829f,480,0), (0x8fdd,0,0)]:
                vm.mem_write(record, struct.pack('<H', u))
                vm.mem_write(0x70000060, struct.pack('<H', code))
                execute('draw_entry', sections['underline_dispatch']['address'])
                for name, stop, offsets in [('sprite',0x13b370,(-8,)),
                                             ('outline',0x13af4c,(-40,-8))]:
                    with self.subTest(edition=edition, code=code, u=u, shape=name):
                        expected = bytearray([0x55]*80)
                        vm.mem_write(packet-64, bytes(expected))
                        vm.reg_write(UC_MIPS_REG_A0, packet)
                        execute(name + '_dash_uv', stop + delta)
                        for offset in offsets:
                            expected[64+offset] -= inset
                        self.assertEqual(vm.mem_read(packet-64, 80), expected)
