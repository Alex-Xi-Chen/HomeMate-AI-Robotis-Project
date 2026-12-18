"""Run the unchanged adaptive supervisor on the new layouts."""

from ..adaptive.__main__ import AdaptiveEpisode
from ..adaptive.manager import SemanticManager
from ..dispatch.__main__ import main
from . import OUT
from .scenes import trials

if __name__ == "__main__":
    main(
        manager_class=SemanticManager,
        episode_class=AdaptiveEpisode,
        output=OUT / "before",
        cases=trials(),
        description=__doc__,
    )
