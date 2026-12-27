"""What build.py and battle.py share about a disc: the heap table and the language patches."""
import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class Heap:
    stock: int    # where the heap begins on a Japanese disc
    segment: int  # where it begins on ours, and with it build.py's segment
    end: int      # the word that says where the heap begins
    setup: tuple  # lui a0 / addiu a0 with the segment's end
    spare: int    # what lies between the two on ours


MAIN_SETUP = (0x1001D0, 0x1001D8), (0x140644, 0x140650)
HEAPS = {"original": Heap(0x789D00, 0x7A0000, 0x3F3FB4, MAIN_SETUP, 0),
         "best": Heap(0x78A500, 0x7A0000, 0x3F4734, MAIN_SETUP, 0),
         "sp": Heap(0x81C600, 0x8C0000, 0x44E734, ((0x1001D0, 0x1001D8), (0x1410F4, 0x141100)), 0x10000)}


def heap_words(heap, end):
    words = {heap.end: end + heap.spare}
    for upper, lower in heap.setup:
        words |= {upper: 0x3C040000 | (end + 0x8000) >> 16, lower: 0x24840000 | end & 0xFFFF}
    return words


class LanguagePatch:
    """A patch the boot code applies for another language: rows that repoint
    members, then the writes into the executable."""

    def __init__(self, lba, data):
        if data[:4] != b"ZHTP":
            raise ValueError("no language patch here")
        self.lba, (_, self.rows, self.records, size, total) = lba, struct.unpack_from("<5I", data, 4)
        self.data = bytearray(data[:32 + size])
        if self.sum() != total:
            raise ValueError("damaged language patch")

    def sum(self):
        return sum(struct.unpack(f"<{len(self.data) // 4 - 8}I", self.data[32:])) & 0xFFFFFFFF

    def writes(self):
        at = 32 + 12 * self.rows
        for _ in range(self.records):
            address, size = struct.unpack_from("<2I", self.data, at)
            yield address, address + size
            at += 8 + size + -size % 4

    def row(self, key):
        """(offset of its extent in the patch, sector, sectors) of a member's row."""
        for at in range(32, 32 + 12 * self.rows, 12):
            row, lba, count = struct.unpack_from("<3I", self.data, at)
            if row == key:
                return at + 4, lba, count
        return None

    def repoint(self, at, lba, count):
        struct.pack_into("<2I", self.data, at, lba, count)
        struct.pack_into("<I", self.data, 20, self.sum())


def check_clear(patches, spans):
    """The patches are applied after boot: none may write into our code or hooks."""
    for patch in patches:
        for start, end in patch.writes():
            if any(start < b and a < end for a, b in spans):
                raise ValueError(f"a language patch writes over the widescreen code at {start:#x}")
