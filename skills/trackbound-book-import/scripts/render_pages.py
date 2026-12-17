#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.24"]
# ///
"""
Look at PDF pages: renders pages as PNG into <work>/pages/ with every block
of the inventory outlined and labelled with its id ("b5"), and images with
theirs ("i0"). Compare a page with chapters/<id>.md: is the reading order
right, are boxes and captions where you expect, is a label missing or a
heading taken for text? If not, read again with inspect_pdf.py's options.

  uv run render_pages.py 21 22 40-42 [--work trackbound-work] [--plain]

--plain renders without the outlines (to see the page as the reader would).
"""
import argparse
import json
import sys
sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", nargs="+")
    ap.add_argument("--work", default="trackbound-work")
    ap.add_argument("--plain", action="store_true")
    a = ap.parse_args()
    require_consent(a.work)
    try:
        import pymupdf
    except ImportError:
        sys.exit("PyMuPDF is missing: run with `uv run`, or `python3 -m pip install pymupdf`.")
    work = Path(a.work)
    info = json.loads((work / "book.json").read_text(encoding="utf-8"))
    if (info.get("source") or {}).get("type") != "pdf":
        sys.exit("render_pages.py is for PDF books (inspect_pdf.py first).")
    wanted = set()
    for p in a.pages:
        lo, _, hi = p.partition("-")
        wanted.update(range(int(lo), int(hi or lo) + 1))
    # blocks and images per page
    marks = {}
    for ch in info["chapters"]:
        data = json.loads((work / "blocks" / f"{ch['id']}.json").read_text(encoding="utf-8"))
        for b in data["blocks"]:
            for page, *box in b.get("boxes", []):
                marks.setdefault(page, []).append((b["id"], box, (0.85, 0.25, 0.1)))
    doc = pymupdf.open(info["source"]["path"])
    out = work / "pages"
    out.mkdir(exist_ok=True)
    for pno in sorted(wanted):
        if not 1 <= pno <= len(doc):
            continue
        page = doc[pno - 1]
        if not a.plain:
            for bid, box, color in marks.get(pno, []):
                r = pymupdf.Rect(box)
                page.draw_rect(r, color=color, width=0.8)
                page.insert_text((r.x0 + 1, r.y0 + 7), bid.split(".")[1], fontsize=7, color=color)
            for img in page.get_image_info():
                page.draw_rect(pymupdf.Rect(img["bbox"]), color=(0.1, 0.4, 0.9), width=0.8, dashes="[3] 0")
        dest = out / f"p{pno}.png"
        page.get_pixmap(dpi=90).save(str(dest))
        print(dest)


if __name__ == "__main__":
    main()
