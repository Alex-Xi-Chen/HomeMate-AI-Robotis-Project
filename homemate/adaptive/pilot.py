"""Rear-edge diagnostic in MuJoCo with docking but the original joint interpolation."""

from ..dispatch.__main__ import main
from .__main__ import DockingEpisode
from .scenes import OUT


class JointEpisode(DockingEpisode):
    def change_view(self, station):
        result = super().change_view(station)
        self.radial = False
        return result


if __name__ == "__main__":
    main(episode_class=JointEpisode, output=OUT / "pilot", description=__doc__)
