"""Download pinned, public upstream assets, never redistribute base checkpoints."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
import urllib.request

from .protocol import MODELS

LLAMA = "bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/5ab33fa94d1d04e903623ae72c95d1696f09f9e8/"
SMOL = "lerobot/smolvla_base/resolve/5e8d12a6e2975b0e5e5fce7c8caf47c371d257b6/"
VLM = "HuggingFaceTB/SmolVLM2-500M-Video-Instruct/resolve/4cde9d208e19519c36917aa170fffc7e381aa0ad/"
FILES = {
    "llama.gguf": (
        LLAMA + "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "6c1a2b41161032677be168d354123594c0e6e67d2b9227c84f296ad037c728ff",
    ),
    "model.safetensors": (
        SMOL + "model.safetensors",
        "7cd549ac2351fb069c0ddb3c34ad2d09cfc92b56a15dccdfc2e41467aaca01eb",
    ),
    "config.json": (
        SMOL + "config.json",
        "650584b56c104720f7a3c91d1ec6bec9e8de8ac11e60c92ba2fa82d93eda147d",
    ),
}
for key, value in {
    "added_tokens.json": "74135b8664b56088c0006f1c8e848d79a8eba003411f72ebf1dc2ee96227be3a",
    "chat_template.json": "9bc4f36b8d064f824368648472a4a09268c4bbf9bf930f04fae47f1f596dae92",
    "config.json": "ea6bc1237e96247f6258de3e202e2e62b93d6f386dc47e7b36b5588bf3a15e17",
    "preprocessor_config.json": "149e315d9410368e5491455bb06e0f763426e9e56cca731c13b24404a29b6374",
    "processor_config.json": "f3ad45028447b3562b4752be0d5916d6806c1ef589091a469608dcf0faa1737c",
    "special_tokens_map.json": "2dfea2a426162316ff1567c82bc6d36d9690cd9f90455f075c77daca78b45c60",
    "tokenizer.json": "5ece781dc8d2b2f3e2f289ca0ae50b17cfc27dd27bfe7971bb8241e0b964331a",
    "tokenizer_config.json": "8b262ec2acb7773caac7b1e59edf921671cdb4c7c815a9c714242540d3fcb531",
}.items():
    FILES["vlm/" + key] = (VLM + key, value)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ensure(group, download=False):
    for key, (remote, digest) in FILES.items():
        if group != "all" and (group == "llama") != (key == "llama.gguf"):
            continue
        dest = MODELS / key
        if dest.exists() and sha(dest) == digest:
            continue
        if not download:
            raise ValueError(
                f"Missing or corrupt {key}. Run python -m homemate.imitation.assets"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
            from pathlib import Path

            source = Path(directory) / dest.name
            with (
                urllib.request.urlopen(
                    "https://huggingface.co/" + remote, timeout=300
                ) as response,
                source.open("wb") as f,
            ):
                shutil.copyfileobj(response, f)
            if sha(source) != digest:
                raise ValueError(f"Checksum failed for {key}")
            source.replace(dest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--group", choices=("smolvla", "llama", "all"), default="all")
    args = ap.parse_args()
    ensure(args.group, download=True)
    print("Verified", args.group)
