"""Use the frozen CLIP and PointNet++ backbones with a trained cross-attention head."""

from ..autonomy.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main(rgbd=True, cross=True))
