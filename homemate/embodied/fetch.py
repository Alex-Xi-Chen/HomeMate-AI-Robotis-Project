"""Download and verify the pinned quantized CLIP model for local inference."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path

DEFAULT_DIR = Path("runs/clip")
REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"
BASE_URL = f"https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/{REVISION}"
FILES = {
    "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
    "onnx/model_quantized.onnx": "0898a3facfdb27f0a041e57649b4989cfd094e4a0040d6ae75ed69917dfc7328",
}


def verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest() == digest


def ensure_model(directory: Path, *, download: bool = False) -> None:
    for remote, digest in FILES.items():
        dest = directory / Path(remote).name
        if verified(dest, digest):
            continue
        if not download:
            raise ValueError(
                f"Missing or corrupt {dest}. Run python -m homemate.embodied.fetch "
                f"--clip-dir {directory}"
            )
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            incoming = Path(tmp) / dest.name
            with urllib.request.urlopen(f"{BASE_URL}/{remote}", timeout=120) as response:
                with incoming.open("wb") as output:
                    shutil.copyfileobj(response, output)
            if not verified(incoming, digest):
                raise ValueError(f"Checksum failed for {dest.name}")
            incoming.replace(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip-dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args()
    ensure_model(args.clip_dir, download=True)
    print(f"Verified CLIP in {args.clip_dir}")
