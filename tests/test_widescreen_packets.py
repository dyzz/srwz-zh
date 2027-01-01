"""Execute compiled HUD code on synthetic GIF packets, without a game disc or renderer."""
import shutil
import struct
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

try:
    from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN
    from unicorn.mips_const import (UC_MIPS_REG_T0, UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2,
                                    UC_MIPS_REG_PC, UC_MIPS_REG_T9,
                                    UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_V0, UC_MIPS_REG_V1)
except ImportError:
    raise unittest.SkipTest("optional Unicorn MIPS64 runtime not installed")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/widescreen"))
import build
import pnach

BASE = 0x780000
DATA = 0x500000
LEFT, RIGHT = 0x6C00, 0x9400


def words(*args):
    return struct.pack(f"<{len(args)}Q", *args)


# Eight packed A+D writes separate event quads within one REF.
STATE = words(0x1000000000000008, 14) + words(0, 6) * 8


def quad(x, y, width, height, uv, end):
    packet = words(0xC0AE400000008001, 0x431431431431)
    for dx, dy in ((0, 0), (width, 0), (0, height), (width, height)):
        tex = (end if dx else uv) & 0xffffffff | (end if dy else uv) & ~0xffffffff
        packet += words(0, 128 << 32, tex, 0,
                        0x8000 + (x + dx) * 16 | (0x8000 + (y + dy) * 16) << 32,
                        0x0FFFF370)
    return packet


def backdrop():
    tiles = []
    for x in range(LEFT, RIGHT, 1024):
        tiles.extend([0x79000000 | x, 0x87000000 | (x + 1024)])
    return words(0x2423400000008001, 0x10, 0x146, 0x30808080,
                 0x242340000000800A, 0x44, *tiles)


def gradient():
    # Best 003b6ed0: changing Y coordinates, constant X, PRIM, four
    # RGBAQ/XYZF2 pairs, padding. The top and bottom UI share this tag.
    return words(0xA426400000008001, 0xF414141410, 0x14C, 0x02808080,
                 0x79000000 | LEFT, 0x02808080, 0x83000000 | RIGHT,
                 0x808080, 0x7A000000 | LEFT, 0x808080, 0x84000000 | RIGHT, 0)


class PacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not all(shutil.which("mipsel-linux-gnu-" + x) for x in ("as", "ld", "nm", "objcopy")):
            raise unittest.SkipTest("MIPS binutils not installed")
        cls.programs = {}
        for ed in pnach.SERIAL:
            defs, hooks, _ = pnach.graphics_layout(ed)
            defs["CAPTION_QUAD"] = 0x821C2C if ed == "sp" else 0x791C2C
            _, code, sy = pnach.compile_program(ed, BASE, defs, hooks, {}, bitmap=True, hd=True)
            cls.programs[ed] = code, sy

    def test_movie_plate_spares_resident_effects(self):
        # GS pages 0-359 are the movie's, 361-377 the map-effect texture that
        # the game uploads only at boot. The plate is 10 x 7 PSMCT16 pages.
        for ed, (code, sy) in self.programs.items():
            with self.subTest(edition=ed):
                self.assertGreater(sy["MOVIE_PLATE"], 377)
                self.assertLessEqual(sy["MOVIE_PLATE"] + 70, 512)

    def test_hd_bezel_preserves_origin_for_late_help(self):
        # The editor supplies 15 strips per field. Only packed XYZ2 values
        # should change, including when the second (movie) packet is used.
        size = pnach.HD_TEXTURE_BYTES // 2
        for ed, (code, sy) in self.programs.items():
            for movie in (0, 1):
                with self.subTest(edition=ed, movie=movie):
                    vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
                    vm.mem_map(0, 0x900000)
                    vm.mem_write(BASE, code)
                    packet = bytearray([0x55 + movie]) * size
                    expected = packet.copy()
                    for row in range(15):
                        start = 16704 + row * 15712
                        for dx, x in ((0, 0), (32, 80), (80, 560), (112, 640)):
                            xy = (row * (224 << movie) // 15 << 20) | (x << 4)
                            struct.pack_into("<QQ", packet, start + dx, xy, 5)
                            struct.pack_into("<QQ", expected, start + dx, xy + 0x79006C00, 5)
                    src = sy["bitmap_pixels"] + movie * size
                    vm.mem_write(src, bytes(packet))
                    vm.reg_write(UC_MIPS_REG_SP, 0x880000)
                    vm.reg_write(UC_MIPS_REG_RA, DATA)
                    vm.reg_write(UC_MIPS_REG_A0, DATA)
                    vm.reg_write(UC_MIPS_REG_V0, movie)
                    # HD movie display resumes with these live registers.
                    live = {UC_MIPS_REG_A1: 0x120000A0, UC_MIPS_REG_A2: 0x12000090,
                            UC_MIPS_REG_T9: 0x1000A000, UC_MIPS_REG_V1: 0x9FF01800000}
                    for reg, value in live.items():
                        vm.reg_write(reg, value)
                    vm.emu_start(sy["bezel_append"], DATA, count=150000)
                    for reg, value in live.items():
                        self.assertEqual(vm.reg_read(reg), value)
                    self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), DATA)
                    self.assertEqual(vm.reg_read(UC_MIPS_REG_A0), DATA + 64 + size)
                    header = struct.unpack("<8Q", vm.mem_read(DATA, 64))
                    self.assertEqual(header[0], 0x1000000000008003)
                    self.assertEqual(header[3::2], (0x40, 0x47, 1))
                    self.assertEqual(header[2] >> 48, (224 << movie) - 1)
                    self.assertTrue(vm.mem_read(DATA + 64, size) == expected)
                    self.assertTrue(vm.mem_read(src, size) == packet)

    def run_packet(self, packet, field=True, ed="best", *, expected_field=None):
        code, sy = self.programs[ed]
        vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
        vm.mem_map(0, 0x900000)
        vm.mem_write(BASE, code)
        vm.mem_write(DATA, packet)
        vm.mem_write(sy["map_drawn"], struct.pack("<I", field))
        vm.reg_write(UC_MIPS_REG_RA, int(field))  # cached by hud_submit before the REF scan
        vm.reg_write(UC_MIPS_REG_SP, 0x800000)
        vm.reg_write(UC_MIPS_REG_A1, DATA)
        vm.reg_write(UC_MIPS_REG_A0, DATA + len(packet))
        vm.reg_write(UC_MIPS_REG_V0, 0)
        vm.reg_write(UC_MIPS_REG_V1, 0)
        vm.emu_start(sy["hud_tag"], sy["hud_finish"], count=30000)
        self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), sy["hud_finish"])
        self.assertEqual(vm.reg_read(UC_MIPS_REG_A1), DATA + len(packet))
        if expected_field is not None:
            self.assertEqual(vm.reg_read(UC_MIPS_REG_RA) & 0xffffffff, expected_field & 0xffffffff)
        return bytes(vm.mem_read(DATA, len(packet)))

    def test_preview_gradients_stay_inside_ui(self):
        group = backdrop() + gradient() * 4
        for ed in self.programs:
            with self.subTest(edition=ed):
                out = self.run_packet(group, ed=ed)
                self.assertEqual(out[:len(backdrop())], backdrop())
                for i in range(4):
                    pos = len(backdrop()) + i * len(gradient())
                    xs = [struct.unpack_from("<H", out, pos + n)[0] for n in (32, 48, 64, 80)]
                    self.assertEqual(xs, [0x7100, 0x8F00] * 2)

    def test_getter_sweep_and_window(self):
        # SP effect 267. The shrinking stencil must converge to the same
        # width as the unmodified 4:3 close-up without widening the units.
        unit = quad(-40, -20, 80, 40, 0, 0x40000000400)
        layers = [quad(-336, -126, 672, 252, 0x50000001600, 0x98000001c00),
                  quad(319, -120, -639, 240, 0, 0x40000000200),
                  quad(-320, -128, 320, 256, 0xa00, 0x40000000000),
                  quad(0, -128, 320, 256, 0, 0x40000000a00)]
        for ed in self.programs:
            with self.subTest(edition=ed):
                group = STATE.join(layers)
                streak = quad(-320, -128, 256, 256, 0xa0000001000, 0xe0000002000)
                result = self.run_packet(STATE.join([group, unit, streak]), ed=ed)
                self.assertEqual(result[:len(group)], group)
                self.assertEqual(result[len(group) + len(STATE):][:len(unit)],
                                 self.run_packet(unit, ed=ed))
                self.assertEqual(result[-len(streak):], streak)
                self.assertNotEqual(self.run_packet(streak, ed=ed), streak)
                for inset in range(0, 97, 6):
                    mask = quad(-336 + inset, -126, 672 - 2 * inset, 252,
                                0x50000001600, 0x98000001c00)
                    result = self.run_packet(STATE.join([mask] + layers[1:]), ed=ed)
                    half = 336 * 16 - inset * 26
                    self.assertEqual([struct.unpack_from("<H", result, k)[0]
                                      for k in (48, 96, 144, 192)],
                                     [0x8000 - half, 0x8000 + half] * 2)
                for packet, field in ((group, False), (STATE.join(layers[:3]), True),
                                      (STATE.join(layers[:2] + [unit, layers[3]]), True)):
                    result = self.run_packet(packet, field=field, ed=ed)
                    self.assertEqual(struct.unpack_from("<H", result, 352 + 48)[0],
                                     0x8000 + 319 * 12)

    def test_sigma_clouds_require_complete_field_sequence(self):
        # SP effect 266 at tick 262.

        layers = [quad(-320, -120, 640, 240, 0xd8000000000, 0x100000000500)]
        layers += [quad(x, y, 320, 320, 0, 0x200000001000)
                   for x in (0, -320) for y in (213, -107, -427)]
        layers += [quad(-340, -125, 680, 250, 0x53000001780, 0xf3000002000),
                   quad(-330, -120, 660, 240, 0x48000001580, 0x98000001d00)]
        group = STATE.join(layers)
        unit = quad(-40, -20, 80, 40, 0, 0x40000000400)
        for ed in self.programs:
            with self.subTest(edition=ed):
                out = self.run_packet(group + STATE + unit, ed=ed)
                self.assertEqual(out[:len(group)], group)
                self.assertEqual(out[-len(unit):], self.run_packet(unit, ed=ed))
                self.assertNotEqual(out[-len(unit):], unit)
                # Missing final light, unrelated quad or off-map scene:
                # the first cloud must still go through normal UI scaling.
                for packet, field in ((STATE.join(layers[:-1]), True),
                                      (STATE.join(layers[:3] + [unit] + layers[4:]), True),
                                      (group, False)):
                    result = self.run_packet(packet, field=field, ed=ed)
                    self.assertEqual(struct.unpack_from("<H", result, 352 + 96)[0],
                                     0x8000 + 240 * 16)

    def test_local_scissors_keep_inclusive_right_edge(self):
        for register in (0x40, 0x41):
            for left, right in ((0, 639), (0, 318), (79, 342), (80, 343), (81, 344)):
                clip = left | (right << 16) | (223 << 48)
                packet = words(0x1000000000008001, 14, clip, register)
                out = self.run_packet(packet)
                if (left, right) == (0, 639):
                    self.assertEqual(out, packet)
                else:
                    self.assertEqual(struct.unpack_from("<4H", out, 16),
                                     (80 + left * 3 // 4, 80 + (right * 3 + 2) // 4, 0, 223))

    def test_panel_scissor_reaches_the_wide_edges(self):
        """Spirit panel: its clip goes past the 4:3 field on either side, in 11-bit fields."""
        for left, right, out_left, out_right in ((-106, -106, 0, 1), (-106, 58, 0, 124), (-20, 120, 65, 170),
                                                 (600, 745, 530, 639), (745, 745, 638, 639)):
            packet = words(0x1000000000008001, 14, left & 0x7FF | (right & 0x7FF) << 16 | 223 << 48, 0x40)
            self.assertEqual(struct.unpack_from("<4H", self.run_packet(packet), 16), (out_left, out_right, 0, 223))

    def test_three_way_cut_in_keeps_portrait_scale(self):
        top = quad(-320, -120, 640, 120, 0, 0x78000001400)
        shoulder = quad(-320, -120, 216, 72, 0x100000000000, 0x150000000780)
        group = top + STATE + shoulder
        for ed in self.programs:
            with self.subTest(edition=ed):
                out = self.run_packet(group, ed=ed, expected_field=-1)
                self.assertEqual(out, self.run_packet(group, False, ed, expected_field=0))
                self.assertEqual(struct.unpack_from("<H", out, 48)[0], 0x8000 - 240 * 16)
                self.run_packet(group + STATE + group, ed=ed, expected_field=-1)
                self.run_packet(top, ed=ed, expected_field=1)
                self.run_packet(top + STATE + top, ed=ed, expected_field=1)
                local = quad(-100, -120, 200, 120, 0, 0x78000001400)
                self.run_packet(local + STATE + shoulder, ed=ed, expected_field=1)

    def test_event_overscan_and_letterboxes(self):
        masks = [quad(-384, -128, 768, 256, uv, uv + span)
                 for uv, span in [(0, 0x80000000800), (0xE0000000000, 0x40000000400),
                                  (0x1B0000001200, 0x40000000400)]]
        masks += [quad(-384, y, 768, 64, 0, 0x40000000400) for y in (-152, 88)]
        masks += [quad(-336, y, 672, 32, 0xB0000000280, 0xD0000000580)
                  for y in (-124, 92)]
        rotated = bytearray(masks[0])
        struct.pack_into("<H", rotated, 96 + 4, 0x7900)
        local = [bytes(rotated), quad(-383, -128, 768, 256, 0, 0x40000000400),
                 quad(-384, -128, 768, 256, 0, 0x100000002000),
                 quad(-384, -32, 768, 64, 0, 0x40000000400),
                 quad(-336, -124, 672, 32, 0, 0xD0000000580),
                 quad(-336, -16, 672, 32, 0xB0000000280, 0xD0000000580)]
        for ed in self.programs:
            with self.subTest(edition=ed):
                for packet in masks:
                    self.assertEqual(self.run_packet(packet, ed=ed), packet)
                    self.assertNotEqual(self.run_packet(packet, False, ed), packet)
                for packet in local:
                    self.assertEqual(self.run_packet(packet, ed=ed),
                                     self.run_packet(packet, False, ed))

    def test_odd_width_event_layers(self):
        blue = quad(-333, -128, 665, 256, 0x20000000A00, 0x60000000E00)
        sweep = quad(-333, -123, 665, 182, 0x20000000A00, 0x50000000E00)
        flash = quad(-340, -127, 679, 254, 0x28000001A00, 0x58000001E00)
        portrait = quad(-340, -127, 679, 254, 0x28000000200, 0x58000000600)
        gold = quad(-375, -153, 749, 290, 0x1500, 0x88000002000)
        rays = quad(-336, -176, 672, 336, 0x800, 0x80000001000)
        unit = quad(-240, -80, 480, 160, 0, 0x28000000400)
        skew = bytearray(blue)
        struct.pack_into("<H", skew, 144, 0x6B40)
        for ed in self.programs:
            with self.subTest(edition=ed):
                for layer in (blue, sweep, flash):
                    self.assertEqual(self.run_packet(layer, ed=ed), layer)
                    self.assertNotEqual(self.run_packet(layer, False, ed), layer)
                self.assertEqual(self.run_packet(portrait, ed=ed, expected_field=-1),
                                 self.run_packet(portrait, False, ed, expected_field=0))
                group = STATE.join([gold, unit, rays])
                self.assertEqual(self.run_packet(group, ed=ed, expected_field=2),
                                 STATE.join([gold, self.run_packet(unit, ed=ed), rays]))
                for local in (rays, bytes(skew), quad(-333, -50, 665, 100, 0xA00, 0),
                              quad(-333, -128, 665, 256, 0, 0),
                              quad(-334, -128, 665, 256, 0xA00, 0)):
                    self.assertEqual(self.run_packet(local, ed=ed, expected_field=1),
                                     self.run_packet(local, False, ed))

    def test_sp_name_screens_fill_the_field(self):
        # Effects 260 and 302: tint, burst atlas frames, and 302's tilted sky.
        uv = lambda u, v: v * 16 << 32 | u * 16
        sky = bytearray(quad(-699, -174, 886, 188, uv(0, 432), uv(64, 496)))
        for corner, (x, y) in enumerate(((-699, -174), (187, -429), (-188, 270), (699, 14))):
            struct.pack_into("<I", sky, 48 + 48 * corner, 0x8000 + x * 16)
            struct.pack_into("<I", sky, 52 + 48 * corner, 0x8000 + y * 16)
        layers = [bytes(sky), quad(-384, -192, 768, 384, uv(0, 224), uv(64, 288))]
        layers += [quad(-384, y, 768, h, uv(432, 384), uv(496, 512))
                   for y, h in ((0, 512), (-354, 767), (-477, 768))]
        layers.append(quad(-372, -49, 743, 98, uv(0, 96), uv(256, 152)))
        layers += [quad(-327, -125, 653, 250, uv(*a), uv(*b)) for a, b in (
            ((512, 96), (256, 248)), ((256, 152), (0, 304)),
            ((256, 248), (512, 400)))]
        local = [quad(-380, -192, 760, 384, uv(0, 224), uv(64, 288)),
                 quad(-384, -190, 768, 380, uv(0, 224), uv(64, 288)),
                 quad(-556, -10, 1112, 20, uv(0, 432), uv(64, 496)),
                 quad(-200, -125, 400, 250, uv(512, 96), uv(256, 248))]
        # Reusing the first UV pair must not exempt a local strip, a
        # shifted tint, the wrong animation frame or an untilted sky.
        local += [quad(-320, -16, 640, 32, uv(0, 96), uv(256, 152)),
                  quad(-320, 0, 640, 40, uv(512, 96), uv(256, 248)),
                  quad(-384, 0, 700, 24, uv(432, 384), uv(496, 512)),
                  quad(-699, -10, 700, 20, uv(0, 432), uv(64, 496)),
                  quad(-384, 0, 680, 384, uv(0, 224), uv(64, 288)),
                  quad(-384, -191, 768, 384, uv(0, 224), uv(64, 288)),
                  quad(-384, 0, 768, 511, uv(432, 384), uv(496, 512)),
                  quad(-699, -174, 886, 188, uv(0, 432), uv(64, 496)),
                  quad(-327, -125, 653, 250, uv(0, 96), uv(256, 152))]
        for layer in layers:
            changed = bytearray(layer)
            changed[176] ^= 16  # bottom right U differs by one pixel
            local.append(bytes(changed))
        with unittest.mock.patch.dict(self.programs, {"disc": self.disc_program()}):
            for layer in layers:
                scaled = self.run_packet(layer, False, "disc")
                self.assertNotEqual(scaled, layer)
                self.assertEqual(self.run_packet(layer, ed="disc"), layer)
                self.assertEqual(self.run_packet(layer, ed="best"), scaled)
                self.assertEqual(self.run_packet(layer, ed="sp"), scaled)
            for layer in local:
                self.assertEqual(self.run_packet(layer, ed="disc"), self.run_packet(layer, False, "disc"))

    def disc_program(self):
        """The SP disc's program, its language hooks left out."""
        defs = pnach.graphics_layout("sp")[0] | {"CAPTION_QUAD": 0x821C2C, "SP_EFFECTS": 1, "BITMAP_BEZEL": 1,
                                                 "BUILTIN_BITMAP": 0x7A0010,
                                                 "ARCHIVE_READ": 0x13A1F0, "EFFECT_LOADING": 0x62AA80}
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "lang_hook.S").write_text(".set noreorder\n.set noat\n.text\n")
            (work / "aspect_text.inc").touch()
            (work / "gallery.inc").write_text(
                "gallery_chunks: .word 240,0x1000,0x200,0x900, 268,0x2468ac0,0xc0000,0x140000, 0\n")
            code, hud, sy = build.assemble(work, defs, BASE, hud=BASE + 0x8000)
            code = code.ljust(0x8000, b"\0") + hud
        return code, sy

    def gallery_vm(self, effect=0, state=1, wide=1):
        """The SP program with one effect of the pool active, at its last slot: the scan reaches the whole pool."""
        code, sy = self.disc_program()
        vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
        vm.mem_map(0, 0x900000)
        vm.mem_write(BASE, code)
        vm.mem_write(sy["wide_enabled"], struct.pack("<I", wide))
        slot = 0x629BB0 + 39 * 80
        vm.mem_write(slot, struct.pack("<I", 1))
        vm.mem_write(slot + 44, struct.pack("<H", effect))
        vm.mem_write(slot + 60, bytes([state]))
        vm.reg_write(UC_MIPS_REG_SP, 0x800000)
        return vm, sy

    def test_gallery_reads_the_wide_chunk(self):
        for loading, wide, alloc, read in [(268, 1, 0x140000, (0x2468AC0, 0xC0000)), (240, 1, 0x900, (0x1000, 0x200)),
                                         (268, 0, 111, (222, 333)), (241, 1, 111, (222, 333)), (0, 1, 111, (222, 333))]:
            with self.subTest(effect=loading, wide=wide):
                vm, sy = self.gallery_vm(wide=wide)
                vm.mem_write(0x62AA80, struct.pack("<I", loading))
                for start, end, registers, expected in [
                        ("gallery_alloc", 0x1003D0, (UC_MIPS_REG_A0,), (alloc,)),
                        ("gallery_read", 0x13A1F0, (UC_MIPS_REG_A1, UC_MIPS_REG_A2), read)]:
                    for register, value in zip(registers, (111,) if len(registers) == 1 else (222, 333)):
                        vm.reg_write(register, value)
                    others = [r for r in (*range(UC_MIPS_REG_A0, UC_MIPS_REG_A0 + 4), *range(UC_MIPS_REG_T0, UC_MIPS_REG_T0 + 8))
                              if r not in registers]
                    for register in others:  # arguments of the call go on in $t0
                        vm.reg_write(register, 0x1000 + register)
                    vm.reg_write(UC_MIPS_REG_RA, DATA)
                    vm.emu_start(sy[start], end, count=200)
                    self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), end)
                    self.assertEqual(vm.reg_read(UC_MIPS_REG_RA), DATA)
                    self.assertEqual(tuple(map(vm.reg_read, registers)), expected)
                    self.assertEqual([vm.reg_read(r) for r in others], [0x1000 + r for r in others])

    def test_gallery_field(self):
        picture = quad(-430, -112, 860, 224, 0, 0x8000)
        for effect, state, playing in [(268, 1, 1), (240, 1, 1), (268, 2, 0), (239, 1, 0), (0, 1, 0)]:
            with self.subTest(effect=effect, state=state):
                vm, sy = self.gallery_vm(effect, state)
                vm.reg_write(UC_MIPS_REG_RA, DATA)
                vm.emu_start(sy["gallery_field"], DATA, count=20000)
                self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), DATA)
                for name in ("gallery_playing", "map_drawn"):
                    self.assertEqual(struct.unpack("<I", vm.mem_read(sy[name], 4))[0], playing)
        vm, sy = self.gallery_vm(268)
        vm.mem_write(sy["gallery_playing"], struct.pack("<I", 1))
        matte = words(0x3023400000008001, 0x441, 0, 128 << 32, 0x790000006C00, 0, 0x870000009400, 0)
        scene = picture + matte + picture
        vm.mem_write(DATA, scene)
        for register, value in ((UC_MIPS_REG_RA, 1), (UC_MIPS_REG_A1, DATA), (UC_MIPS_REG_A0, DATA + len(scene)),
                                (UC_MIPS_REG_V0, 0), (UC_MIPS_REG_V1, 0)):
            vm.reg_write(register, value)
        vm.emu_start(sy["hud_tag"], sy["hud_finish"], count=30000)
        out = bytes(vm.mem_read(DATA, len(scene)))
        for at in (0, len(picture + matte)):
            for corner in range(at + 48, at + 240, 48):
                (x, y), (x0, y0) = (struct.unpack_from("<H2xH", data, corner) for data in (out, scene))
                self.assertAlmostEqual(x - 0x8000, (x0 - 0x8000) * .75, delta=1)
                self.assertEqual(y, y0)
        self.assertEqual(out[len(picture):len(picture + matte)], matte)  # a fill of the whole field

    def test_picture_left_on_screen_keeps_its_sides(self):
        def matte(color, alpha=128):
            return words(0x3023400000008001, 0x441, color | color << 32, color | alpha << 32,
                         0x790000006C00, 0, 0x870000009400, 0)
        picture = quad(-430, -112, 860, 224, 0, 0x8000)
        white, black = matte(0xF8), matte(0)
        # last field (0 side panels, 1 none, 2 flash or effect), map, packets -> map, last field, white stays wide
        for before, field, packets, *expected in [
                (1, 1, white, 1, 2, 1), (1, 1, matte(0x40, 64), 1, 1, None), (1, 1, black, 1, 1, None),
                (1, 0, white, 1, 2, 1), (0, 0, white, 0, 0, 0),        # the map goes away behind the flash; a menu's flash
                (2, 0, b"", 1, 2, None), (1, 0, b"", 1, 1, None), (0, 0, b"", 0, 0, None),
                (2, 0, picture, 1, 1, None), (1, 0, picture, 0, 0, None), (1, 0, black, 0, 0, None)]:
            with self.subTest(before=before, field=field, packets=len(packets), expected=expected):
                vm, sy = self.gallery_vm()
                vm.mem_write(sy["field_wide"], struct.pack("<I", before))
                vm.mem_write(sy["map_drawn"], struct.pack("<I", field))
                vm.mem_write(DATA, packets)
                sp = 0x7F0000
                vm.mem_write(sp, struct.pack("<2Q8I", DATA, DATA + len(packets), 0, 128, 0, 0, 0, 0, 0, 0))
                for register, value in ((UC_MIPS_REG_SP, sp), (UC_MIPS_REG_RA, field), (UC_MIPS_REG_A1, DATA),
                                        (UC_MIPS_REG_A0, DATA + len(packets)), (UC_MIPS_REG_V0, 0), (UC_MIPS_REG_V1, 0)):
                    vm.reg_write(register, value)
                end = next(a for a in range(sy["hud_finish_state"], sy["hud_fixed"], 4)
                           if struct.unpack("<I", vm.mem_read(a, 4))[0] >> 16 == 0x1BE0)  # blez $ra: the panels or not
                vm.emu_start(sy["hud_tag"], end, count=30000)
                self.assertIn(end - vm.reg_read(UC_MIPS_REG_PC), (0, 4))  # Unicorn may not count the last store
                state = [struct.unpack("<I", vm.mem_read(sy[name], 4))[0] for name in ("map_drawn", "field_wide")]
                self.assertEqual(state, expected[:2])
                self.assertEqual(vm.reg_read(UC_MIPS_REG_RA), expected[0])
                if expected[2] is not None:
                    self.assertEqual(bytes(vm.mem_read(DATA, len(packets))) == packets, bool(expected[2]))

    def test_dx_mattes_require_field_width(self):
        def strip(x, width, y, height, uv):
            packet = words(0xC0AE400000008001, 0x431431431431)
            for dx, dy in ((0, 0), (width, 0), (0, height), (width, height)):
                packet += words(0, 128 << 32, uv, 0,
                                0x8000 + (x + dx) * 16 | (0x8000 + (y + dy) * 16) << 32, 0)
            return packet

        for y, height, uv, x, width in [(-101, 72, 0xA8000000200, -358, 704),
                                         (29, 72, 0xA8000000200, -346, 704),
                                         (-53, 106, 0xA8000000230, -333, 665),
                                         (-53, 106, 0xC8000001900, -333, 665)]:
            with self.subTest(y=y, uv=uv):
                full = strip(x, width, y, height, uv)
                self.assertEqual(self.run_packet(full), full)
                local = strip(-100, 200, y, height, uv)
                out = self.run_packet(local)
                self.assertEqual(struct.unpack_from("<H", out, 48)[0], 0x8000 - 75 * 16)

    def test_bitmap_and_vector_layouts(self):
        defs, hooks, _ = pnach.graphics_layout("best")
        for bitmap, hd in ((False, False), (True, False), (True, True)):
            lines, code, sy = pnach.compile_program("best", BASE, defs, hooks, {},
                                                    bitmap=bitmap, hd=hd)
            self.assertEqual("bezel_shapes" in sy, not bitmap)
            self.assertEqual(any("BEZEL PALETTE" in line for line in lines), not bitmap)
            if bitmap:
                offset = 4096 if hd else pnach.CODE_BYTES
                self.assertEqual(sy["bitmap_pixels"], BASE + offset)
                self.assertLessEqual(len(code), offset)

    def test_map_fader_and_script_tint(self):
        for z in (0x0FFFFFF0, 0x0FFFF9B0):
            for color in (0, 64, 128, 255):
                c = color | (color << 32)
                p = words(0x3023400000008001, 0x441, c, color | (128 << 32),
                          0x790000006C00, z, 0x870000009400, z)
                self.assertEqual(self.run_packet(p), p)
                self.assertEqual(struct.unpack_from("<H", self.run_packet(p, False), 32)[0], 0x7100)

    def test_battle_shutter_gradient_and_portrait_dim(self):
        # Best stage 3. The shutter and its gradient share Z, but not NREG.
        # Any other depth must still be centered: 0x819A0 was once kept too, and
        # Getter Dragon's (TWP 305) panels came out wider than their pilots.
        for ed in self.programs:
            for edge, middle in ((0x6200, 0x7600), (0x9E00, 0x8A00)):
                for z in (0x81FF0, 0x81E00, 0x819A0, 0x81EC0):
                    strip = words(0x50A2400000008001, 0x44441, 0, 128 << 32,
                                  0x790000000000 | edge, z, 0x790000000000 | middle, z,
                                  0x870000000000 | edge, z, 0x870000000000 | middle, z)
                    out = self.run_packet(strip, 4, ed)
                    self.assertEqual(out == strip, z in (0x81FF0, 0x81E00))
                    self.assertNotEqual(self.run_packet(strip, 0, ed), strip)
                end = middle + (2560 if edge < middle else -2560)
                gradient = words(0x60A6400000008001, 0x441441, 0, 128 << 32,
                                 0x790000000000 | middle, 0x1000081FF0,
                                 0x870000000000 | middle, 0x1000081FF0,
                                 0, 0, 0x790000000000 | end, 0x1000081FF0,
                                 0x870000000000 | end, 0x1000081FF0)
                self.assertEqual(self.run_packet(gradient, 4, ed), gradient)
                self.assertNotEqual(self.run_packet(gradient, 1, ed), gradient)

    def test_disc_switch(self):
        """The disc's program, its language hooks left out, in 4:3 and in 16:9."""
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "lang_hook.S").write_text(".set noreorder\n.set noat\n.text\n")
            (work / "aspect_text.inc").touch()
            for ed in pnach.SERIAL:
                quad = 0x821C2C if ed == "sp" else 0x791C2C
                defs = pnach.graphics_layout(ed)[0] | {"CAPTION_QUAD": quad, "BITMAP_BEZEL": 1,
                                                       "BUILTIN_BITMAP": 0x7A0010}
                code, _, sy = pnach.assemble(work, defs, BASE)
                for wide in (0, 1):
                    with self.subTest(edition=ed, wide=wide):
                        self.check_disc_switch(code, sy, quad, wide)

    def check_disc_switch(self, code, sy, quad, wide):
        def word(name):
            return struct.unpack("<I", vm.mem_read(sy[name], 4))[0]

        stack, packet = 0x880000, backdrop()
        vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
        vm.mem_map(0, 0x900000)
        vm.mem_write(BASE, code)
        vm.mem_write(DATA, packet)
        vm.mem_write(stack - 64, b"\x55" * 128)
        vm.mem_write(sy["wide_enabled"], struct.pack("<I", wide))
        vm.mem_write(sy["menu_size"], struct.pack("<I", 80))
        vm.reg_write(UC_MIPS_REG_SP, stack)
        vm.reg_write(UC_MIPS_REG_A0, DATA + len(packet))
        vm.emu_start(sy["hud_submit"], sy["HUD_SUBMIT"], count=100)
        self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), sy["HUD_SUBMIT"])
        self.assertEqual([struct.unpack("<h", vm.mem_read(quad + at, 2))[0] for at in (4, 8, 12, 16)],
                         [-190, 191, 191, -190] if wide else [-254, 254, 254, -254])
        self.assertEqual(vm.mem_read(DATA, len(packet)), packet)
        self.assertEqual(vm.reg_read(UC_MIPS_REG_SP), stack - 48 * wide)
        if not wide:
            self.assertEqual(vm.mem_read(stack - 64, 128), b"\x55" * 128)
            self.assertEqual(word("menu_size"), 0)
        vm.emu_start(sy["battle_layer"], sy["BATTLE_DRAW"], count=20)
        self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), sy["BATTLE_DRAW"])
        self.assertEqual(word("map_drawn"), 4 * wide)

    def test_battle_row_period_and_exit(self):
        from unicorn.mips_const import UC_MIPS_REG_A3
        for ed, (code, sy) in self.programs.items():
            vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
            vm.mem_map(0, 0x900000)
            vm.mem_write(BASE, code)
            vm.reg_write(UC_MIPS_REG_SP, DATA)
            vm.mem_write(DATA + 22, b"\xa0")
            for period in (960, 1024, 1440):
                vm.reg_write(UC_MIPS_REG_A0, period)
                vm.reg_write(UC_MIPS_REG_A3, DATA)
                vm.mem_write(DATA + 272, struct.pack("<I", period - 480))
                end = sy["BATTLE_CULL"] - 0x110
                vm.emu_start(sy["battle_row"], end, count=24)
                self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), end)
                self.assertEqual(vm.reg_read(UC_MIPS_REG_A3), 160)
                self.assertEqual(vm.reg_read(UC_MIPS_REG_A0), 1120 if period == 960 else period)
                self.assertEqual(struct.unpack("<I", vm.mem_read(DATA + 272, 4))[0],
                                 544 if period == 960 else period - 480)
