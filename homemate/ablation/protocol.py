"""Pre-specified design. No training or simulator dependencies."""

from pathlib import Path

MODES = ("self", "cross")
CONDITIONS = ("clean", "occlusion", "lighting", "clutter", "combined")
SEEDS = (377, 811, 1613)
SPLITS = (14, 4, 4)
VIEWS = 3
EPOCHS = 16
N_POS, N_NEG = 16, 8
WEIGHTS = Path(__file__).with_name("weights")
REPORT = Path("docs/ablation")
PAIRS = REPORT / "pairs.npz"
FEATURES = Path("runs/ablation/features.npz")
RUNS = Path("runs/ablation/bench")
