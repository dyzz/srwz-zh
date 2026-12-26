"""Historical, preexisting V20/V21 state and screenshot cohorts."""

import hashlib
import os
import zipfile

from common import R, csvs

vw = {r["ID"]: R / r["路径"] for r in csvs("v21/windows.csv")}
cw = {r["标称点"]: R / r["即时档路径"] for r in csvs("v20/states.csv")}


def ram(k):
    p = vw.get(k) or cw[k]
    return zipfile.ZipFile(p).read("eeMemory.bin")


cases = {r["帧"] for r in csvs("v20/cases.csv")}


def windows():
    d = {
        r["ID"]: (int(r["推进"]) - 1, int(r["长度"]), int(r["首帧"]), r["档SHA256"])
        for r in csvs("v21/windows.csv")
    }
    d.update(
        {
            r["标称点"]: (5, 1, int(r["标称点"].split("-")[1]), r["SHA256"])
            for r in csvs("v20/states.csv")
        }
    )
    if os.getenv("FOCUS"):
        selected = {}
        for row in csvs("v20/clips.csv"):
            if row["组"] != "focus":
                continue
            k = row["档"]
            first = int(row["首帧"].split("-")[1])
            selected[k] = (
                5 + first - int(k.split("-")[1]),
                int(row["帧数"]),
                first,
                d[k][3],
            )
        return selected
    return d


def hold(n):
    return (
        int(n) not in (171, 245, 632, 1216, 217, 234)
        and hashlib.sha256(("srwz16-wide-v1/" + str(n)).encode()).digest()[0] < 128
    )
