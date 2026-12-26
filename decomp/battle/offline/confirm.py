import hashlib
import json
import sys
from pathlib import Path

from capture_wide_routes import CARD, DISCS, Armsx2Session

from bench import cw, vw, windows
from translate import replay


def load(vm, k, mode):
    vm.cmd("untrace")
    seed = vw.get(k) or cw[k]
    vm.cmd("load " + str(seed.resolve()))
    check = None
    if mode >= 19:
        p = replay(mode)
        check = p.install(vm, p.base.build(), p.build())
    elif not mode:
        vm.cmd("poke 81da50 00000000")
    return check


def record(vm, out, k, modes):
    steps, count, first, sha = windows()[k]
    state = vw.get(k) or cw[k]
    assert hashlib.sha256(state.read_bytes()).hexdigest() == sha
    n, sample = map(int, k.split("-"))
    rows = []
    for mode in modes:
        confirm = load(vm, k, mode)
        vm.run(steps + 1 + sample - first)
        file = vm.shot(k + "_" + str(mode))
        if confirm:
            confirm()
        rows.append(
            dict(
                k=k,
                version=mode,
                file=file.name,
                state=sha,
                sha=hashlib.sha256(file.read_bytes()).hexdigest(),
            )
        )
    (out / (k + ".json")).write_text(json.dumps(rows))


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.mkdir(exist_ok=True, parents=True)
    with Armsx2Session(
        DISCS["v4"][0], CARD, out, renderer="sw", command_timeout=180
    ) as vm:
        vm.run(170)
        for k in sys.argv[2:]:
            if not (out / (k + ".json")).exists():
                record(vm, out, k, [0, 4, 21])
            print(k, flush=True)
