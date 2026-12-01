"""Execute built-in cheat menu SELECT hold timing in Unicorn MIPS64."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN
    from unicorn.mips_const import (
        UC_MIPS_REG_A0, UC_MIPS_REG_GP, UC_MIPS_REG_PC,
        UC_MIPS_REG_RA, UC_MIPS_REG_SP,
    )
except ImportError:
    raise unittest.SkipTest("optional Unicorn MIPS64 runtime not installed")

ROOT = Path(__file__).resolve().parents[1]
CHEATS_DIR = ROOT / "tools" / "builtin_cheats"

MENU_BASE = 0x78C700
RETURN_ADDR = 0x141CAC
PAD_PRESSED = 0x59C24E
PAD_HELD = PAD_PRESSED - 2
HELP_COUNT = 0x6D4A08


def _assemble_menu() -> tuple[bytes, dict[str, int]]:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "language.inc").write_text(
            ".equ LANG_ID, 0x78c4c0\n"
            ".equ LANG_SET, 0x78b700\n"
            ".equ LANG_RESTORE, 0x78b720\n",
            encoding="utf-8",
        )
        (work / "edition.inc").write_text(
            ".equ PAD_BUF, 0x59c100\n"
            f".equ PAD_PRESSED, {PAD_PRESSED:#x}\n"
            ".equ PAD_REPEAT, 0x59c252\n"
            ".equ MB_CREATE, 0x36bbe0\n"
            ".equ MB_INPUT, 0x36bc30\n"
            ".equ MB_DRAW, 0x36bcc0\n"
            ".equ MB_DESTROY, 0x36bd50\n"
            ".equ TEXT_PASS, 0x13ac90\n"
            ".equ KVP_DRAW, 0x36b330\n"
            ".equ BOX_X, -0x2f\n"
            ".equ BOX_Y, -0x2e\n"
            ".equ ICON_SWITCH, 81\n"
            ".equ ICON_OK, 47\n"
            ".equ ICON_CANCEL, 39\n",
            encoding="utf-8",
        )
        (work / "native.inc").write_bytes((CHEATS_DIR / "original.inc").read_bytes())
        (work / "cheat_text.inc").write_text(
            "template_sc: .byte 0\n"
            "template_tc: .byte 0\n"
            ".align 2\n"
            "words_sc: .word 0\n"
            "words_tc: .word 0\n",
            encoding="utf-8",
        )
        subprocess.check_call([
            "mipsel-linux-gnu-as", "-EL", "-mips3", "-mabi=o64", "--fatal-warnings",
            "-I", str(work), "-I", str(CHEATS_DIR),
            "-o", str(work / "menu.o"), str(CHEATS_DIR / "menu.S"),
        ])
        subprocess.check_call([
            "mipsel-linux-gnu-ld", "-EL", f"-Ttext={MENU_BASE:#x}",
            "-e", "cheat_home", "-o", str(work / "menu.elf"), str(work / "menu.o"),
        ])
        subprocess.check_call([
            "mipsel-linux-gnu-objcopy", "-O", "binary", "-j", ".text",
            str(work / "menu.elf"), str(work / "menu.bin"),
        ])
        nm_out = subprocess.check_output(
            ["mipsel-linux-gnu-nm", str(work / "menu.elf")], text=True
        )
        syms = {
            parts[2]: int(parts[0], 16)
            for line in nm_out.splitlines()
            if len(parts := line.split()) == 3
        }
        return (work / "menu.bin").read_bytes(), syms


class BuiltinCheatsSelectTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not all(shutil.which(f"mipsel-linux-gnu-{t}") for t in ("as", "ld", "objcopy", "nm")):
            raise unittest.SkipTest("MIPS binutils not installed")
        cls.payload, cls.syms = _assemble_menu()

    def _make_vm(self) -> Uc:
        vm = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
        vm.mem_map(0, 32 << 20)
        vm.mem_write(MENU_BASE, self.payload)
        # Stubs: move v0, a0; jr ra; nop
        stub = struct.pack("<3I", 0x00801021, 0x03E00008, 0)
        for addr in (
            0x184890, 0x13F7E0, 0x36BBE0, 0x36BC30, 0x36BCC0,
            0x36BD50, 0x13AC90, 0x36B330, 0x78B700, 0x78B720,
        ):
            vm.mem_write(addr, stub)
        # Intermission top-menu state
        vm.mem_write(0x5957A0, struct.pack("<I", 0))           # HOME_STATE = 0
        vm.mem_write(0x5957A8, struct.pack("<I", 0x900000))    # HOME_ROOT
        # At 0x910000 + HOME_SLOT (-0x20f4) = 0x90df0c -> slot 0
        # At 0x900000 + HOME_TABLE (-0x2124) = 0x8fdedc -> 0x920000
        vm.mem_write(0x90DF0C, struct.pack("<I", 0))
        vm.mem_write(0x8FDEDC, struct.pack("<I", 0x920000))
        vm.mem_write(0x920008, struct.pack("<I", 0x930000))
        vm.mem_write(0x930014, struct.pack("<I", 0x287710))    # HOME_TOP
        # Map free-cursor state
        vm.mem_write(0x5586E1, b"\x01")                        # MAP_MODE = 1
        vm.mem_write(0x42B480, struct.pack("<I", 0x940000))    # CURSOR_ROOT
        vm.mem_write(0x940004, b"\x00\x00\x00")                # slot offset 0, free-cursor slot 0
        vm.mem_write(HELP_COUNT, struct.pack("<i", -1))
        return vm

    def _tick(self, vm: Uc, entry: str, held: int, pressed: int) -> None:
        vm.mem_write(PAD_HELD, struct.pack("<HH", held, pressed))
        vm.reg_write(UC_MIPS_REG_A0, 0x1000000)
        vm.reg_write(UC_MIPS_REG_SP, 0x1FFF000)
        vm.reg_write(UC_MIPS_REG_GP, 0x450000)
        vm.reg_write(UC_MIPS_REG_RA, RETURN_ADDR)
        vm.emu_start(self.syms[entry], RETURN_ADDR, count=5000)
        self.assertEqual(vm.reg_read(UC_MIPS_REG_PC), RETURN_ADDR)

    def _menu_open(self, vm: Uc) -> int:
        return vm.mem_read(self.syms["settings"] + 17, 1)[0]

    def _select_pending(self, vm: Uc) -> int:
        return vm.mem_read(self.syms["settings"] + 19, 1)[0]

    def _help_count(self, vm: Uc) -> int:
        return struct.unpack("<i", vm.mem_read(HELP_COUNT, 4))[0]

    def test_short_select_press_and_release_does_not_open_menu(self):
        for entry in ("cheat_home", "cheat_map"):
            with self.subTest(entry=entry):
                vm = self._make_vm()
                self._tick(vm, entry, 0x100, 0x100)
                self.assertEqual(self._select_pending(vm), 1)
                self.assertEqual(self._menu_open(vm), 0)
                for _ in range(238):
                    self._tick(vm, entry, 0x100, 0)
                    self.assertEqual(self._menu_open(vm), 0)
                    self.assertEqual(self._help_count(vm), -1)
                self.assertEqual(self._select_pending(vm), 239)
                # Release at frame 239 (before 240 frames / 4s)
                self._tick(vm, entry, 0, 0)
                self.assertEqual(self._select_pending(vm), 0)
                self.assertEqual(self._menu_open(vm), 0)

    def test_solitary_select_held_240_frames_opens_menu(self):
        for entry in ("cheat_home", "cheat_map"):
            with self.subTest(entry=entry):
                vm = self._make_vm()
                self._tick(vm, entry, 0x100, 0x100)
                for _ in range(238):
                    self._tick(vm, entry, 0x100, 0)
                self.assertEqual(self._menu_open(vm), 0)
                # Frame 240: menu opens automatically
                self._tick(vm, entry, 0x100, 0)
                self.assertEqual(self._menu_open(vm), 1)
                self.assertEqual(self._select_pending(vm), 0)
                self.assertEqual(self._help_count(vm), -1)

    def test_other_button_held_or_soft_reset_cancels_pending_select(self):
        for entry in ("cheat_home", "cheat_map"):
            with self.subTest(entry=entry):
                vm = self._make_vm()
                self._tick(vm, entry, 0x100, 0x100)
                self._tick(vm, entry, 0x100, 0)
                self.assertEqual(self._select_pending(vm), 2)
                # Soft reset chord L1+L2+R1+R2+SELECT+START (0x90f)
                self._tick(vm, entry, 0x90F, 0x80F)
                self.assertEqual(self._select_pending(vm), 0)
                self.assertEqual(self._menu_open(vm), 0)


if __name__ == "__main__":
    unittest.main()
