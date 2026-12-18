"""Run the empirically calibrated system in MuJoCo."""

from ..adaptive.__main__ import DockingEpisode
from ..dispatch.__main__ import main
from . import OUT
from .router import CalibratedManager, dispatch
from .scenes import trials


class CalibratedEpisode(DockingEpisode):
    select_skill = staticmethod(dispatch)


if __name__ == "__main__":
    main(
        manager_class=CalibratedManager,
        episode_class=CalibratedEpisode,
        output=OUT / "after",
        cases=trials(),
        description=__doc__,
    )
