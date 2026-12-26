"""SIWP and SIRB cross-reference using the SP weapon table in the menu snapshot."""

import collections
import csv
import zipfile
from pathlib import Path

from replay import G

from common import RE1, fmt, get


def setup():
    b = zipfile.ZipFile(G / "infinity/pre.p2s").read("eeMemory.bin")
    base = 0x7CF310
    pairs = {}
    for i in range(470):
        u, v = fmt(b, base + 60 * i, "hh")
        if v:
            continue
        pairs[u] = [
            (p, z)
            for p, z in (fmt(b, base + 60 * i + 16 + j * 4, "hh") for j in range(4))
            if 0 <= p < 969
        ]
    siwp = Path("media/SIWP.BIN").read_bytes()
    sirb = Path("media/SIRB.BIN").read_bytes()
    sipi = Path("media/SIPI.BIN").read_bytes()
    choices = collections.defaultdict(list)
    for u in range(853):
        for slot in range(21):
            n = get(siwp, (21 * u + slot) * 8, "H")
            if n and n < 1263:
                rec = get(b, 0x791E00 + 42 * u + 2 * slot, "H")
                choices[n].append((u, slot, rec))
    tab = list(csv.DictReader((RE1 / "selection.csv").open()))
    return b, pairs, siwp, sirb, sipi, choices, tab


b, pairs, siwp, sirb, sipi, choices, tab = setup()


def rb(u):
    return fmt(sirb, u * 12, "2H2B")
