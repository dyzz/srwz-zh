import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

from bench import cw, ram, vw, windows
from common import fmt


def shot(k, mode, d, step=0, num=1, write=False, sim="./sim"):
    orig = vw.get(k) or cw[k]
    step = step or windows()[k][0]
    d = Path(d)
    d.mkdir(exist_ok=True)
    prefix = d / f"{k}_{mode}"
    b = ram(k)
    with zipfile.ZipFile(orig).open("GS.bin") as f:
        x, y = fmt(f.read(132), 124, "II")
        assert x == 0x6C00 and y in (0x7900, 0x7908)
    field = (y - 0x7900) // 8
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.write(b)
        tmp.flush()
        env = dict(os.environ, MEASURE=str(prefix))
        if write:
            env["FORCE_FULL"] = "1"
        cmd = [
            sim,
            tmp.name,
            str(step + num - 1),
            str(mode),
            "r",
            str(step),
            str(field),
        ]
        with (d / (prefix.name + ".bin")).open("wb") as output:
            r = subprocess.run(
                cmd, env=env, stdout=output, stderr=subprocess.PIPE, timeout=500
            )
            if r.returncode:
                raise ValueError((k, mode, r.returncode, r.stderr[-300:]))
    return prefix
