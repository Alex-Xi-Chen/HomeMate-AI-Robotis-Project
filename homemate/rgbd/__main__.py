"""Run HomeMate with CLIP and PointNet++ on registered RGB-D images."""

from ..autonomy.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main(rgbd=True))
