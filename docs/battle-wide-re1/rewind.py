"""Read-only ARMSX2 replay and host-model check for SP rewind_seq."""

import argparse
import csv
import ctypes as ct
import hashlib
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

from replay import BASE, F, ROOT, Armsx2Session
from verify import build_model


def capture(folder, output):
    with (ROOT / "decomp/sp/matching/controls/re1a.tsv").open() as f:
        baseline = list(csv.DictReader(f, delimiter="\t"))
    iso = ROOT / "build/iso/test/battle-wide-v4-sp.iso"
    card = ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2"
    output.mkdir(parents=True, exist_ok=False)
    with Armsx2Session(iso, card, output, command_timeout=180) as v:
        v.run(170)
        v.cmd("load " + str(folder / "pre.p2s"))
        for r in baseline:
            code = v.read_ram(int(r["address"], 0), int(r["size"]))
            assert hashlib.sha256(code).hexdigest() == r["original_sha256"], r
        for probe in (
            "2f3d60 a0:28",
            "2f3d68 v1:5",
            "2f3db4 a0:28",
            "2ff748 a0:28",
            "2ff760",
            "2ff778",
            "143ba8",
            "432048",
            "42f9b4",
        ):
            v.cmd("trace " + probe)
        start = v.frame
        v.press("start")
        finished = False
        with (output / "trace.jsonl").open("wb") as stream:
            for t in range(300, 14401, 300):
                v.run(start + t - v.frame)
                part = output / "part"
                v.cmd("tracedump " + str(part))
                for line in part.read_bytes().splitlines():
                    row = json.loads(line)
                    stream.write(line + b"\n")
                    pc = int(row["pc"], 16)
                    if pc == 0x143BA8:
                        finished = True
                    if finished and pc == 0x432048 and int(row["s0"], 16) == 0:
                        break
                else:
                    continue
                break
            else:
                raise TimeoutError(folder)
        assert int.from_bytes(v.read_ram(0x5A2BB8, 4), "little") == 73
        (output / "complete").write_text(str(row["frame"] - start))


def check(lib, output, meta):
    twp = (F / "raw" / f"TWP{meta['n']:04}").read_bytes()
    assert hashlib.sha256(twp).hexdigest() == meta["sha256"]
    viewer = int((output / "complete").read_text())
    resets = []
    ram = memoryview(bytearray(1 << 25))
    ee = (ct.c_void_p * 3)(ct.addressof(ct.c_char.from_buffer(ram)), None, None)
    calls = Counter()
    cursor = mode = result = after = None
    accepted = finished = returned = reset = False
    with (output / "trace.jsonl").open() as f:
        for row in map(json.loads, f):
            pc = int(row["pc"], 16)
            if pc == 0x42F9B4:
                assert int(row["v0"], 16) == 0
                accepted = True
            elif pc == 0x143BA8:
                finished = True
            elif pc == 0x432048 and finished and int(row["s0"], 16) == 0:
                returned = True
                start = row["frame"] - viewer
            elif pc == 0x2F3D60:
                assert cursor is None and int(row["ra"], 16) == 0x2FF748
                cursor = int(row["a0"], 16)
                assert 0 < cursor <= len(ram) - 28
                ram[cursor : cursor + 28] = bytes.fromhex(row["mem"]["a0:28"])
            elif pc == 0x2F3D68:
                assert cursor and mode is None
                group = int(row["v1"], 16)
                assert 0 < group <= len(ram) - 5
                assert group == int.from_bytes(ram[cursor + 16 : cursor + 20], "little")
                ram[group : group + 5] = bytes.fromhex(row["mem"]["v1:5"])
                mode = ram[group + 1]
            elif pc == 0x2F3DB4:
                # Mode 2 has already stored the timer. The next instruction
                # replaces a0 with the group pointer, with no more stores.
                assert mode == 2 and after is None and int(row["a0"], 16) == cursor
                after = bytes.fromhex(row["mem"]["a0:28"])
            elif pc == 0x2FF748:
                assert mode is not None and result is None
                result = int(row["v0"], 16)
                assert lib.rewind_sequence(ee, cursor) == result
                if mode != 2:
                    assert after is None and int(row["a0"], 16) == cursor
                    after = bytes.fromhex(row["mem"]["a0:28"])
                assert ram[cursor : cursor + 28] == after
                reset = False
            elif pc == 0x2FF760:
                assert result == 2 and not reset
                offset = group - BASE
                local = 0 <= offset <= len(twp) - 5 and (
                    ram[group : group + 5] == twp[offset : offset + 5]
                )
                resets.append((row["frame"], hex(offset) if local else "other"))
                reset = True
            elif pc == 0x2FF778:
                assert result is not None and reset == (result == 2)
                calls[mode, result] += 1
                cursor = mode = result = after = None
    assert accepted and returned and calls and cursor is None
    assert set(calls) <= {(0, 0), (1, 1), (2, 0), (2, 2)}
    return [
        sum(calls.values()),
        calls[0, 0],
        calls[1, 1],
        calls[2, 0],
        calls[2, 2],
        viewer,
        " ".join(str(frame - start) for frame, _ in resets),
        " ".join(pos for _, pos in resets),
    ]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks require assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument(
        "--trace-root", type=Path, help="parent directory for re1a-<run> traces"
    )
    parser.add_argument(
        "--capture",
        action="store_true",
        help="capture into a new re1a-<run> directory before checking the trace",
    )
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        "twp calls mode0_ret0 mode1_ret1 mode2_ret0 mode2_ret2 viewer resetFrames groupOffsets".split()
    )
    with tempfile.TemporaryDirectory() as tmp:
        model = build_model(tmp)
        for path in args.runs:
            run = path.resolve(strict=True)
            out = (args.trace_root or run.parent).resolve() / ("re1a-" + run.name)
            metadata = json.loads((run / "run.json").read_text())
            if args.capture:
                capture(run, out)
            writer.writerow([metadata["n"], *check(model, out, metadata)])
