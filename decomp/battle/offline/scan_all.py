"""Serial scan with resumable stamps and optional pressure guards on Darwin."""

import gzip
import json
import os
import sys
import time
from pathlib import Path

from branches import primary, scan
from common import guard, save
from counterpart import counterpart


def extra():
    for path in sorted(Path("slots").glob("*.json"), key=lambda p: int(p.stem)):
        seen = set()
        items = json.loads(path.read_bytes())
        for q in sorted(
            items,
            key=lambda r: (not r["selected"], not bool(r["record"]), r["u"], r["slot"]),
        ):
            if q["signature"] in seen:
                continue
            seen.add(q["signature"])
            if not q["selected"]:
                yield q["key"], q


def run(items, d, lower, original):
    sim = os.environ.get("SIM", "./sim")
    d, lower, original = map(Path, [d, lower, original])
    for p in (d, lower, original):
        p.mkdir(exist_ok=True)
    t0 = time.monotonic()
    total = count = 0
    for i, (k, row) in enumerate(items):
        name = k + ".json"
        p = d / name
        bottom = lower / name
        if p.exists() and bottom.exists():
            continue
        guard()
        if not p.exists():
            result = scan(d, k, row, sim, 21, False, not bottom.exists())
            if "error" in result:
                raise RuntimeError(result)
        if not bottom.exists():
            if (d / (k + ".bands.gz")).is_file():
                q = json.loads(p.read_bytes())
                if (lower / (k + ".bands.gz")).exists():
                    assert (
                        gzip.open(lower / (k + ".bands.gz")).read()
                        == gzip.open(d / (k + ".bands.gz")).read()
                    )
                else:
                    os.link(d / (k + ".bands.gz"), lower / (k + ".bands.gz"))
                save(bottom, q | dict(bottom=True))
            else:
                result = scan(lower, k, row, sim, 21, True, False)
                if "error" in result:
                    raise RuntimeError(result)
        total += row["summary"]["frames"]
        count += 1
        if count % 10 == 1:
            print(
                d,
                i + 1,
                len(items),
                k,
                count,
                total,
                round(time.monotonic() - t0, 1),
                flush=True,
            )
    print(d, len(items), count, total, round(time.monotonic() - t0, 1), flush=True)
    count = 0
    for i, (k, row) in enumerate(items):
        if (original / (k + ".json")).exists():
            continue
        guard()
        result = counterpart((k, row), d, original)
        assert result is not None
        count += 1
        if count % 50 == 1:
            print(
                original,
                i + 1,
                len(items),
                count,
                round(time.monotonic() - t0, 1),
                flush=True,
            )
    print(original, len(items), count, round(time.monotonic() - t0, 1), flush=True)


if __name__ == "__main__":
    main = list(primary())
    aliases = list(extra())
    if len(sys.argv) > 1:
        ids = set(sys.argv[1:])
        main = [it for it in main if it[0] in ids]
        aliases = [it for it in aliases if str(it[1]["n"]) in ids]
    print(
        len(main),
        len(aliases),
        sum(r["summary"]["frames"] for k, r in aliases),
        flush=True,
    )
    run(main, "primary", "lower", "original")
    run(aliases, "different", "diff_lower", "diff_original")
