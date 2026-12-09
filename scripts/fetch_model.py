import argparse
import hashlib
import shutil
import time
from pathlib import Path
from urllib.request import urlopen

REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
BASE_URL = f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{REVISION}"
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(directory, remote_path, checksum):
    destination = directory / Path(remote_path).name
    if destination.exists() and sha256(destination) == checksum:
        return
    partial = destination.with_suffix(".part")
    for attempt in range(1, 4):
        try:
            print(f"Downloading {remote_path} (attempt {attempt})", flush=True)
            with urlopen(f"{BASE_URL}/{remote_path}", timeout=60) as response:
                with partial.open("wb") as file:
                    shutil.copyfileobj(response, file)
            if sha256(partial) != checksum:
                raise OSError(f"SHA-256 mismatch for {remote_path}")
            partial.replace(destination)
            return
        except OSError:
            if attempt == 3:
                raise
            time.sleep(attempt * 2)
        finally:
            partial.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for remote_path, checksum in FILES.items():
        download(args.directory, remote_path, checksum)
