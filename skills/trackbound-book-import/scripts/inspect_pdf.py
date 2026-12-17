#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pymupdf>=1.24"]
# ///
"""
Step 1 for a PDF: what is in it. Same work files as inspect_epub.py
(inventory.md, chapters/, blocks/, book.json), plus the book's images in
<work>/images/ and its first page as images/cover.jpg.

  uv run inspect_pdf.py BOOK.pdf [--work trackbound-work] [options]
  (or: python3 -m pip install pymupdf, then python3 inspect_pdf.py …)

Needs the PDF's text layer - an export from a layout program, not a scan.
Running heads and page numbers are left out (inventory.md says how many).
Blocks are marked: "box" (inside a filled area), "table", "on-image" (text
lying on an image: map labels, captions printed on a photo) and "tiny"
(axis labels, map numbers, icons). Running text leaves on-image and tiny
blocks out unless the mapping names them on their own.

When render_pages.py shows the reading went wrong, read again with:
  --columns 1|2        instead of detecting columns per page
  --margin 0.05        top/bottom share of the page for running heads (0.07)
  --label-size 0.5     text below this share of the body size is marked
                       "tiny" - axis labels, map numbers (0.65)
  --skip-pages 1-2,115 pages to leave out completely (covers, ads, index)
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402
from tbcore.inventory import write_inventory  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--work", default="trackbound-work")
    ap.add_argument("--columns", choices=["auto", "1", "2"], default="auto")
    ap.add_argument("--margin", type=float, default=0.07)
    ap.add_argument("--label-size", type=float, default=0.65)
    ap.add_argument("--skip-pages", default="")
    a = ap.parse_args()
    require_consent(a.work)
    skip = set()
    for part in filter(None, a.skip_pages.split(",")):
        lo, _, hi = part.partition("-")
        skip.update(range(int(lo), int(hi or lo) + 1))
    try:
        from tbcore.pdf import PdfBook
    except ImportError:
        sys.exit("PyMuPDF is missing: run this script with `uv run`, or install it with "
                 "`python3 -m pip install pymupdf` (into a virtual environment).")
    work = Path(a.work)
    try:
        book = PdfBook(a.pdf, work, columns=a.columns, margin=a.margin, label_size=a.label_size, skip_pages=skip)
        chapters = book.chapters()
    except ValueError as e:
        sys.exit(str(e))
    options = {"columns": a.columns, "margin": a.margin, "label_size": a.label_size, "skip_pages": a.skip_pages}
    write_inventory(work, {"type": "pdf", "path": str(Path(a.pdf).resolve()), "options": options},
                    book.meta, book.cover, chapters,
                    notes=[f"body text size: {book.body:g} pt", f"reading options: {options}"] + book.notes)


if __name__ == "__main__":
    main()
