"""Optional full two-prompt Llama evaluation on every grasp, bypassing lookup."""

from ..dispatch.__main__ import main
from . import OUT
from .__main__ import CalibratedEpisode
from .router import OnlineManager
from .scenes import trials

if __name__ == "__main__":
    main(
        manager_class=OnlineManager,
        episode_class=CalibratedEpisode,
        output=OUT / "live",
        cases=trials(),
        description=__doc__,
    )
