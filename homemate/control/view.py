"""Single-threaded MuJoCo window for following the base during a mission."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from .drive import Feedback, Velocity
from .mujoco_base import MujocoBase


@contextmanager
def open_view(base: MujocoBase) -> Iterator[Callable[[Feedback, Velocity, str], None]]:
    import glfw
    import mujoco as mj

    if not glfw.init():
        raise OSError("Cannot open a display. Run without --view for headless simulation.")
    try:
        window = glfw.create_window(960, 600, "HomeMate | MuJoCo", None, None)
        if not window:
            raise OSError("Failed to create a GLFW window")
        glfw.make_context_current(window)
        ctx = mj.MjrContext(base.model, mj.mjtFontScale.mjFONTSCALE_150)
        scene = mj.MjvScene(base.model, maxgeom=1000)
        options = mj.MjvOption()
        camera = mj.MjvCamera()
        mj.mjv_defaultCamera(camera)
        camera.distance, camera.elevation, camera.azimuth = 2.65, -57, 110
        start = time.monotonic() - base.data.time

        def draw(state: Feedback, command: Velocity, phase: str) -> None:
            glfw.poll_events()
            if glfw.window_should_close(window) or glfw.get_key(window, glfw.KEY_ESCAPE):
                raise KeyboardInterrupt
            camera.lookat[:] = (state.x, state.y, .10)
            viewport = mj.MjrRect(0, 0, *glfw.get_framebuffer_size(window))
            mj.mjv_updateScene(base.model, base.data, options, None, camera,
                               mj.mjtCatBit.mjCAT_ALL, scene)
            mj.mjr_render(viewport, scene, ctx)
            label = (f"{phase}   {state.time_s:.1f} s\n"
                     f"v {command.linear:.2f} m/s    w {command.angular:.2f} rad/s\n"
                     f"Front {state.front_m:.2f} m")
            mj.mjr_overlay(mj.mjtFont.mjFONT_NORMAL, mj.mjtGridPos.mjGRID_TOPLEFT,
                           viewport, label, "", ctx)
            glfw.swap_buffers(window)
            time.sleep(max(0, start + state.time_s - time.monotonic()))

        try:
            yield draw
        finally:
            ctx.free()
            glfw.destroy_window(window)
    finally:
        glfw.terminate()
