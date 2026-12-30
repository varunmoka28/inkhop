"""Prepare the public notification assets from the pinned InkHop artwork release."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

PACK = Path(__file__).parent / "pack"
SHA256 = "30171de0a9972c0706fa24c7ce352baee8a167f83610edb6e2526acb6565cd3e"


def prepare(archive, output=PACK):
    # The release digest pins the manifest and files. Never unpack an arbitrary ZIP.
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Expected inkhop-mascots.zip from mascots-v1.0.0")
    with zipfile.ZipFile(archive) as source:
        items = json.loads(source.read("manifest.json"))["items"]
        files = ["manifest.json", "LICENSE"]
        for item in items:
            for ext in ("webp", "png", "gif"):
                name = item[ext]
                if name != f"{item['sender']}/{item['action']}.{ext}":
                    raise ValueError(f"Unexpected asset path: {name}")
                files.append(name)
        if len(items) != 384 or len(set(files)) != len(files):
            raise ValueError("Expected 384 distinct notification animations")
        source.extractall(output, members=files)
    print(f"Prepared {len(items)} notification animations in {output}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 market/mascots/prepare.py path/to/inkhop-mascots.zip")
    prepare(Path(sys.argv[1]))
