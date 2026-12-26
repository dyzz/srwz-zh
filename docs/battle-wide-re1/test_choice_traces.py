"""Change nested weapon probes in copies of ordinary SP traces."""

import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path

from check_map_setup import addresses, checked, plan_for
from test_map_setup_traces import rejects


def verify(root):
    for case, role, prefix in (
        ("counter", "choose_form", "weapon"),
        ("triple", "secondary_form", "TRI"),
    ):
        path = root / "sp" / case
        meta = json.loads((path / "meta.json").read_text())
        with gzip.open(path / "trace.jsonl.gz") as fp:
            events = [json.loads(line) for line in fp]

        pc = addresses("sp", True)
        events, done, _, ram = checked("sp", pc, events, meta)

        def replay(rows):
            return plan_for("sp", case, pc, rows, done, ram)

        replay(events)
        k = next(i for i, r in enumerate(events) if r["name"] == role)
        tail = next(
            i for i, r in enumerate(events) if i > k and r["name"] == "after_" + role
        )
        if (tail - k) != (3 if case == "counter" else 5):
            raise ValueError("wrong test input")
        # A valid-shaped call can still use the wrong slot or return value.
        for j, field, why in (
            (k + 1, "a0", prefix + " slot"),
            (k + 2, "v0", prefix + " availability"),
            (
                tail,
                "v0",
                "preferred weapon" if case == "counter" else "TRI selected weapon",
            ),
            (k + 1, "ra", "return address"),
        ):
            bad = deepcopy(events)
            bad[j][field] = f"0x{int(bad[j][field], 16) ^ 1:08x}"
            rejects(lambda: replay(bad), why)
        missing = deepcopy(events)
        del missing[tail - 2 : tail]
        rejects(
            lambda: replay(missing),
            "incomplete weapon scan"
            if case == "counter"
            else "incomplete TRI weapon scan",
        )
        bad = deepcopy(events)
        # Exchange the two valid predicate return addresses as a pair.
        other = "triple" if case == "counter" else "counter"
        with gzip.open(root / "sp" / other / "trace.jsonl.gz") as fp:
            target = next(
                e["pc"]
                for e in map(json.loads, fp)
                if e["name"] == "after_weapon_available"
            )
        bad[k + 1]["ra"] = bad[k + 2]["pc"] = target
        rejects(
            lambda: replay(bad),
            "weapon probe caller" if case == "counter" else "TRI predicate caller",
        )
        print(case, "6 nested probe mutations rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    verify(parser.parse_args().root)
