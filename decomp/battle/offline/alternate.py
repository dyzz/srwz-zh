import json
from pathlib import Path

from capture import CARD, DISCS, Armsx2Session, G, collect
from common import guard
from pairs import alias


def audit(out):
    plan = json.load(open("inputs.json"))
    cases = [
        r
        for f in Path("slots").glob("*.json")
        for r in json.loads(f.read_bytes())
        if not r["same_packets"] and r["record"]
    ]
    normal = Path("seeds/normal.p2s").resolve()
    out.mkdir(exist_ok=True)
    with Armsx2Session(
        DISCS["v4"][0], CARD, out.resolve(), renderer="sw", command_timeout=180
    ) as vm:
        vm.run(170)
        results = []
        for v in sorted(cases, key=lambda r: r["key"]):
            guard()
            n, u, slot, key = v["n"], v["u"], v["slot"], v["key"]
            p = plan[str(n)]
            seed = normal if p["mode"] == "normal" else G / "infinity/pre.p2s"
            folder = out / key
            folder.mkdir(exist_ok=True)
            entry = {z: p[z] for z in ("p", "n", "flags", "default")}
            entry.update(u=u, s=slot, rec=v["record"], reason="alternate")
            rec = collect(vm, p["mode"], folder.resolve(), seed, entry)
            info = dict(
                key=key, u=u, n=n, slot=slot, status=rec.get("status"), same=None
            )
            if rec.get("ids"):
                x = alias(n, u, slot)
                y = (folder / f"{n}.ctx").read_bytes()
                info.update(same=x == y, diff=sum(a != b for a, b in zip(x, y)))
            results.append(info)
            print(info, flush=True)
        (out / "checks.json").write_text(json.dumps(results))


if __name__ == "__main__":
    audit(Path("alternate_menu"))
