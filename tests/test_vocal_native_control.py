"""Compare native/music_control.c with the original machine code of all three games.

Both sides get the same random variables and arguments; every outgoing call with its
arguments, the return value and every variable afterwards must agree. The original runs
in Unicorn with the quadword saves (sq/lq) narrowed to 64 bits and all calls that leave
the music control layer stubbed. Needs a host C compiler, Unicorn and the original ELFs.
"""
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import tempfile
import unittest

try:
    from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS64, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE
    from unicorn import mips_const as M
except ImportError:
    raise unittest.SkipTest("optional Unicorn MIPS64 runtime not installed")

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "tools/special_disc/vocal_bgm/native"
MAP = json.loads((NATIVE / "music_control.json").read_text())
ELF = {"sp": "work/disc/special-disc/SLPS_259.20", "z": "work/disc/SLPS_258.87",
       "best": "work/analysis/v040-best-chart-20260909/best/SLPS_732.70"}
SIZES = {n: 4 for n in ("music_state play_state control_request fade_type fade_left fade_total song_paused song_arg "
                        "request_kind load_now load_wait disc_busy scene").split()}
SIZES |= dict(current_song=1, previous_song=1, song_file=4, song_entry=4, iop_sq=4, iop_hd=4, cue_bank=2, cue_file=2,
              queue=48, seq_args=64, song_files=104, song_base=2, seq_offsets=4096, song_params=1536, fade_gain=4)
STOP, STACK = 0x1f00000, 0x1ff0000
CASES = 60


def words(*v):
    return struct.pack(f"<{len(v)}i", *v)


class Original:
    def __init__(self, edition):
        i = MAP["editions"].index(edition)
        self.fn = {n: int(a[i], 16) for n, a in MAP["functions"].items()}
        self.var = {n: int(a[i], 16) for n, a in MAP["variables"].items()}
        self.stub = {int(a[i], 16): n for n, a in MAP["called"].items()}
        elf = (ROOT / ELF[edition]).read_bytes()
        self.u = u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS64 | UC_MODE_LITTLE_ENDIAN)
        u.mem_map(0, 32 << 20)
        phoff, phnum = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<H", elf, 44)[0]
        for k in range(phnum):
            kind, off, va, _, size = struct.unpack_from("<5I", elf, phoff + 32 * k)
            if kind == 1:
                u.mem_write(va, elf[off:off + size])
        for lo, hi in ((self.fn["request_song"], self.fn["music_request_fade"] + 0x28),
                       (self.fn["music_start"], self.fn["music_update"] + 0xd00)):
            code = bytearray(u.mem_read(lo, hi - lo))
            for k in range(0, len(code), 4):
                w = struct.unpack_from("<I", code, k)[0]
                if w >> 26 in (0x1e, 0x1f):
                    struct.pack_into("<I", code, k, w & 0x3ffffff | (0x37 if w >> 26 == 0x1e else 0x3f) << 26)
            u.mem_write(lo, bytes(code))
        for a in self.stub:
            u.mem_write(a, struct.pack("<II", 0x03e00008, 0))
        u.reg_write(M.UC_MIPS_REG_CP0_STATUS, u.reg_read(M.UC_MIPS_REG_CP0_STATUS) | 0x20000000)
        # The EE FPU always rounds toward zero, in cvt.w.s too: ctc1 $t0, $31 with RM=1.
        u.mem_write(STOP - 8, struct.pack("<II", 0x44c8f800, 0))
        u.reg_write(M.UC_MIPS_REG_T0, 1)
        u.emu_start(STOP - 8, STOP, count=2)
        self.gp = int(MAP["gp"][i], 16)
        u.hook_add(UC_HOOK_CODE, self.call)

    def call(self, u, pc, size, _):
        name = self.stub.get(pc)
        if not name:
            return
        a = [u.reg_read(r) & 0xffffffff for r in (M.UC_MIPS_REG_A0, M.UC_MIPS_REG_A1, M.UC_MIPS_REG_A2, M.UC_MIPS_REG_A3)]
        ret, text = 0, None
        if name in ("seq_rpc", "seq_rpc_async"):
            if a[0] & 0x1000:
                assert a[1] == self.var["seq_args"]
                s = struct.unpack("<16I", u.mem_read(a[1], 64))
                if a[0] != 0x9070:  # BD upload, part of the file reads left out of the C
                    text = "%s %x %x %x %x %x %x" % ("args" if name == "seq_rpc" else "async", a[0], s[0], s[3], s[4], s[5], s[6])
            else:
                text = "seq %x %x" % (a[0], a[1])
                if a[0] == 0x8090 and self.busy:
                    ret, self.busy = self.busy, self.busy - 1
        elif name == "rpc_busy":
            assert a[0] == self.var["seq_client"]
            text, ret = "poll", self.rpc_result
        elif name == "sd_param":
            text = "sd %x %x %x %x" % tuple(a)
        elif name == "copy_name":
            assert a[0] == self.var["seq_args"] + 32
            text = "name"
        elif name == "open_range":
            text = "files %x %x" % (a[1], a[2])
        elif name == "flag_test":
            text, ret = "flag? %x" % a[0], self.flag
        elif name == "flag_clear":
            text = "flag- %x" % a[0]
        elif name == "mark_song_heard":
            text = "heard %x" % a[0]
        elif name == "dma_busy":
            ret = -1
        elif name in ("malloc", "iop_alloc"):
            ret = 0x1000
        if text:
            self.log.append(text)
        u.reg_write(M.UC_MIPS_REG_V0, ret)

    def run(self, name, args, busy, rpc_result, flag, values):
        self.busy, self.rpc_result, self.flag, self.log = busy, rpc_result, flag, []
        u = self.u
        for n, v in values.items():
            u.mem_write(self.var[n], v)
        u.reg_write(M.UC_MIPS_REG_GP, self.gp)
        u.reg_write(M.UC_MIPS_REG_SP, STACK)
        u.reg_write(M.UC_MIPS_REG_RA, STOP)
        for r, v in zip((M.UC_MIPS_REG_A0, M.UC_MIPS_REG_A1, M.UC_MIPS_REG_A2, M.UC_MIPS_REG_A3, M.UC_MIPS_REG_T0, M.UC_MIPS_REG_T1), args):
            u.reg_write(r, v)
        u.reg_write(M.UC_MIPS_REG_V0, 0)
        u.emu_start(self.fn[name], STOP, count=20000)
        assert u.reg_read(M.UC_MIPS_REG_PC) == STOP, name
        returns = name in ("request_song", "music_update")
        self.log.append("ret %x" % (u.reg_read(M.UC_MIPS_REG_V0) & 0xffffffff if returns else 0))
        return self.log, {n: bytes(u.mem_read(self.var[n], len(v))) for n, v in values.items()}


def cases(seed):
    rnd = random.Random(seed)
    pick = rnd.choice
    todo = [("music_update", s) for s in (0, 1, 2, 3, 4, 5, 6, 7)]
    todo += [(n, None) for n in ("music_start", "music_stop", "load_song", "music_next_request", "music_request_control",
                                 "music_request_fade", "request_song")]
    for name, state in todo:
        for _ in range(CASES):
            total = rnd.randint(1, 120)
            v = dict(music_state=pick((0, 0, 1, 5, 6, 200)) if state is None else state, play_state=pick((0, 1, 2, 3)),
                     control_request=rnd.randint(0, 4), fade_type=rnd.randint(0, 3), fade_left=pick((1, rnd.randint(1, total))),
                     fade_total=total, song_paused=rnd.randint(0, 2), song_arg=rnd.randint(0, 9), request_kind=rnd.randint(0, 4),
                     load_now=rnd.randint(0, 2), load_wait=rnd.randint(0, 99), disc_busy=pick((0, 0, 0, 1)), scene=pick((8, 57, 61, 20)))
            v = {n: words(x) for n, x in v.items()}
            v.update(current_song=bytes([pick((0, 3, 9, rnd.randint(0, 100)))]), previous_song=bytes([rnd.randint(0, 100)]),
                     song_file=words(rnd.randint(0, 100)), song_entry=words(rnd.randint(0, 400)),
                     iop_sq=words(rnd.randint(1, 1 << 21)), iop_hd=words(rnd.randint(1, 1 << 21)),
                     cue_bank=struct.pack("<h", rnd.randint(0, 5)), cue_file=struct.pack("<h", rnd.randint(0, 200)),
                     queue=b"".join(struct.pack("<6h", pick((-2, 3, 9)), rnd.randint(0, 1), rnd.randint(0, 9), rnd.randint(0, 1),
                                                pick((1, 3, 3, 4)), rnd.randint(0, 5)) for _ in range(4)),
                     seq_args=rnd.randbytes(64), song_files=bytes(pick((0, rnd.randint(1, 100))) for _ in range(104)),
                     song_base=struct.pack("<H", rnd.randint(0, 600)),
                     seq_offsets=words(*(k * 0x800 + rnd.randint(0, 0x7ff) for k in range(1024))),
                     song_params=rnd.randbytes(1536), fade_gain=struct.pack("<f", pick((.5, .5, .6))))
            a = dict(music_update=[pick((1, 1, 1, 0))], load_song=[rnd.randint(0, 2)], music_request_control=[rnd.randint(1, 3)],
                     music_request_fade=[rnd.randint(1, 2), rnd.randint(1, 120)],
                     request_song=[pick((-2, 3, 9)), rnd.randint(0, 1), rnd.randint(0, 9), rnd.randint(0, 1), pick((1, 3, 3)), rnd.randint(0, 5)]).get(name, [])
            yield name, a + [0] * (6 - len(a)), rnd.randint(0, 3), pick((0, 0, 1, -1)), pick((0, 0, 0, 1)), {n: v[n] for n in SIZES}


class NativeControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("CC", "cc"))
        if compiler is None:
            raise unittest.SkipTest("host C compiler required")
        tmp = tempfile.TemporaryDirectory(prefix="vocal-native-test-")
        cls.addClassCleanup(tmp.cleanup)
        cls.compiler, cls.out = compiler, Path(tmp.name)

    def compare(self, edition):
        if not (ROOT / ELF[edition]).exists():
            self.skipTest("original executable not available")
        binary = self.out / edition
        subprocess.run([self.compiler, "-O1", "-Wall", "-Werror", "-ffp-contract=off", f"-DSCENE_NOT_HEARD={61 if edition == 'sp' else 57}",
                        "-I", str(NATIVE), str(NATIVE / "music_control.c"), str(ROOT / "tests/fixtures/vocal_native_control_host.c"),
                        "-o", str(binary)], check=True, capture_output=True, text=True)
        todo = list(cases(edition))
        text = "".join(f"{n} {' '.join(map(str, a))} {b} {r} {f}\n" + "".join(v.hex() + "\n" for v in d.values())
                       for n, a, b, r, f, d in todo)
        done = subprocess.run([str(binary)], input=text, capture_output=True, text=True, check=True).stdout.split("\n")
        original, at, seen = Original(edition), 0, set()
        for case in todo:
            log = []
            while not done[at].startswith("="):
                log.append(done[at])
                at += 1
            after = dict(zip(SIZES, (bytes.fromhex(x[1:]) for x in done[at:at + len(SIZES)])))
            at += len(SIZES)
            want_log, want = original.run(*case)
            if any(x.startswith("files") for x in want_log):  # the left-out file part uses these two for the BD upload
                for d in (after, want):
                    d["seq_args"] = d["seq_args"][:4] + d["seq_args"][12:]
            if edition != "sp" and case[0] == "request_song" and after["music_state"] == words(200):
                want_log[-1] = "ret 0" if want_log[-1] == "ret 3" else want_log[-1]  # see request_song
            self.assertEqual(log, want_log, case[:5])
            wrong = {n: (after[n].hex(" ", 4), want[n].hex(" ", 4)) for n in SIZES if after[n] != want[n]}
            self.assertEqual(wrong, {}, (case[:5], case[5]["music_state"][0]))
            seen.update(x.split()[0] for x in log)
        self.assertLessEqual({"seq", "args", "async", "poll", "sd", "files", "flag?", "flag-", "heard"}, seen)

    def test_sp(self):
        self.compare("sp")

    def test_original(self):
        self.compare("z")

    def test_best(self):
        self.compare("best")


if __name__ == "__main__":
    unittest.main()
