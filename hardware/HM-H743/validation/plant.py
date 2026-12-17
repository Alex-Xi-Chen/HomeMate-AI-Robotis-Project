"""Virtual encoders and motors surrounding the production C controller, no MCU peripherals."""

import ctypes as ct
import math
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FW = HERE.parent / "firmware"
if __package__:
    from ..ros2.protocol import Receiver
else:
    sys.path.insert(0, str(HERE.parent / "ros2"))
    from protocol import Receiver

DT = 0.005
SPEED = (140 * math.pi * 140 / 60,) * 2 + (220 / 60,) * 2
SCALE = (140 * math.pi / 4480,) * 2 + (1 / 1806.96,) * 2
TAU = (0.12, 0.156, 0.055, 0.082)
GAIN = (1.0, 0.82, 1.0, 0.77)


def compile_core():
    with tempfile.TemporaryDirectory() as d:
        so = str(Path(d) / "hm.so")
        subprocess.run(
            [
                "cc",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-shared",
                "-fPIC",
                "-I",
                str(FW),
                str(FW / "control.c"),
                str(FW / "wire.c"),
                str(HERE / "simulator.c"),
                "-o",
                so,
            ],
            check=True,
        )
        lib = ct.CDLL(so)
    lib.bench_init.argtypes = []
    lib.bench_init.restype = None
    lib.bench_feed.argtypes = [ct.c_char_p, ct.c_uint]
    lib.bench_feed.restype = ct.c_uint
    lib.bench_step.argtypes = [
        ct.POINTER(ct.c_int32),
        ct.c_uint32,
        ct.POINTER(ct.c_float),
        ct.c_void_p,
    ]
    lib.bench_step.restype = None
    return lib


class Plant:
    def __init__(self, lib, start=(0.0, 0.0)):
        self.lib = lib
        self.lib.bench_init()
        self.q = [0.0, 0.0, *start]
        self.old = [round(x / s) for x, s in zip(self.q, SCALE)]
        self.vel = [0.0] * 4
        self.u = (ct.c_float * 4)()
        self.buf = ct.create_string_buffer(54)
        self.frame = b""
        self.report = None
        self.rx = Receiver()
        self.ok = True
        self.step()

    def feed(self, data):
        return self.lib.bench_feed(data, len(data))

    def step(self, disturbed=False, locked=False, *, wheel_mm=None):
        flags = int(self.ok)
        for j, x in enumerate(self.q[2:]):
            flags |= int(x <= 0.0) << (j + 2)
            flags |= int(x > 21.15) << (j + 4)
        if wheel_mm is not None:
            # Co-simulation replaces virtual wheel positions with measured axle travel.
            self.q[:2] = wheel_mm
        totals = [round(x / s) for x, s in zip(self.q, SCALE)]
        delta = (ct.c_int32 * 4)(*(t - old for t, old in zip(totals, self.old)))
        self.old = totals
        self.lib.bench_step(delta, flags, self.u, self.buf)
        self.frame = self.buf.raw
        (self.report,) = self.rx.feed(self.frame)
        for i in range(4):
            f = 0.68 if disturbed and i == 1 else 1.0
            target = SPEED[i] * GAIN[i] * f * self.u[i]
            self.vel[i] += (1 - math.exp(-DT / TAU[i])) * (target - self.vel[i])
            if locked and i == 3:
                self.vel[i] = 0.0
            if i >= 2 or wheel_mm is None:
                self.q[i] += DT * self.vel[i]
            if i >= 2 and self.q[i] < 0.0:
                self.q[i] = self.vel[i] = 0.0
