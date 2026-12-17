#!/usr/bin/env python3
"""
Look at images before deciding: copies images out of the book into
<work>/preview/ so you (or the author) can open them - photo, route map,
elevation profile, logo?

  python3 extract_images.py c21 c22.i0 ... [--work trackbound-work]

A chapter id copies all of its images, an image id just that one.
"""
import argparse
import json
import posixpath
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402
from tbcore.source import Source  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--work", default="trackbound-work")
    a = ap.parse_args()
    require_consent(a.work)
    work = Path(a.work)
    book = Source(json.loads((work / "book.json").read_text(encoding="utf-8")), work)
    out = work / "preview"
    out.mkdir(exist_ok=True)
    n = 0
    for i in a.ids:
        ch = i.split(".")[0]
        data = json.loads((work / "blocks" / f"{ch}.json").read_text(encoding="utf-8"))
        for img in data["images"]:
            if img["id"] == i or i == ch:
                dest = out / f"{img['id']}{posixpath.splitext(img['src'])[1].lower()}"
                dest.write_bytes(book.read(img["src"]))
                print(dest, f"{img['width']}×{img['height']}")
                n += 1
    if not n:
        sys.exit("no such image")


if __name__ == "__main__":
    main()
