"""Verify the 52-byte squad lists independently of the translation dictionary."""
import json
import struct
import unittest
from pathlib import Path

from tools.srwz.stage_formations import STAGE_BASE_ADDRESS, squad_table_offsets

ROOT = Path(__file__).resolve().parents[1]


class StageSquadTables(unittest.TestCase):
    def test_branches_shared_list_and_negative_terminator(self):
        for base in (STAGE_BASE_ADDRESS, 0x756EF0):
            data = bytearray(640)
            starts = (32, 224, 416)
            for root in starts:
                struct.pack_into("<Ib", data, root, 0xFFFFFFFF, 0)
                data[root + 5:root + 7] = "隊".encode("cp932")
                data[root + 56] = 0x80
            # A previous row's packed member IDs cannot disqualify the next name.
            data[70:82] = bytes.fromhex("ae00ab00b500a938b12cb400")
            data[88] = 3
            data[89:93] = "炎の".encode("cp932")
            data[140] = 0xFF
            data[141] = 1
            # An empty name is not a terminator.
            data[229] = 0
            data[280] = 4
            data[281:285] = "小隊".encode("cp932")
            data[332] = 0xFF
            self.assertEqual(squad_table_offsets(data, base=base), ())
            struct.pack_into("<III", data, 608, *(base + x for x in starts))
            self.assertEqual(squad_table_offsets(data, base=base), (37, 89, 281, 421))

    def test_stock_list_coverage(self):
        from tools.refreeze_stage_default_formation_inventory import _decoded_chunks
        from tools.srwz.iso9660 import member_map, scan_iso9660

        inventory = json.loads((ROOT / "config/stage-default-formation-inventory.json").read_text())
        locked = {(group["stage_index"], offset)
                  for group in inventory["groups"] if group["layout"] == "formation18+33+1"
                  for offset, _ in group["cells"]}
        self.assertEqual(len(locked), 2511)
        for edition, base in (("original", STAGE_BASE_ADDRESS), ("best", 0x756EF0)):
            path = ROOT / f"build/iso/sources/{edition}.iso"
            with self.subTest(edition=edition):
                if not path.is_file():
                    self.skipTest(f"{edition} source unavailable")
                members = member_map(scan_iso9660(path))
                with path.open("rb") as stream:
                    def read(name):
                        member = members[name]
                        stream.seek(member.extent_lba * 2048)
                        return stream.read(member.size)

                    chunks = _decoded_chunks(read("DATA/STAGE.BIN"), read("HEDBDY/HB.BIN"))
                self.assertEqual(len(chunks), 205)
                self.assertEqual(locked, {(i, a) for i, data in chunks.items()
                                          for a in squad_table_offsets(data, base=base)})
