"""Inspect visible ownership after a mounted unit stops drawing.

A weapon may hand the same artwork to an ordinary sub-animation. In that
case zero pixels for the mount alone say nothing about the final picture.
Record submission-time ancestry and the last RGB-changing primitive on
each edge. Confirm unmodified pixels and dispatch against the stock host.
This diagnostic does not change the simulator, media or review cache.
"""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from baked_entrance import cached
from baked_guard import Guard, environment, probe
from baked_interrupted_entry import exit_turns
from baked_mounts import reference, verify
from baked_projection import spans
from baked_review import check, digest


# Only a diagnostic host compiled into a scratch directory uses this observer.
# The packet index is valid for one field. Child node addresses can be reused
# between submissions in that field, so walking parents during raster is too late.
_DECLARATIONS = r"""
struct DrawWitness {
  int actor = -1, parent = -1;
  unsigned node = 0;
};
static std::vector<DrawWitness> witnesses;
static unsigned last_blend[640*224], current_blend;
static FILE *observations;
"""

_SUBMIT = r"""
    DrawWitness witness;
    u32 ancestor = p - 400;
    for (int depth = 0; depth < 48 && note.is_node(ancestor); ++depth) {
      const u32 header = ref<u32>(ancestor + 480);
      if (header >= 0x2000000 - 1 && (header < 0x3000000 || header >= heap - 1))
        break;
      u8 kind = mem[header + 1];
      if (watch(header)) {
        witness.parent = int(relative(header));
        if ((kind == 128 || kind == 129) && witness.actor < 0) {
          witness.actor = witness.parent;
          witness.node = ancestor;
        }
      }
      ancestor = ref<u32>(ancestor + 4);
    }
    witnesses.resize(draws.size() + 1);
    witnesses.back() = witness;
"""

_BLEND = r"""    if (hit & 1) {
      Pixel before = color[index];
      blend(index, color[index], depth[index], c, prim, z);
      if (observations && memcmp(&before, &color[index], 3))
        last_blend[index] = current_blend;
    }"""

_PRIMITIVE = r"""      if (observations) {
        current_blend = 0;
        if (show.type == 0 && (prim & 16) && tex.px) {
          const DrawWitness &w = witnesses.at(which);
          current_blend = unsigned(which + 1);
          fprintf(observations, "%d,%u,%d,%u,%d,%u,%u\n", current_frame,
                  current_blend, w.actor, w.node, w.parent, tex.px, tex.clut);
        }
      }
"""

_CAPTURE = r"""        if (*nearest == i) {
          memset(last_blend, 0, sizeof(last_blend));
          observations = fopen("edge-owners.csv", "a");
          if (!observations) abort();
        }
        surface.draw();
        if (observations) {
          // Use both margins in the playfield. Exclude the dialogue band.
          for (int edge : {0, 560}) {
            std::map<unsigned, int> counts;
            for (int y = 0; y < 180; ++y)
              for (int x = edge; x < edge + 80; ++x)
                ++counts[last_blend[640*y+x]];
            for (auto [id, count] : counts)
              fprintf(observations, "%d,%d,%u,%d\n", current_frame, edge, id, count);
          }
          if (ferror(observations) || fclose(observations)) abort();
          observations = nullptr;
        }
"""


def replace_once(text, anchor, replacement):
    check(text.count(anchor) == 1, "unsupported observer source near " + anchor.strip()[:42])
    return text.replace(anchor, replacement)


def build_observer(sim, folder):
    """Link the existing game object into a private, instrumented host."""
    src = sim.resolve().parent
    receipt = json.loads((src / "offline-build.json").read_bytes())
    check(receipt["baked"] and receipt["local_sha256"]["sim"] == digest(sim.read_bytes()),
          "wrong simulator for this build")
    host = src / "bridge"
    if not host.exists():
        check(receipt["edition"] == "sp" and receipt["wide_address"] == 0x81DA50,
              "missing edition bridge")
        host = Path(__file__).resolve().parent
    main = (host / "sim.cpp").read_text()
    raster = (host / "raster.hpp").read_text()
    raster = replace_once(raster, "struct Pixel {", _DECLARATIONS + "struct Pixel {")
    raster = replace_once(raster, "    if (hit & 1)\n"
                          "      blend(index, color[index], depth[index], c, prim, z);", _BLEND)
    anchor = "      raster<paired>(other, omit, show, prim, vs, j, prim & 16 ? &tex : nullptr);"
    raster = replace_once(raster, anchor, _PRIMITIVE + anchor)
    submit = "    if (note.capturing)\n      note.submit(p);"
    main = replace_once(main, submit, _SUBMIT + submit)
    show = "        display.push(field_shift, surface.color, *nearest == i);"
    main = replace_once(main, "        surface.draw();\n" + show, _CAPTURE + show)
    folder = folder.resolve()
    with (folder / "sim.cpp").open("x") as out:
        out.write(main)
    with (folder / "raster.hpp").open("x") as out:
        out.write(raster)
    prefix = Path(os.environ.get("PREFIX", "/opt/homebrew"))
    flags = ["clang++", "-std=c++20", "-Werror=format", "-DSRWZ_BAKED"]
    if receipt["edition"] != "sp":
        flags.append("-DSRWZ_MAINLINE=1")
    target = folder / "observe"
    subprocess.run(flags + ["-O3", "-ffp-contract=off", "-frounding-math", "-fno-strict-aliasing",
                            "-I" + str(prefix / "include"), "-I" + str(src), "-I" + str(host),
                            "-L" + str(prefix / "lib"), "sim.cpp", str(src / "wasm.o"),
                            "-lwasm-rt-impl", "-lcrypto", "-o", str(target)], cwd=folder, check=True)
    return target


def read_owners(lines, wanted):
    """Require both complete margins on every requested field, including empty margins."""
    frames = {f: {0: Counter(), 560: Counter()} for f in wanted}
    bindings, seen = {}, set()
    for row in csv.reader(lines):
        check(len(row) in (4, 7), "invalid packet ownership record")
        f, *values = map(int, row)
        check(f in frames, "unexpected observation field")
        if len(row) == 7:
            packet, actor, node, parent, page, palette = values
            key = (actor, node, parent, page, palette)
            check(packet > 0 and page > 0 and bindings.setdefault((f, packet), key) == key,
                  "ambiguous packet binding")
        else:
            side, packet, count = values
            check(side in (0, 560) and 0 < count <= 14400 and (f, side, packet) not in seen,
                  "invalid packet coverage")
            seen.add((f, side, packet))
            check(not packet or (f, packet) in bindings, "missing packet ancestry")
            frames[f][side][bindings.get((f, packet))] += count
    check(all(sum(hist.values()) == 14400 for both in frames.values() for hist in both.values()),
          "incomplete field coverage")
    return frames


def handoff(event, clocks, frames):
    """An adjacent draw of the same sheet can be a continuation. Never auto-clear it."""
    field = event["end"]
    side = {"left": 0, "right": 560}[event["side"]]
    check(field in frames and field+1 in frames, "missing boundary")
    a, b = clocks[field], clocks[field+1]
    check(a[:2] == b[:2] == (event["group"], event["camera"]) and a[2] <= b[2],
          "not a continuous camera visit")
    sources = set()
    for key in frames[field][side]:
        if key and key[:2] == (event["tag"], event["node"]) and key[2] >= 0:
            sources.add(key[2:])
    evidence = []
    for f in (field, field+1):
        counts = Counter()
        for key, amount in frames[f][side].items():
            if not key or key[2:] not in sources:
                continue
            actor, node = key[:2]
            if (actor, node) == (event["tag"], event["node"]):
                counts["mount"] += amount
            elif actor == -1:
                counts["other_draw"] += amount
            else:
                counts["other_mount"] += amount
        evidence.append(dict(field=f, clock=clocks[f][2], **counts))
    before, after = evidence
    possible = bool(before.get("mount") and after.get("other_draw")
                    and not before.get("other_draw") and not after.get("mount"))
    return dict(tag=event["tag"], node=event["node"], side=event["side"],
                camera=event["camera"], shared_sheets=len(sources), boundary=evidence,
                possible_handoff=possible, needs_review=True)


def inspect(cmd, env, folder, observer, files, row, clocks, events):
    """Repeat the same route with instrumentation. Its pixels cannot become the baseline."""
    wanted = sorted({f for ev in events for f in (ev["end"], ev["end"]+1)})
    check(0 < len(wanted) <= 96 and all(f in clocks for f in wanted), "invalid observation window")
    report = []
    for fmt in (0, 23):
        sequence = list(cmd)
        sequence[3] = str(fmt)
        base = probe(sequence, env, folder, wanted)
        if fmt:
            verify(files, row, base)
        check(base[1] == files[0] and spans(base[2]) == clocks and base[0]["end"] == 1
              and len(base[3]) == len(wanted)*640*448*4, "inconsistent control")
        path = folder / "edge-owners.csv"
        path.unlink(missing_ok=True)
        replay = probe([observer, *sequence[1:]], env, folder, wanted)
        check(replay == base, "observer changed the result")
        with path.open() as handle:
            frames = read_owners(handle, wanted)
        report.append(dict(format=fmt, pixels=digest(base[3]),
                           visits=[handoff(ev, clocks, frames) for ev in events]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("sim", "media", "receipt"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--bootstrap", type=Path, nargs="+", required=True)
    parser.add_argument("--minimum", type=int, default=4)
    args = parser.parse_args()
    raw = args.receipt.read_bytes()
    row = json.loads(raw)
    cmd, files, _ = reference(args, Guard(args), args.receipt.parent, row)
    points, clocks = cached(args.receipt.parent, row)
    events = list(exit_turns(points.values(), clocks, minimum=args.minimum))
    report = []
    if events:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            observer = build_observer(args.sim, folder)
            env = environment(row["inputs"], args.media, folder)
            env["VOICE_LAG"] = str(row["inputs"]["delay"])
            report = inspect(cmd, env, folder, observer, files, row, clocks, events)
    print(json.dumps(dict(edition=row["edition"], n=row["n"], receipt=digest(raw),
                          exits=len(events), apertures=report)))


if __name__ == "__main__":
    main()
