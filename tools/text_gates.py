#!/usr/bin/env python3
"""Check the text of all three languages against gates that a build otherwise reaches minutes later, one at a time.

  sp-locks        config/editions/sp/inputs.json no longer names the files as they are
  keywords        《》 in story dialogue: the regional line names other runtime keywords than the Simplified line
  shared-lines    stage system dialogue: one Japanese line of a stage with two translations (the game stores it once)
  sp-pages        SP tutorial and Q&A pages: layout text differs from the translation, or runs overlap or overflow

Reads tracked files only, reports every finding at once, exit 1 if there is any. build_multilang.py runs it first.

Usage: text_gates.py
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/special_disc/writeback")]

REGIONS = {"zh": ("runtime", "config"),
           "zh-hant": ("runtime-zh-hant", "config/zh-hant/sp-configs/tw/config"),
           "zh-hant-hk": ("runtime-zh-hant-hk", "config/zh-hant/sp-configs/hk/config")}
KEYWORD = re.compile(r"《([^》]*)》")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sp_locks(root: Path) -> list[str]:
    found = []
    for lock in load(root / "config/editions/sp/inputs.json")["files"]:
        path = root / lock["path"]
        # the baselines under work/ are large, local and never edited: the SP build itself verifies them
        if lock["path"].startswith("work/"):
            continue
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != lock["sha256"]:
            found.append(f"sp-locks: {lock['path']} changed; relock it in config/editions/sp/inputs.json")
    return found


def spans(root: Path, region: str) -> dict[str, list]:
    """Entry -> the catalog index of each keyword it names (the words themselves where the catalog has none)."""
    catalog = {}
    for entry in load(root / f"corpus/{REGIONS[region][0]}/stage-keywords-v1.json")["entries"]:
        catalog.setdefault(entry["translation"], entry["entry_index"])
    result = {}
    corpus = root / f"corpus/{region}"
    for path in [*sorted((corpus / "story-dialogue").glob("*.json")), corpus / "story-system-dialogue.json"]:
        for entry in load(path)["entries"]:
            text = entry["translation"].replace("\n　", "").replace("\n", "")
            words = KEYWORD.findall(text)
            if words:
                result[entry["id"]] = [(catalog.get(word), word) for word in words]
    return result


def keywords(root: Path) -> list[str]:
    simplified, found = spans(root, "zh"), []
    for region in REGIONS:
        if region == "zh":
            continue
        regional = spans(root, region)
        for entry in sorted(simplified.keys() | regional.keys()):
            wanted, given = simplified.get(entry, []), regional.get(entry, [])
            if [index for index, _word in wanted] != [index for index, _word in given]:
                found.append(f"keywords: {region} {entry}: {[w for _i, w in given]} for {[w for _i, w in wanted]}")
    return found


def shared_lines(root: Path) -> list[str]:
    name, found = "story-system-dialogue.json", []
    source = {entry["id"]: (entry["id"].split("/")[1], entry["speaker"], entry["source_text_sha256"])
              for entry in load(root / "corpus/zh" / name)["entries"]}
    for region in REGIONS:
        texts = collections.defaultdict(dict)
        for entry in load(root / f"corpus/{region}" / name)["entries"]:
            texts[source.get(entry["id"], entry["id"])].setdefault(entry["translation"], entry["id"])
        found += [f"shared-lines: {region} {', '.join(both.values())}: one source line, {len(both)} translations"
                  for both in texts.values() if len(both) > 1]
    return found


def sp_pages(root: Path) -> list[str]:
    from instruction_overrides import validate_layout
    found = []
    for region, (_runtime, config) in REGIONS.items():
        document = load(root / f"corpus/{region}/special-disc/instructions-overrides.json")
        rows = next(value for value in document.values() if isinstance(value, list))
        texts = {row["id"]: row["translation"] for row in rows}
        for page in load(root / config / "editorial/special-disc/instructions-layout.json")["pages"]:
            text, laid = texts.get(page["id"]), "".join(record["text"] for record in page["records"])
            # the regional builds compute this hash themselves (build_dual_sp.sp_instruction_layout)
            stale = region == "zh" and text and hashlib.sha256(text.encode()).hexdigest() != page["translation_sha256"]
            if text is None or stale or laid != text.replace("\n", ""):
                found.append(f"sp-pages: {region} {page['id']}: the layout holds other text than the translation")
            try:
                validate_layout([dict(record) for record in page["records"]], page["chunk"])
            except ValueError as error:
                found.append(f"sp-pages: {region} {page['id']}: {error}")
    return found


def findings(root: Path = ROOT) -> list[str]:
    return [line for gate in (sp_locks, keywords, shared_lines, sp_pages) for line in gate(root)]


def main() -> int:
    found = findings()
    print("\n".join(found) or "text gates: ok")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
