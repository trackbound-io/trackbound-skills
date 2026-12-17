"""
The work folder's inventory, the same for every source (EPUB, PDF):

  inventory.md            the overview to read first
  chapters/<chapter>.md   one chapter in full
  blocks/<chapter>.json   every block of a chapter and its images
  book.json               source, metadata, cover, chapter list

A chapter is anything with: id, href, toc_titles, blocks, images,
title(), words().
"""
import json
import re
from pathlib import Path

from .text import COORD

LABEL = re.compile(r"^([^:|]{2,40}):\s+\S")


def flags(b: dict) -> str:
    f = []
    if b.get("page"):
        f.append(f"p.{b['page']}")
    if b["kind"] != "p":
        f.append(b["kind"])
    if b["bold"]:
        f.append("bold")
    if b["italic"]:
        f.append("italic")
    if b.get("size") and b["size"] not in ("1em", "1.0em", "1rem", "1.0rem", "100%"):
        f.append(f"size {b['size']}")
    f += b.get("marks") or []
    if COORD.search(b["text"]):
        f.append("coords")
    if LABEL.match(b["text"]):
        f.append("label")
    return ",".join(f)


def image_hint(img: dict) -> str:
    w, h = img.get("width"), img.get("height")
    if not w or not h:
        return ""
    r = w / h
    if r >= 3.2 and 500 <= w < 1000:
        return "wide strip (elevation profile?)"
    if r >= 2.5 and w < 500:
        return "small wide image (logo, banner?)"
    if w < 200 or h < 200:
        return "small (icon/symbol?)"
    return ""



def write_inventory(work: Path, source: dict, meta: dict, cover, chapters: list, notes=()):
    """source: {"type": "epub"|"pdf", "path": ...}; notes: extra lines for
    the overview (e.g. what the PDF reader left out)."""
    (work / "blocks").mkdir(parents=True, exist_ok=True)
    (work / "chapters").mkdir(parents=True, exist_ok=True)
    book_meta = meta
    md = [f"# Inventory: {book_meta.get('title') or '(no title in the metadata)'}", ""]
    md += [f"- **{k}:** {v}" for k, v in book_meta.items() if v]
    md += [f"- **source:** {source['type']}", f"- **cover image:** {cover or 'none found'}",
           f"- **chapters:** {len(chapters)}", f"- **words:** {sum(c.words() for c in chapters)}"]
    md += [f"- {n}" for n in notes] + [""]
    md += ["## Chapters", "", "| id | toc title | blocks | words | images |", "|---|---|---|---|---|"]
    for c in chapters:
        md.append(f"| {c.id} | {c.title()[:70].replace('|', '/')} | {len(c.blocks)} | {c.words()} | {len(c.images)} |")
    md.append("")

    # what the CSS says: the formats that mark headings in layout exports
    styles = {}
    for c in chapters:
        for b in c.blocks:
            key = (b["kind"], b["bold"], b.get("size"))
            styles.setdefault(key, [0, b["text"][:50]])[0] += 1
    md += ["## Block formats", "", "| kind | bold | size | count | example |", "|---|---|---|---|---|"]
    for (kind, bold, size), (n, ex) in sorted(styles.items(), key=lambda x: -x[1][0])[:25]:
        md.append(f"| {kind} | {'bold' if bold else ''} | {size or ''} | {n} | {ex.replace('|', '/')} |")
    md.append("")

    md += ["## Chapters at a glance", "", "First lines of each chapter; the whole chapter is in `chapters/<id>.md`.", ""]
    for c in chapters:
        lines = [f"# {c.id} – {c.title()}", "", f"{len(c.blocks)} blocks, {c.words()} words, {len(c.images)} images", ""]
        imgs = {}
        for img in c.images:
            imgs.setdefault(img["before_block"], []).append(img)

        def img_line(img):
            hint = "; ".join(h for h in (img.get("map_hint"), image_hint(img)) if h)
            return (f"- 🖼 `{img['id']}` {img['src'].split('/')[-1]} {img['width']}×{img['height']}"
                    + (f" alt=\"{img['alt']}\"" if img["alt"] else "") + (f" – {hint}" if hint else ""))

        for b in c.blocks:
            lines += [img_line(i) for i in imgs.get(b["id"], [])]
            text = b["text"] if len(b["text"]) <= 220 else b["text"][:200] + f" … [{len(b['text'].split())} words]"
            lines.append(f"- `{b['id']}` [{flags(b)}] {text}")
        lines += [img_line(i) for i in imgs.get("end", [])]
        (work / "chapters" / f"{c.id}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        md.append(f"### {c.id} – {c.title()[:80]}")
        md += [f"- `{b['id']}` [{flags(b)}] {b['text'][:100]}" for b in c.blocks[:6]]
        if len(c.blocks) > 6:
            md.append(f"- … {len(c.blocks) - 6} more blocks, {len(c.images)} images → chapters/{c.id}.md")
        md.append("")
        (work / "blocks" / f"{c.id}.json").write_text(json.dumps(
            {"id": c.id, "href": c.href, "title": c.title(), "toc_titles": c.toc_titles,
             "blocks": c.blocks, "images": c.images}, ensure_ascii=False, indent=1), encoding="utf-8")

    (work / "inventory.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (work / "book.json").write_text(json.dumps({
        "source": source, "meta": book_meta, "cover": cover,
        "chapters": [{"id": c.id, "href": c.href, "title": c.title(), "blocks": len(c.blocks),
                      "words": c.words(), "images": len(c.images)} for c in chapters],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(chapters)} chapters, {sum(len(c.blocks) for c in chapters)} blocks, "
          f"{sum(len(c.images) for c in chapters)} images -> {work / 'inventory.md'}")
