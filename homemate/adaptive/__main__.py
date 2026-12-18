"""Order-independent Llama dispatch with a sensor-bound second approach."""

from ..dispatch.__main__ import RoutedEpisode, main
from ..manipulation import ManipulationError
from ..team.agents import MAX_PICK_REACH_M, forward_reach
from .docking import shift
from .manager import SemanticManager, dispatch
from .scenes import OUT, cases


class DockingEpisode(RoutedEpisode):
    def prepare(self):
        self.report["check_reach"] = True
        state = super().prepare()
        if state is not None:
            state["check_reach"] = True
        return state

    def change_view(self, station):
        frame = self.scans[-1]
        if not frame["ok"] or forward_reach(frame) <= MAX_PICK_REACH_M:
            return super().change_view(station)
        if (
            self.arm.holding
            or self.task.target is not None
            or self.anchor != frame["pose"]["xy"]
        ):
            raise ManipulationError("unsafe_docking_state")
        self.set_phase("fine_dock")
        result = shift(self.base, frame)
        self.radial = True
        self.detector.camera = "review_rgb"
        return result


class AdaptiveEpisode(DockingEpisode):
    select_skill = staticmethod(dispatch)


if __name__ == "__main__":
    main(
        manager_class=SemanticManager,
        episode_class=AdaptiveEpisode,
        output=OUT / "new",
        cases=cases(),
        description=__doc__,
    )
