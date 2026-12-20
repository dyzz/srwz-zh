"""Run one stage from a private subdirectory of work/, on one background CPU."""

import argparse
import fcntl
import os
import runpy
import sys
from pathlib import Path

from common import HERE, R, guard

STAGES = {
    "build": "build",
    "media": "media",
    "init": "initref",
    "inputs": "capture",
    "routes": "flight",
    "slots": "pairs",
    "catalog": "catalog",
    "variants": "variants",
    "tri": "triple",
    "more": "more",
    "ledger": "ledger",
    "scan": "scan_all",
    "events": "events",
    "compare": "production",
    "controls": "confirm",
    "alternate": "alternate",
    "contrast": "contrast",
    "unseen": "unseen",
    "inventory": "inventory",
    "ablate": "ablate",
    "tolerance": "tolerance",
    "anchors": "anchors",
    "resume": "validation",
    "cold": "cold",
    "pixels": "evaluate",
    "statistics": "statistics_run",
    "fresh": "fresh",
    "photos": "fresh_photo",
    "report": "report",
    "site": "site_builder",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-w", "--work", type=Path, default=R / "work/widesim")
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    wd = args.work.resolve()
    if not wd.is_relative_to(R / "work") or wd == R / "work":
        parser.error("Use a dedicated output subdirectory of work/")
    wd.mkdir(exist_ok=True, parents=True)
    os.chdir(wd)
    with open(".widesim-lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A scan already owns this work directory")
        if os.getpriority(os.PRIO_PROCESS, 0) < 19:
            os.setpriority(os.PRIO_PROCESS, 0, 19)
        if args.stage == "scan":
            os.environ.setdefault("SIM_CPU_FRACTION", "0.45")
        guard()
        path = HERE / (STAGES[args.stage] + ".py")
        sys.argv = [str(path), *args.arguments]
        runpy.run_path(str(path), run_name="__main__")


if __name__ == "__main__":
    main()
