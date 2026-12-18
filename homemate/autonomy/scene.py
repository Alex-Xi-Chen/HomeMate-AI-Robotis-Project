"""Two worktops and a moving cart. Only this simulator knows the test fixture."""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree import ElementTree as ET

from ..control.mujoco_base import WHEEL_RADIUS
from ..manipulation.model import vector
from ..manipulation.scene import (
    CUP_H,
    OPEN,
    TABLE_Z,
    ManipulatorBase,
    initialize,
    setup,
)
from ..world.apartment import Apartment
from .firmware import H743, Interlock, wire

# Calibrated worktop centres and safe stopping cells, not a list of object positions.
STATIONS = {"side": ((8, 4), (4.8, -2.91)), "kitchen": ((14, 4), (8.4, -2.91))}
DROP = (4, 3)


@dataclass(frozen=True)
class Scenario:
    mug: str | None
    cart: bool = False
    misses: int = 0
    interlock: bool = False
    decoy: bool = True
    offset: float = 0.0
    diameter_mm: float = 84.0
    yaw_deg: float = 0.0
    color: str = "white"
    kind: str = "mug"
    clutter: bool = False
    handle_scale: float = 1.0

    def decorate(self, root):
        """Optional worktop fixtures supplied by a scenario subclass."""

    @property
    def worktop_boxes(self):
        return ()


SCENARIOS = {
    "recovery": Scenario("kitchen", cart=True, misses=1, offset=-0.014),
    "near": Scenario("side", offset=0.026),
    "nominal": Scenario("kitchen"),
    "missing": Scenario(None),
    "retry_limit": Scenario("side", misses=2),
    "interlock": Scenario("kitchen", interlock=True),
}


def populate(root, case):
    import copy

    from ..manipulation.scene import _object

    setup(root, "mug" if case.mug else "empty")
    root.find("option").set("timestep", ".001")
    world = root.find("worldbody")
    table = copy.deepcopy(world.find("body[@name='kitchen_top']"))
    table.set("name", "side_top")
    table.set("pos", vector((*STATIONS["side"][1], TABLE_Z)))
    table.find("geom[@name='kitchen_top']").set("name", "side_top")
    table.find("geom[@name='backboard']").set("name", "side_back")
    world.append(table)
    if case.mug:
        world.find("body[@name='cup']").set(
            "pos",
            vector(
                (
                    STATIONS[case.mug][1][0] + case.offset,
                    STATIONS[case.mug][1][1],
                    TABLE_Z + CUP_H + 0.0001,
                )
            ),
        )
        from ..rgbd.fixtures import configure

        configure(world, case, STATIONS[case.mug][1])
    case.decorate(root)
    if case.decoy:
        # The second free rigid object never supplies labels to the verifier.
        holder = ET.Element("worldbody")
        _object(holder, "apple")
        apple = holder.find("body")
        apple.set("name", "decoy")
        apple.find("freejoint").set("name", "decoy_free")
        xy = STATIONS["kitchen" if case.mug == "side" else "side"][1]
        apple.set("pos", vector((*xy, TABLE_Z + CUP_H + 0.0001)))
        world.append(apple)
    # Each liner extends 5.5 mm past its carrier. The minimum carrier gap is 84 mm.
    for name in ("pad_a", "pad_b"):
        world.find(f".//geom[@name='{name}']").set("size", ".0145 .022 .065")
    if case.cart:
        cart = ET.SubElement(world, "body", name="cart", mocap="true", pos="6 -3 .18")
        ET.SubElement(
            cart,
            "geom",
            name="cart_box",
            type="box",
            size=".18 .18 .18",
            rgba=".92 .26 .04 1",
        )
        ET.SubElement(
            cart,
            "geom",
            type="box",
            size=".182 .182 .015",
            pos="0 0 .09",
            rgba=".99 .76 .19 1",
        )
        ET.SubElement(
            cart,
            "geom",
            type="box",
            size=".14 .14 .018",
            pos="0 0 .17",
            material="graphite",
        )


class Twin(ManipulatorBase):
    def __init__(self, case: Scenario, *, parked=False):
        self.case = case
        self.started = None
        self.cycles = 0
        self.extra_solids = (
            ("side_top", "side_back")
            + case.worktop_boxes
            + (("cart_box",) if case.cart else ())
        )
        self.cart_contacts = 0
        self.closest_cart = None
        home = Apartment()

        def reset(sim):
            initialize(sim)
            if parked:
                # Bench evaluation starts facing the side table. Do not change
                # any joint position after the initial gravity settling step.
                sim.data.qpos[3:7] = [2**-0.5, 0, 0, -(2**-0.5)]

        super().__init__(
            home,
            STATIONS["side"][0] if parked else home.room("living_room").center,
            markers=((8, 4), (14, 4)),
            setup_scene=lambda root: populate(root, case),
            initialize=reset,
        )
        self.mcu = H743()
        self.axles = [self.data.joint(n) for n in ("left_axle", "right_axle")]

    def update_fixture(self):
        x, y = self.data.body("base").xpos[:2]
        if self.case.interlock and x >= 3.6:
            self.mcu.drive.ok = False
        if self.case.cart:
            if x > 4.96 and self.started is None:
                self.started = self.data.time
            if self.started is not None:
                self.data.mocap_pos[0, 1] = -3.0 + min(
                    0.6, (self.data.time - self.started) * 0.55
                )
            cx, cy = self.data.mocap_pos[0, :2]
            gap = float(
                (max(abs(x - cx) - 0.18, 0) ** 2 + max(abs(y - cy) - 0.18, 0) ** 2)
                ** 0.5
            )
            self.closest_cart = min(
                self.closest_cart if self.closest_cart is not None else 100, gap
            )

    def step(self, command):
        if self.mcu.stopped:
            raise Interlock("h743_interlock" if self.mcu.faults else "h743_stopped")
        if self.setpoints is not None and (command.linear or command.angular):
            raise Interlock("base_not_parked")
        try:
            for tick in range(10):
                self.update_fixture()
                if self.cycles % 4 == 0:
                    self.mcu.send(
                        wire.RUN,
                        round(command.linear * 1000),
                        round(command.angular * 1000),
                    )
                self.cycles += 1
                wheel, screw = self.mcu.tick(
                    [a.qpos[0] * WHEEL_RADIUS * 1000 for a in self.axles]
                )
                self.data.ctrl[:2] = [v / (WHEEL_RADIUS * 1000) for v in wheel]
                self.data.ctrl[-2:] = [OPEN - x / 1000 for x in screw]
                if self.setpoints is None:
                    self._mj.mj_step(self.model, self.data, nstep=5)
                else:
                    for sample in self.setpoints[tick * 5 : tick * 5 + 5]:
                        self.data.ctrl[2:8] = sample[:6]
                        self._mj.mj_step(self.model, self.data)
                if self.case.cart:
                    for pair in self.data.contact.geom:
                        if self.model.body("cart").id in self.model.geom_bodyid[pair]:
                            self.cart_contacts += 1
                            raise Interlock("cart_contact")
            self.setpoints = None
            return self.observe()
        except Exception:
            self.stop()
            raise

    def stop(self):
        self.data.ctrl[:2] = 0
        self.mcu.stop()
