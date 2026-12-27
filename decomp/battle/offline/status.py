"""Read-only status for a second person sharing the SP offline worktree.

No ISO, VM, node packages or third-party Python modules required. Do not run
this through run.py, which owns the exclusive computation lock.
"""

import argparse
import csv
import fcntl
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def in_use(directory):
    # The file can remain after a restart. Only the OS lock has meaning.
    path = directory / ".widesim-lock"
    if not path.is_file():
        return False
    with path.open("rb") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def matching(root):
    def git(*args):
        p = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True
        )
        return p.stdout.strip() if p.returncode == 0 else None

    return dict(
        worktree=str(root),
        branch=git("branch", "--show-current"),
        head=git("rev-parse", "--short=12", "HEAD"),
        tracking=git(
            "status", "--short", "--branch", "--untracked-files=no"
        ).splitlines()[0]
        if git("rev-parse", "--is-inside-work-tree")
        else None,
    )


def read(path):
    return json.loads(path.read_bytes())


def collect(root, d):
    plan = root / "decomp/battle/offline/inputs/plan.csv"
    with plan.open(encoding="utf-8") as f:
        expected = {r["n"] for r in csv.DictReader(f)}

    def outputs(name):
        return {p.stem for p in (d / name).glob("*.json")}

    def ready(folder, keys, required):
        return {
            k for k in keys if all((d / folder / (k + s)).is_file() for s in required)
        }

    def group(main, low, old):
        stamps = outputs(main)
        if main == "primary":
            stamps &= expected
        raw = ready(main, stamps, [".frames.gz", ".actors.gz"])
        lower = ready(low, raw & outputs(low), [".bands.gz"])
        compared = lower & outputs(old)
        steps = sum(read(d / main / f"{k}.json")["steps"] for k in lower)
        return dict(
            primary=len(raw),
            both=len(lower),
            reference=len(compared),
            ticks=steps,
            partial=len(stamps - raw),
        )

    status = matching(root)
    status.update(
        work=str(d),
        locked=in_use(d),
        paused=(d / "pause-offline").exists(),
        freeGiB=round(shutil.disk_usage(d if d.is_dir() else root).free / 1024**3, 1),
    )
    checkpoint = d / "receipts/scan.json"
    published = read(checkpoint) if checkpoint.is_file() else {}
    parts = sorted((d / "slots").glob("*.json"))
    extra = sum(len({r["signature"] for r in read(p)}) - 1 for p in parts)
    required = ["start2/init.mem", "inputs.json", "v4media/meta.json", "media/SIWP.BIN"]
    aliases = group("different", "diff_lower", "diff_original")
    primary = group("primary", "lower", "original")
    built = [
        str(f.relative_to(root)) if f.is_relative_to(root) else str(f)
        for f in (d / "sim", root / "work/check-wide-offline/budget")
        if f.is_file()
    ]
    status.update(
        missing=[x for x in required if not (d / x).is_file()],
        binaries=built,
        expected=len(expected),
        routes=len(outputs("clocked") & expected),
        slot_scripts=len(parts),
        extra=extra,
        primary=primary,
        aliases=aliases,
        published=published.get("processed", 0),
        published_complete=published.get("complete", False),
    )
    status["finished"] = (
        len(expected) == len(parts) == status["routes"] == primary["reference"]
        and extra == aliases["reference"]
    )
    if not status["locked"]:
        return status
    for name in ("budget-run.log", "scan.log"):
        f = d / name
        if f.exists() and f.stat().st_size:
            with f.open("rb") as fp:
                fp.seek(max(f.stat().st_size - 1024, 0))
                lines = fp.read().decode(errors="replace").strip().splitlines()
                if lines:
                    status["last_log"] = lines[-1]
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-w", "--work", type=Path, default=ROOT / "work/widesim")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    s = collect(ROOT, args.work.resolve())
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return
    print(s["worktree"], s["tracking"] or "无 Git 分支信息", s["head"] or "")
    print(
        "计算锁",
        ("占用，请勿再开扫描" if s["locked"] else "空闲"),
        "· 暂停标记",
        ("有" if s["paused"] else "无"),
        "· 磁盘可用",
        s["freeGiB"],
        "GiB",
    )
    print(
        f"逻辑路径 {s['routes']}/{s['expected']} · 已核对槽位的脚本 {s['slot_scripts']}/{s['expected']}"
    )
    for key, title, total in [
        ("primary", "主输出", s["expected"]),
        ("aliases", "其他绘制输出", s["extra"]),
    ]:
        q = s[key]
        print(
            f"{title}　上下边缘扫描 {q['both']}/{total} · 完成 4:3 机体对照步骤 {q['reference']} · {q['ticks']:,} 个时刻"
        )
    print(
        f"最近一次网页汇总 {s['published']} 种输出 · "
        + ("全量结果齐备" if s["finished"] else "仅有部分结果，未检查的输出无结论")
    )
    if s["missing"]:
        print("缺少本地输入", ", ".join(s["missing"]))
    if s["binaries"]:
        print("本机程序", ", ".join(s["binaries"]))
    if s.get("last_log"):
        print("扫描日志末行", s["last_log"])


if __name__ == "__main__":
    main()
