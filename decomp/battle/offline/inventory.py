"""Per-slot scope and de-duplication for the SP gallery. No ROM bytes are saved."""

import ctypes as ct
import mmap
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from common import RE1, R, csv_rows, get, load, table


def records():
    # Use the same C viewer list builder as RE1, separate from acceptance at Start.
    with tempfile.TemporaryDirectory(dir=".") as d:
        dll = Path(d).resolve() / "re1.so"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-shared",
                "-fPIC",
                *sorted((R / "decomp/sp/re1").glob("*.c")),
                "-o",
                dll,
            ],
            check=True,
        )
        lib = ct.CDLL(str(dll))
        lib.weapon_slots.argtypes = [ct.c_void_p, ct.c_int16, ct.POINTER(ct.c_int16)]
        with Path("start2/init.mem").open("rb") as f:
            memory = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_COPY)
            try:
                assert len(memory) == 0x2000000
                font = load(R / "config/encoding/zh-release-font-assignments.json")
                lookup = {
                    bytes.fromhex(x["code"]): x["character"]
                    for key in ("primary_assignments", "surface_alias_assignments")
                    for x in font[key]
                }
                addr = ct.addressof(ct.c_char.from_buffer(memory))
                ee = (ct.c_void_p * 3)(addr, 0, 0)
                # Verify the combo table is in bounds before looking it up in C.
                cursor = get(memory, 0x7639F0)
                assert 0x100000 <= cursor < 0x2000000
                while True:
                    assert cursor + 40 <= len(memory)
                    if get(memory, cursor, "H") == 0xFFFF:
                        break
                    cursor += 40
                siwp = Path("media/SIWP.BIN").read_bytes()

                def decode(p):
                    assert 0x100000 <= p < 0x2000000
                    buf = memory[p : p + 128].split(b"\0", 1)[0]
                    result = []
                    for k in range(0, len(buf), 2):
                        c = buf[k : k + 2]
                        # In-band width selectors surrounding the D.O.M.E. name.
                        if c in (b"\x34\x0e", b"\x34\x16"):
                            continue
                        result.append(lookup.get(c, c.decode("cp932", "replace")))
                    return "".join(result)

                expected = {int(r["TWP"]): r for r in csv_rows(RE1 / "selection.csv")}
                listed = set()
                for unit in range(853):
                    indices = (ct.c_int16 * 21)()
                    n = lib.weapon_slots(ee, unit, indices)
                    assert 0 <= n <= 21
                    listed.update((unit, k) for k in indices[:n])
                data = []
                for n, row in expected.items():
                    slots = load(f"slots/{n}.json")
                    assert sum(s["selected"] for s in slots) == 1
                    rendered = {}
                    subset = []
                    for s in sorted(
                        slots,
                        key=lambda r: (
                            not r["selected"],
                            not bool(r["record"]),
                            r["u"],
                            r["slot"],
                        ),
                    ):
                        u = s["u"]
                        k = s["slot"]
                        idx = s["record"]
                        assert (
                            get(siwp, (u * 21 + k) * 8, "H") == n
                            and get(memory, 0x791E00 + 42 * u + 2 * k, "H") == idx
                        )
                        gun = decode(get(memory, 0x79AA00 + 40 * idx)) if idx else ""
                        label = decode(get(memory, 7753600 + 347028 + 68 * u))
                        key = rendered.setdefault(
                            s["signature"], str(n) if s["selected"] else s["key"]
                        )
                        subset.append(
                            dict(
                                n=n,
                                u=u,
                                slot=k,
                                record=idx,
                                listed=int((u, k) in listed),
                                selected=int(s["selected"]),
                                key=key,
                                same_packets=int(s["same_packets"]),
                                same_script=int(s["same_script"]),
                                frames=s["summary"]["frames"],
                                unit=label,
                                weapon=gun,
                                signature=s["signature"],
                                route=s["route"],
                            )
                        )
                    assert len(subset) == int(row["siWpPairs"])
                    assert sum(i["listed"] for i in subset) == int(
                        row["listedPairs"]
                    ), (n, subset, row)
                    data.extend(subset)
                return data
            finally:
                memory.close()


def main():
    items = records()
    print(
        "slots",
        len(items),
        "outputs",
        len({s["key"] for s in items}),
        "listed",
        sum(q["listed"] for q in items),
        "attributes",
        Counter((bool(q["record"]), q["listed"], q["same_packets"]) for q in items),
    )
    print(
        "Selected labels",
        [
            (r["n"], r["unit"], r["weapon"])
            for r in items
            if r["selected"] and r["n"] in {111, 316, 688, 251}
        ],
    )
    print(
        "Missing or invalid",
        [
            (r["key"], r["unit"], r["weapon"])
            for r in items
            if (r["record"] and not r["weapon"]) or "�" in (r["weapon"] + r["unit"])
        ][:8],
    )
    (Path("receipts")).mkdir(exist_ok=True)
    table("receipts/slots.csv", items)


if __name__ == "__main__":
    main()
