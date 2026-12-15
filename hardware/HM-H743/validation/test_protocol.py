"""Tests for host integration. Python standard library only."""

import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ros2"))
from protocol import Receiver, command, RUN, STOP

CMD, TELEMETRY = [
    bytes.fromhex(v["hex"])
    for v in json.loads((HERE / "protocol-vectors.json").read_text(encoding="utf-8"))
]


class TestProtocol(unittest.TestCase):
    def test_bytes(self):
        self.assertEqual(command(RUN, 101, 300, -150, 250, 108000), CMD)
        for args in [(STOP, 1, 1, 1), (RUN, 1, 1, 0, 0, 83000), (RUN, 1, 1, 351)]:
            with self.assertRaises(ValueError):
                command(*args)

    def test_fragmentation(self):
        for index in range(len(TELEMETRY)):
            receiver = Receiver()
            self.assertEqual(list(receiver.feed(b"garbage" + TELEMETRY[:index])), [])
            items = list(receiver.feed(TELEMETRY[index:] + TELEMETRY))
            self.assertEqual(len(items), 2)
            self.assertEqual(
                items[0],
                (
                    3,
                    101,
                    302,
                    0,
                    1,
                    4321,
                    -4321,
                    16263,
                    16263,
                    151000,
                    226000,
                    9000,
                    9000,
                ),
            )

    def test_damage(self):
        for bit in range(len(TELEMETRY) * 8):
            packet = bytearray(TELEMETRY)
            packet[bit // 8] ^= 1 << (bit % 8)
            self.assertEqual(len(list(Receiver().feed(bytes(packet) + TELEMETRY))), 1)


if __name__ == "__main__":
    unittest.main()
