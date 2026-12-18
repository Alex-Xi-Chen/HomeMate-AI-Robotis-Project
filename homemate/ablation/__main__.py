"""Run the registered self- or cross-attention ensemble on a full delivery."""

from ..autonomy.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main(rgbd=True, aligned=True))
