#!/usr/bin/env python3
"""
Step 1: what is in the EPUB. Writes into the work folder

  inventory.md            the overview to read first: metadata, the chapter
                          table, block formats and each chapter's first lines
  chapters/<chapter>.md   one chapter in full: every block (id, flags, text,
                          long paragraphs shortened) and every image
  blocks/<chapter>.json   every block of a chapter (id, kind, text, html,
                          bold/italic, css class) and its images
  book.json               metadata, cover, chapter list (for the later steps)

  python3 inspect_epub.py BOOK.epub [--work trackbound-work]

Block ids ("c12.b5") and image ids ("c12.i0") are what mapping.json refers
to.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402
from tbcore.epub import Book  # noqa: E402
from tbcore.inventory import write_inventory  # noqa: E402

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("epub")
    ap.add_argument("--work", default="trackbound-work")
    a = ap.parse_args()
    require_consent(a.work)
    try:
        book = Book(a.epub)
    except ValueError as e:
        sys.exit(str(e))
    chapters = list(book.chapters())
    write_inventory(Path(a.work), {"type": "epub", "path": str(Path(a.epub).resolve())},
                    book.meta, book.cover, chapters)


if __name__ == "__main__":
    main()
