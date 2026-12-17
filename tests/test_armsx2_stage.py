import struct
import unittest
from unittest.mock import Mock

from tools import armsx2_stage as stage


class StageLaunchTests(unittest.TestCase):
    def test_sp_routes(self):
        self.assertEqual(sum(stage.selectable("sp", i) for i in range(68)), 42)
        for i in (0, 6, 10, 12, 17, 22, 30, 38, 57):
            with self.assertRaises(ValueError):
                stage.sp_route(i)
        self.assertEqual(stage.sp_route(21), (4, 0x488680, "<I", 18))
        self.assertEqual(stage.sp_route(29), (1, 0x488674, "<I", 1))
        self.assertEqual(stage.sp_route(56), ("challenge", 0x48B4F0, "<H", 39))

    def test_wrong_preimage_stops_before_write(self):
        vm = Mock()
        vm.read_ram.return_value = b"\x00\x00"
        with self.assertRaises(RuntimeError):
            stage.redirect(vm, 0x558D64, "<H", 2, 40)
        vm.cmd.assert_not_called()

    def test_sp_restores_table_even_on_failed_press(self):
        vm = Mock()
        vm.read_ram.return_value = struct.pack("<H", 39)
        vm.press.side_effect = [None, None, None, RuntimeError("press")]
        with self.assertRaisesRegex(RuntimeError, "press"):
            stage.launch(vm, "sp", stage.Stage(56, "stg_217.bin", bytes(12)))
        self.assertEqual([c.args[0] for c in vm.cmd.call_args_list],
                         ["poke 48b4f0 3800", "poke 48b4f0 2700"])

    def test_slots_alone_do_not_prove_load(self):
        vm = Mock()
        values = {0x558D64: struct.pack("<HH", 2, 1),
                  0x756EF0 + 16: bytes(12), 0x756EF0 + 48: b"stg_001.bin"}
        vm.read_ram.side_effect = lambda addr, length: values[addr][:length]
        def update(command):
            self.assertEqual(command, "poke 558d64 2800")
            values[0x558D64] = struct.pack("<HH", 40, 40)
        vm.cmd.side_effect = update
        with self.assertRaisesRegex(RuntimeError, "did not load"):
            stage.launch(vm, "best", stage.Stage(40, "stg_033.bin", bytes(12)))
