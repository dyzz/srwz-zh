"""Clock and binding checks. No image fixtures or emulator required."""
import unittest

from replay_wide import Battle, HIT, KILL, PANEL_TICKS, TRANSITION, group_path, slot_bank


class Library:
    def __init__(self):
        self.res = {0, 1, 2, 3, 7, 19, 35}
        self.groups, self.seqs = {}, {}

    def bind(self, bank, group, seqs, mode=1):
        self.groups[bank, group] = ([(seq, 1) for seq in seqs], mode)

    def group(self, bank, group):
        return self.groups.get((bank, group))

    def seq(self, bank, index):
        return self.seqs[bank, index]

    def add(self, bank, index, length, *tracks):
        c = int(bank == 2)
        keys = [[], []] if c else [[]]
        kinds = [255, 0] if c else [0]
        for k, clock, q in tracks:
            if k == 0:
                keys[c].append((clock, [bytes(q)]))
            else:
                keys.append([(clock, [bytes(q)])])
                kinds.append(k)
        self.seqs[bank, index] = dict(bank=bank, index=index, handle=len(self.seqs),
                                      length=length, cam=c, cmds=keys, kinds=kinds,
                                      slots=[0] * len(keys), live=[i for i, k in enumerate(kinds) if k == 1])


def part(bank, slot=0, wait=0, loops=0):
    return 1, 0, (0, 1, bank, slot, 0, wait, loops, 0)


def clocks(frames, bank):
    return [(s["index"], c) for f in frames for _, c, _, _, _, s in f.parts if s["bank"] == bank]


class TestReplay(unittest.TestCase):
    def setUp(self):
        self.lib = lib = Library()
        lib.bind(2, 0, [0, 1])
        lib.bind(2, 1, [2])
        lib.bind(2, 4, [3])
        lib.bind(3, 0, [0, 1])
        lib.add(3, 0, 2)
        lib.add(3, 1, 100)

    def test_transition(self):
        # As in 74 and 251: a follow-up child starts on the held last
        # tick. It would disappear entirely if play stopped at length.
        lib = self.lib
        lib.add(2, 0, 3)
        lib.add(2, 1, 2, part(3))
        lib.add(2, 2, 3)
        path = group_path(lib, 0, HIT)
        self.assertEqual(path, ((2, 0), (2, 1), (2, 2)))
        self.assertEqual(group_path(lib, 0, KILL)[-1], (2, 3))
        frames = list(Battle(lib).run(path))
        self.assertEqual(len(frames), 8 + TRANSITION)
        self.assertEqual(clocks(frames, 3), [(0, 0), (0, 1)] + [(1, i) for i in range(6)])
        self.assertEqual([f.clock for f in frames if f.sequence == 0], [0, 1, 2])

    def test_dialogue(self):
        lib = self.lib
        lib.add(2, 0, 4, part(3), (133, 1, (9, 0, 128, 0)), (133, 2, (9, 0, 0, 1)))
        hold = (2, 0, 1)
        state = Battle(lib, holds={hold: 4, (2, 0, 2): 6})
        frames = list(state.run([(2, 0)]))
        self.assertEqual(state.cues, {hold})
        self.assertEqual([f.clock for f in frames], [0, 1, 1, 1, 1, 1, 2, 3])
        self.assertEqual(clocks(frames, 3)[-1], (1, 5))

    def test_panel(self):
        self.lib.add(2, 0, 4, (0, 2, (6, 0, 0, 0)))
        frames = list(Battle(self.lib).run([(2, 0)]))
        self.assertEqual(len(frames), 2 + PANEL_TICKS + 1)
        self.assertEqual([f.clock for f in frames[:5]], [0, 1, 2, 3, 3])

    def test_cutin(self):
        lib = self.lib
        lib.add(2, 0, 2, (0, 1, (5, 0, 0, 0)))
        lib.add(2, 1, 2)
        lib.add(2, 2, 2)
        lib.bind(7, 0, [0])
        lib.add(7, 0, 30)
        frames = list(Battle(lib).run(group_path(lib, 0, HIT)))
        self.assertEqual(clocks(frames, 7), [(0, i) for i in range(3 + TRANSITION)])
        self.assertFalse(clocks(frames[-2:], 7))

    def test_three_slots(self):
        lib = self.lib
        for slot in (1, 2):
            bank = slot_bank(3, slot)
            lib.bind(bank, 0, [0])
            lib.add(bank, 0, 4)
        lib.add(2, 0, 3, *(part(3, i) for i in range(3)))
        frames = list(Battle(lib).run([(2, 0)]))
        self.assertEqual([p[5]["bank"] for p in frames[1].parts], [2, 3, 19, 35])


if __name__ == "__main__":
    unittest.main()
