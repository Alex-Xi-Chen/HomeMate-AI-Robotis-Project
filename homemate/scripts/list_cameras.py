"""Enumerate available webcam indices for --camera-index.

Run this from your own terminal (not a background/automated shell) so macOS
can show its camera-permission prompt::

    python -m homemate.scripts.list_cameras

On macOS with Continuity Camera enabled, an iPhone can register ahead of the
built-in camera at index 0. This opens each index in turn, grabs one frame,
and pops up a preview window for a second so you can tell which index is
which — then pass the right one to ``homemate.main --camera-index N``.
"""

from __future__ import annotations

import sys


def main() -> int:
    try:
        import cv2
    except ImportError:
        print("[FAIL] opencv-python not installed. Run: pip install -r requirements.txt")
        return 1

    found = []
    for idx in range(5):
        cap = cv2.VideoCapture(idx)
        if not cap.isOpened():
            cap.release()
            continue
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            continue
        found.append(idx)
        print(f"[info] index {idx}: opened, frame shape={frame.shape} — showing preview for 2s")
        cv2.imshow(f"camera index {idx} (any key / wait to continue)", frame)
        cv2.waitKey(2000)
        cv2.destroyAllWindows()
        cap.release()

    if not found:
        print("[FAIL] No camera indices opened. Check System Settings > Privacy & "
              "Security > Camera permissions for this terminal app.")
        return 2

    print(f"[OK] Usable camera indices: {found}")
    print("Pass the one showing your own face as: "
          "python -m homemate.main --camera-index N")
    return 0


if __name__ == "__main__":
    sys.exit(main())
