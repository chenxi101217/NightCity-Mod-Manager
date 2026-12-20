"""Fetch pinned public data files into the isolated development tree."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
folder = root / ".local-ai/models/base"
manifest = json.loads((root / "training/base-files.json").read_text())
model = "mlx-community/Qwen2.5-Coder-1.5B-Instruct-4bit"
revision = "b3252a2f97102b1fb1571fec2c9b27219a8536be"


def valid(path, item):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != item["bytes"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]


if __name__ == "__main__":
    folder.mkdir(parents=True, exist_ok=True)
    for name, item in manifest.items():
        if name != Path(name).name or not name.endswith((".json", ".txt", ".safetensors")):
            raise ValueError(name)
        dest = folder / name
        if not valid(dest, item):
            with tempfile.TemporaryDirectory(dir=folder) as work:
                temp = Path(work) / name
                for origin in (f"https://huggingface.co/{model}/resolve/{revision}/",
                               f"https://modelscope.cn/models/{model}/resolve/master/"):
                    result = subprocess.run(["/usr/bin/curl", "--disable", "--fail", "--location",
                                             "--proto", "=https", "--proto-redir", "=https", "--retry", "1",
                                             "--connect-timeout", "10", "--max-time", "900", "--max-filesize",
                                             str(item["bytes"]), "--output", str(temp), origin + name])
                    if result.returncode == 0 and valid(temp, item):
                        temp.replace(dest)
                        break
                else:
                    raise SystemExit(f"Could not verify {name}")
        print("Verified", name)
