"""HomeMate H743 wire format, UART 115200 8N1, little endian, CRC16/CCITT-FALSE."""

from binascii import crc_hqx
import struct

COMMAND = struct.Struct("<2sBBIIhhI")
REPORT = struct.Struct("<2sBBIIII8i")
STOP, RESET, ARM, HOME, RUN = range(5)
IDLE, ARMED, HOMING, READY, FAULT = range(5)


def command(op, seq, tick, linear=0, yaw=0, gap=0):
    if op not in range(5) or (op != RUN and any((linear, yaw, gap))):
        raise ValueError("Invalid operation")
    if (
        abs(linear) > 350
        or abs(yaw) > 1400
        or (gap != 0 and not 84000 <= gap <= 126000)
    ):
        raise ValueError("Outside command range")
    payload = COMMAND.pack(
        b"H7", 1, op, seq & 0xFFFFFFFF, tick & 0xFFFFFFFF, linear, yaw, gap
    )
    return payload + struct.pack("<H", crc_hqx(payload, 0xFFFF))


class Receiver:
    def __init__(self):
        self.buf = bytearray()
        self.errors = 0

    def feed(self, chunk):
        self.buf.extend(chunk)
        while len(self.buf) >= REPORT.size + 2:
            start = self.buf.find(b"7H\x01")
            if start == -1:
                del self.buf[:-2]
                return
            del self.buf[:start]
            if len(self.buf) < REPORT.size + 2:
                return
            packet = self.buf[: REPORT.size]
            if (
                crc_hqx(packet, 0xFFFF)
                != struct.unpack_from("<H", self.buf, REPORT.size)[0]
            ):
                self.errors += 1
                del self.buf[0]
                continue
            del self.buf[: REPORT.size + 2]
            yield REPORT.unpack(packet)[2:]
