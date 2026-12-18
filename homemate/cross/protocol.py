"""Fixed groups for training, evaluation, and archive verification."""

from ..rgbd.audit import IDS as REFERENCE

CLASSES = ("white_mug", "colored_mug", "can", "apple")
MODES = ("fusion", "cross")
THRESHOLD = 0.80
SIZES = (77, 82, 87, 93)
VIEWS = ((-26, -0.018, False), (-9, 0.009, True), (9, 0.021, False), (26, -0.012, True))
COLORS = ("red", "blue", "green", "yellow")
EXTRA = tuple(
    [f"mug-new-{size}-{i}" for size in SIZES for i in range(4)]
    + [f"{color}-new-{i}" for color in COLORS for i in range(2)]
    + [f"can-new-{size}" for size in SIZES]
    + ["apple-small", "apple-large", "apple-pair", "empty-extra"]
)
ALL = REFERENCE + EXTRA


def valid_observation(obs):
    """Independent stdlib check for live decisions and archived task observations."""
    import math

    def distribution(numbers, n):
        return (
            len(numbers) == n
            and all(0 <= x <= 1 for x in numbers)
            and math.isclose(sum(numbers), 1.0, abs_tol=2e-6)
        )

    valid = []
    for c in obs["instances"]:
        if obs["mode"] == "fusion":
            a, b = c["clip"]["mug"], c["pointnet"]["mug"]
            score = math.sqrt(a * b)
            confidence = min(a, b) >= 0.60
        elif obs["mode"] in ("cross", "self"):
            dist = c["probabilities"]
            if set(dist) != set(CLASSES) or not distribution(dist.values(), 4):
                return False
            weights = c["attention"]
            image_key, cloud_key = (
                ("cloud_to_image", "image_to_cloud")
                if obs["mode"] == "cross"
                else ("image_to_image", "cloud_to_cloud")
            )
            if not distribution(weights.get(image_key, ()), 50) or not distribution(
                weights.get(cloud_key, ()), 11
            ):
                return False
            score = dist["white_mug"]
            confidence = True
        else:
            return False
        allowed = bool(
            c["pose"]
            and c["pose"]["yaw_rad"] is not None
            and c["white_fraction"] >= 0.60
            and confidence
            and score >= 0.80
        )
        if allowed != c["accepted"] or not math.isclose(score, c["score"]):
            return False
        if allowed:
            valid.append(c)
    ok = len(valid) == 1
    return (
        ok == obs["ok"] == bool(obs["pose"])
        and obs.get("event", "seen" if ok else "rejected")
        == ("seen" if ok else "rejected")
        and (
            not ok
            or (
                valid[0]["pose"] == obs["pose"]
                and math.isclose(valid[0]["score"], obs["scores"]["mug"])
            )
        )
    )
