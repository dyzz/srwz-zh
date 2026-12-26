"""Load the numerical traces, preserving node IDs and field coordinates."""

import csv
import gzip
from pathlib import Path

cols_actor = "t,seq,clock,node,tag,kind,slot,side,member,lx,ly,flags,linked,raw,x,y,sx,parts,x0,x1,y0,y1,left,mid,right,wl,wm,wr".split(
    ","
)
cols_score = "peak,x,thin,thin_x,diag,slope,band,proj,hole_area,hole_rows,hole_max,y0,y1,clear,back".split(
    ","
)
cols_plane = "kind,x,y,tilt,w,h,rows,strong,bright,tag,z,ax,ay,bx,by".split(",")
cols_half = cols_score + [f"{z}_{k}" for z in ("plane", "frag") for k in cols_plane]
cols_frame = ["t", "seq", "clock", "field"] + [
    s + k for s in ("l", "r") for k in cols_half
]


def data(p, columns):
    op = gzip.open if p.suffix == ".gz" else open
    with op(p, "rt") as f:
        for row in csv.reader(f):
            if not row:
                continue
            if columns == cols_actor and len(row) == len(columns) + 4:
                cols = columns + ["tested", "approx_l", "approx_m", "approx_r"]
            else:
                cols = columns
            assert len(row) == len(cols)
            yield dict(
                zip(
                    cols,
                    [
                        int(v, 16)
                        if k == "node"
                        else (
                            float(v)
                            if k in ("x", "y", "raw", "sx") or "." in v
                            else int(v)
                        )
                        for k, v in zip(cols, row)
                    ],
                )
            )


def actors(prefix):
    p = Path(str(prefix) + ".actors")
    return list(data(p if p.exists() else p.with_suffix(".actors.gz"), cols_actor))


def frames(prefix):
    p = Path(str(prefix) + ".frames")
    return list(data(p if p.exists() else p.with_suffix(".frames.gz"), cols_frame))


def pack(prefix):
    for suffix in (".actors", ".frames"):
        a = Path(str(prefix) + suffix)
        with gzip.open(str(a) + ".gz", "wb", compresslevel=2) as f:
            f.write(a.read_bytes())
        a.unlink()
