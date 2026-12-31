"""Check all rear shadow layers in a saved, complete wide and 4:3 edge report.

Run on a fresh report *after* each edit, even when the selected shadow is
gone. A covered neighbour can become visible. The optional earlier report
explains which slots overlap. The decision always uses the new composite.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from baked_review import check, digest
from baked_shadow_layers import boundary_alerts, newly_visible


def unpack(data):
    """Accept baked_edges results and saved terrain or formation wrappers."""
    if "proof" in data:
        proof = data["proof"]
        check(data["key"] and data["contexts"] and data["frames"] > 0,
              "incomplete formation identity")
        check(bool(data["submitted"]) == bool(proof), "missing formation measurements")
        if not proof:
            # Only a formation with a verified empty submission list can omit the report.
            return {"counts": dict(visible=0, submitted=0, paired_owners=0, detached=0),
                    "shadows": []}
        check(proof["weapon"] == data["asset"] and proof["receipt"] == data["receipt"]
              and proof["edition"] == data["e"], "stale formation report")
        number, branch = data["key"].split("/")
        check(proof["n"] == int(number) and proof["source"] == f"scenes/{branch}/{number}",
              "different camera branch")
    elif "report" in data:
        proof = data["report"]
        check(data["receipt"] == proof["receipt"] and data["edition"] == proof["edition"]
              and data["job"]["n"] == proof["n"], "stale terrain report")
    else:
        proof = data
    counts, rows = proof["counts"], proof["shadows"]
    check(isinstance(rows, list) and len(rows) == counts["detached"],
          "truncated shadow measurements")
    check(0 <= counts["paired_owners"] <= counts["visible"] <= counts["submitted"]
          and counts["visible"] == counts["paired_owners"] + len(rows),
          "inconsistent visible draw counts")
    check(all(counts[k] == n for k, n in Counter(q["verdict"] for q in rows).items()),
          "inconsistent shadow verdict counts")
    return proof


def compare(current, previous=None):
    after = unpack(current)
    if previous is None:
        return list(boundary_alerts(after))
    before = unpack(previous)
    check(("proof" in current) == ("proof" in previous) and
          ("report" in current) == ("report" in previous), "different report types")
    if "proof" in current:
        check(all(current[k] == previous[k] for k in
                  ("e", "key", "contexts", "roster", "goals", "calls", "visited", "frames")),
              "different formation or timeline")
        check(all(current["inputs"][k] == previous["inputs"][k] for k in
                  ("sim", "bootstrap", "voices", "seed", "context", "delay", "format")),
              "different simulation inputs")
        # Repacking moves byte offsets. All other recorded identities must agree.
        def coverage(report):
            return sorted((g, j, node, role, member)
                          for g, j, _tag, node, role, member in report["submitted"])

        check(coverage(current) == coverage(previous), "submission coverage changed")
    else:
        check(all(after[k] == before[k] for k in ("edition", "source", "n")),
              "different edition, source or weapon")
        if "report" in current:
            check(current["job"] == previous["job"], "different terrain or result")
            for k in ("sim", "bootstrap", "voices", "seed", "context", "delay", "format"):
                check(current["summary"]["inputs"][k] == previous["summary"]["inputs"][k],
                      "different terrain inputs")
    return list(newly_visible(before, after))


def read(path):
    raw = path.read_bytes()
    payload = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
    return json.loads(payload), digest(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--check", action="store_true", help="exit 1 for surviving rear shadows")
    args = parser.parse_args(argv)
    try:
        current, source = read(args.current)
        previous, earlier = read(args.before) if args.before else (None, None)
        alerts = compare(current, previous)
        counts = unpack(current)["counts"]
    except (OSError, EOFError, KeyError, IndexError, TypeError, ValueError) as exc:
        parser.error(f"cannot verify report: {exc}")
    output = dict(current=source, previous=earlier, submitted=counts["submitted"],
                  reviewed=counts["detached"], alerts=alerts)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return int(args.check and bool(alerts))


if __name__ == "__main__":
    raise SystemExit(main())
