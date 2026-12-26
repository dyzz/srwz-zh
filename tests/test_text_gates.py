"""Faults a build would reach only minutes later must all show up in the first second."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import text_gates

LAYOUT = "editorial/special-disc/instructions-layout.json"


class TextGatesTests(unittest.TestCase):
    def test_the_tracked_text_passes(self):
        self.assertEqual(text_gates.findings(), [])

    def test_each_gate_names_its_fault(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for part in ("corpus", "config/editions", "config/editorial/special-disc", "config/zh-hant/sp-configs"):
                shutil.copytree(ROOT / part, root / part)

            def edit(rel, change):
                path = root / rel
                document = json.loads(path.read_text(encoding="utf-8"))
                change(document)
                path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")

            def entry(document, ident):
                return next(e for e in document["entries"] if e["id"] == ident)

            def rename(document):
                line = entry(document, "story/002/dialogue/02.01/0006")
                line["translation"] = line["translation"].replace("《PLANT》", "《P.L.A.N.T.》")

            def crowd(document):
                page = next(p for p in document["pages"] if p["id"].endswith("page/058"))
                rows = {}
                for record in page["records"]:
                    rows.setdefault(record["position"][1], []).append(record)
                row = next(r for r in rows.values() if len(r) > 1)
                row[1]["position"][0] = row[0]["position"][0]

            edit("corpus/zh-hant/story-dialogue/stage-002.json", rename)
            edit("corpus/zh/story-system-dialogue.json",
                 lambda d: entry(d, "story/000/system-dialogue/01CCA0").update(translation="“？”"))
            edit(f"config/zh-hant/sp-configs/hk/config/{LAYOUT}", crowd)
            edit(f"config/{LAYOUT}", lambda d: d["pages"][0]["records"][0].update(text="？"))
            found = text_gates.findings(root)
        self.assertEqual(sorted({line.split(":")[0] for line in found}),
                         ["keywords", "shared-lines", "sp-locks", "sp-pages"])
        self.assertTrue(any("zh-hant-hk" in line and "overlap" in line for line in found))


if __name__ == "__main__":
    unittest.main()
