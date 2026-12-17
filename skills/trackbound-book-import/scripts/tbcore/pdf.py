"""
PDF reading, book-independent (needs PyMuPDF): the PDF's text layer as
chapters of blocks (paragraphs, headings, list items) and images - the same
shape as tbcore.epub, so mapping, build and check work alike.

- Chapters: the PDF's outline (bookmarks) when it has one, else one
  chapter per page ("c0" = page 1).
- Page furniture (running heads, page numbers) - text in the top/bottom
  margin that repeats on many pages - is left out, and so is small text
  lying on an image (labels of maps and elevation profiles).
- Two-column pages are read column by column.
- Paragraphs that a page break or an image split are joined again; a word
  hyphenated at a line end is joined when the book writes it without the
  hyphen elsewhere (or the hyphen is a soft one).
- A PDF without a text layer (a scan) is refused: no OCR.
"""

import html
import re
from collections import Counter
from pathlib import Path

from .text import clean_ws, linkify_coords, map_hint

SHY = "­"
BULLETS = ("•", "·", "▪", "■", "●", "◦", "–", "*")
END_PUNCT = tuple('.!?:;"“”«»)…')
LOWER_START = re.compile(r"^[a-zäöüßàáâèéêìíîòóôùúûçñ]")


def text_of(lines) -> str:
    return clean_ws("".join(s["text"] for spans in lines for s in spans))


def _span_bold(s) -> bool:
    return bool(s["flags"] & 16) or bool(re.search(r"bold|black|heavy|semibold", s["font"], re.I))


def _span_italic(s) -> bool:
    return bool(s["flags"] & 2) or bool(re.search(r"italic|oblique", s["font"], re.I))


class PdfChapter:
    def __init__(self, idx: int, title: str | None, pages: list):
        self.idx, self.id = idx, f"c{idx}"
        self.href = f"pages {pages[0] + 1}-{pages[-1] + 1}" if pages else ""
        self.toc_titles = [title] if title else []
        self.pages = pages
        self.blocks, self.images = [], []

    def title(self) -> str:
        if self.toc_titles:
            return self.toc_titles[0]
        h = next((b for b in self.blocks if (b["kind"].startswith("h") or b["bold"])
                  and not set(b.get("marks", [])) & {"tiny", "on-image"}), None)
        return h["text"] if h else (self.blocks[0]["text"][:80] if self.blocks else "")

    def words(self) -> int:
        return sum(len(b["text"].split()) for b in self.blocks)


class PdfBook:
    def __init__(self, path, work: Path, columns: str = "auto", margin: float = 0.07,
                 label_size: float = 0.65, skip_pages: set | None = None):
        """columns: "auto", "1" or "2"; margin: share of the page height at
        top and bottom where running heads and page numbers sit; label_size:
        text smaller than this share of the body size is marked "tiny" (axis
        labels, map numbers); skip_pages: 1-based pages to leave out
        completely."""
        self.columns, self.margin, self.label_size = columns, margin, label_size
        self.skip_pages = skip_pages or set()
        import pymupdf  # noqa: F401 - imported here so EPUB users never need it

        self.pymupdf = pymupdf
        self.doc = pymupdf.open(path)
        if self.doc.needs_pass:
            raise ValueError("The PDF is password-protected - export it again without protection.")
        self.work = Path(work)
        (self.work / "images").mkdir(parents=True, exist_ok=True)
        self.notes = []
        self.pages = [p.get_text("dict") for p in self.doc]
        chars = sum(len(s["text"]) for d in self.pages for b in d["blocks"] if b["type"] == 0
                    for l in b["lines"] for s in l["spans"])
        if chars < 200 * max(1, len(self.doc) // 10):
            raise ValueError("The PDF has (almost) no text layer - it looks scanned. Export it from your "
                             "layout program (InDesign, Affinity, Word …) instead; scans are not supported.")
        md = self.doc.metadata or {}
        self.meta = {
            "title": md.get("title") or None, "creators": [md["author"]] if md.get("author") else [],
            "publisher": None, "language": None, "date": (md.get("creationDate") or "")[2:10] or None,
            "identifiers": [], "description": md.get("subject") or None,
            "generator": md.get("creator") or md.get("producer") or None,
        }
        self.body = self._body_size()
        self.vocab = self._vocabulary()
        self.furniture = self._furniture()
        self.cover = self._cover()

    # -- whole-book statistics ---------------------------------------------
    def _spans(self):
        for pno, d in enumerate(self.pages):
            for b in d["blocks"]:
                if b["type"] == 0:
                    for l in b["lines"]:
                        for s in l["spans"]:
                            yield pno, b, l, s

    def _body_size(self) -> float:
        sizes = Counter()
        for _, _, _, s in self._spans():
            sizes[round(s["size"] * 2) / 2] += len(s["text"].strip())
        return sizes.most_common(1)[0][0] if sizes else 10.0

    def _vocabulary(self) -> Counter:
        words = Counter()
        for _, _, _, s in self._spans():
            words.update(w.lower() for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", s["text"].replace(SHY, "")))
        return words

    def _furniture(self) -> set:
        """(page, line text) of running heads and page numbers: text in the
        top or bottom 7 % of the page that repeats (digits ignored) on at
        least a quarter of the pages, or is only a number."""
        seen, where = Counter(), []
        for pno, d in enumerate(self.pages):
            h = d["height"]
            for b in d["blocks"]:
                if b["type"] != 0:
                    continue
                for l in b["lines"]:
                    y0, y1 = l["bbox"][1], l["bbox"][3]
                    if y1 < self.margin * h or y0 > (1 - self.margin) * h:
                        text = clean_ws("".join(s["text"] for s in l["spans"]))
                        key = re.sub(r"\d+", "0", text)
                        where.append((pno, text, key, y0))
                        seen[key] += 1
        many = max(3, len(self.pages) // 4)
        # repeated, only a number, or a short line with the page number at
        # its start or end ("Routes and info - Chapter … | 19")
        number_rows = {(p, round(y)) for p, t, k, y in where if re.fullmatch(r"[0\s\-–|/]*", k)}
        out = {(p, t) for p, t, k, y in where
               if seen[k] >= many or re.fullmatch(r"[0\s\-–|/]*", k)
               # on the same line as the page number ("Routen und Infos … | 19")
               or (len(t.split()) <= 14 and any(q == p and abs(r - y) <= 3 for q, r in number_rows))}
        if out:
            kinds = Counter(re.sub(r"\d+", "0", t) for _, t in out)
            listed = "; ".join(f"„{k[:50]}“ ×{n}" for k, n in kinds.most_common(10))
            self.notes.append(f"page furniture left out: {len(out)} lines (running heads, page numbers - digits "
                              f"shown as 0): {listed}{' …' if len(kinds) > 10 else ''}")
        return out

    def _cover(self):
        pix = self.doc[0].get_pixmap(dpi=110)
        path = self.work / "images" / "cover.jpg"
        pix.save(str(path), jpg_quality=88)
        return "images/cover.jpg"

    # -- pages -------------------------------------------------------------
    def _page_images(self, pno: int, page):
        """(bbox, file, width, height, bytes) of the page's real images."""
        out = []
        area = page.rect.width * page.rect.height
        for k, info in enumerate(page.get_image_info(xrefs=True)):
            x0, y0, x1, y1 = info["bbox"]
            if (x1 - x0) < 60 or (y1 - y0) < 40 or (x1 - x0) * (y1 - y0) < 0.01 * area:
                continue
            xref = info.get("xref") or 0
            if xref and self.xref_pages[xref] > max(3, len(self.pages) // 3):
                continue  # a background or logo on most pages
            name = f"p{pno + 1}_{k}"
            try:
                a, b, c, d = (info.get("transform") or (1, 0, 0, 1, 0, 0))[:4]
                turned = abs(b) > 1e-3 or abs(c) > 1e-3 or a < 0 or d < 0
                if turned:
                    # rotated or mirrored on the page: cut out as it is seen
                    pix = page.get_pixmap(clip=info["bbox"], dpi=150)
                    ext, data = "png", pix.tobytes("png")
                elif xref:
                    img = self.doc.extract_image(xref)
                    ext, data = img["ext"].lower(), img["image"]
                    if ext not in ("jpeg", "jpg", "png") or img.get("smask"):
                        pix = self.pymupdf.Pixmap(self.doc, xref)
                        if pix.n - pix.alpha >= 4:
                            pix = self.pymupdf.Pixmap(self.pymupdf.csRGB, pix)
                        ext, data = "png", pix.tobytes("png")
                else:
                    pix = page.get_pixmap(clip=info["bbox"], dpi=150)
                    ext, data = "png", pix.tobytes("png")
            except Exception:  # an image PyMuPDF can't decode: left out
                continue
            ext = "jpg" if ext == "jpeg" else ext
            f = f"images/{name}.{ext}"
            (self.work / f).write_bytes(data)
            w, h = info.get("width"), info.get("height")
            out.append({"bbox": (x0, y0, x1, y1), "src": f, "width": w, "height": h, "bytes": len(data)})
        return out

    def _join_lines(self, lines: list) -> tuple:
        """Lines of one block -> (text, html, bold chars, italic chars, all chars)."""
        text_parts, html_parts = [], []
        bold = italic = total = 0
        for i, spans in enumerate(lines):
            for j, s in enumerate(spans):
                t = self._soft_hyphens(s["text"])
                n = len(t.strip())
                total += n
                b, it = _span_bold(s), _span_italic(s)
                bold += n if b else 0
                italic += n if it else 0
                h = html.escape(t, quote=False)
                if b and t.strip():
                    h = f"<strong>{h}</strong>"
                if it and t.strip():
                    h = f"<em>{h}</em>"
                text_parts.append(t)
                html_parts.append(h)
            if i < len(lines) - 1:
                joint = self._line_joint("".join(text_parts), "".join(s["text"] for s in lines[i + 1]))
                if joint == "join":
                    for parts in (text_parts, html_parts):
                        parts[-1] = re.sub(r"[-­]\s*(</(?:strong|em)>)*\s*$", lambda m: m.group(1) or "", parts[-1])
                elif joint == "hyphen":
                    for parts in (text_parts, html_parts):
                        parts[-1] = re.sub(r"­(\s*(</(?:strong|em)>)*)\s*$", r"-\1", parts[-1].rstrip())
                else:
                    text_parts.append(" ")
                    html_parts.append(" ")
        # a soft hyphen at the very end stays visible as "-": the paragraph may
        # go on in the next group (an image, a page) and be joined there
        text = clean_ws("".join(text_parts).rstrip().removesuffix(SHY) + ("-" if "".join(text_parts).rstrip().endswith(SHY) else ""))
        h = clean_ws("".join(html_parts).replace(SHY, ""))
        h = re.sub(r"</strong>(\s*)<strong>", r"\1", h)
        h = re.sub(r"</em>(\s*)<em>", r"\1", h)
        return text, linkify_coords(h), bold, italic, total

    def _soft_hyphens(self, t: str) -> str:
        """A soft hyphen inside a line is a real one some PDF tools wrote as
        U+00AD ("Offroad\u00adGuide", "On\u00ad und"): before a capital, a space
        or punctuation it is a hyphen; between small letters it is one unless
        the book writes the joined word elsewhere. One at the line's end
        stays for _line_joint."""
        def fix(m):
            a, b = m.group(1), m.group(2)
            if not b or not b[0].isalpha() or b[0].isupper():
                return f"{a}-{b}"
            return f"{a}{b}" if self.vocab[(a + b).lower()] and not self.vocab[f"{a}-{b}".lower()] else f"{a}-{b}"
        return re.sub(r"([^\W\d_]*)\u00ad(?=.)(\S?)", fix, t)

    def _line_joint(self, before: str, after: str) -> str:
        """How a line ending in a hyphen continues: "join" (hyphenation),
        "hyphen" (a real hyphen, no space) or "space" (no hyphen at all)."""
        b = before.rstrip()
        if not (b.endswith("-") or b.endswith(SHY)):
            return "space"
        m1 = re.search(r"([^\W\d_]+)[-­]$", b)
        m2 = re.match(r"\s*([^\W\d_]+)", after)
        if not m1 or not m2:
            return "hyphen" if b.endswith("-") else "join"
        # a word's continuation never starts with a capital: a real hyphen
        if m2.group(1)[0].isupper():
            return "hyphen"
        joined, hyph = (m1.group(1) + m2.group(1)).lower(), f"{m1.group(1)}-{m2.group(1)}".lower()
        if b.endswith(SHY) and not self.vocab[hyph]:
            return "join"
        if self.vocab[joined] and not self.vocab[hyph]:
            return "join"
        if self.vocab[hyph] and not self.vocab[joined]:
            return "hyphen"
        # unknown either way: a capital after the hyphen keeps it ("Nord-Albanien")
        return "hyphen" if m2.group(1)[0].isupper() else "join"

    def _layout_marks(self, page) -> tuple:
        """Filled areas (boxes, sidebars) and tables of a page - marked on
        the blocks inside them; what they mean the mapping decides."""
        area = page.rect.width * page.rect.height
        boxes = []
        try:
            for d in page.get_drawings():
                fill = d.get("fill")
                r = d.get("rect")
                if fill and r and r.width * r.height > 0.015 * area and r.width < 0.98 * page.rect.width \
                        and not all(c > 0.97 for c in fill[:3]):
                    boxes.append((r.x0, r.y0, r.x1, r.y1))
        except Exception:
            pass
        tables = []
        try:
            for t in page.find_tables().tables:
                tables.append(tuple(t.bbox))
        except Exception:
            pass
        return boxes, tables, self._hidden_text(page)

    @staticmethod
    def _hidden_text(page) -> list:
        """Rects of text nobody sees: set invisible, or painted over later
        by an opaque fill (an old template value behind a data box)."""
        hidden = []
        try:
            fills = [(d["seqno"], d["rect"]) for d in page.get_drawings()
                     if d.get("fill") and (d.get("fill_opacity") or 1) >= 0.95 and d.get("rect")]
            for sp in page.get_texttrace():
                x0, y0, x1, y1 = sp["bbox"]
                if sp.get("type") == 3 or sp.get("opacity", 1) == 0:
                    hidden.append((x0, y0, x1, y1))
                    continue
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                if any(seq > sp["seqno"] and r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for seq, r in fills):
                    hidden.append((x0, y0, x1, y1))
        except Exception:
            pass
        return hidden

    def _paragraph_groups(self, pno: int) -> list:
        """The page's text blocks split into paragraphs: PyMuPDF puts several
        paragraphs into one block when only an indented first line (or a
        short last line followed by a new line) separates them."""
        out = []
        for b in self.pages[pno]["blocks"]:
            if b["type"] != 0:
                continue
            rows = []
            for l in b["lines"]:
                text = clean_ws("".join(s["text"] for s in l["spans"]))
                if not text or (pno, text) in self.furniture:
                    continue
                rows.append(([s for s in l["spans"] if s["text"]], l["bbox"]))
            if not rows:
                continue
            left = min(r[1][0] for r in rows)
            right = max(r[1][2] for r in rows)
            size = max((s["size"] for r in rows for s in r[0]), default=self.body)
            groups = [[rows[0]]]
            for k in range(1, len(rows)):
                spans, bbox = rows[k]
                prev_spans, prev_box = rows[k - 1]
                text = "".join(s["text"] for s in spans)
                prev_text = clean_ws("".join(s["text"] for s in prev_spans))
                all_bold = all(_span_bold(x) for x in spans if x["text"].strip())
                prev_bold = all(_span_bold(x) for x in prev_spans if x["text"].strip())
                new = (
                    # an indented first line (1-4 em) that runs to the right
                    # edge - a centred short line or text round an image is none
                    (left + 0.6 * size < bbox[0] < left + 4 * size and bbox[2] >= right - 2 * size and len(rows) > 2)
                    # indented with spaces ("    Die Strecke beginnt …")
                    or re.match(r"^(\s{2,}|\t)\S", text) is not None
                    # the line before ended a sentence well short of the right edge
                    or (prev_box[2] < right - 3 * size and prev_text.endswith(END_PUNCT)
                        and bool(re.match(r"\s*[A-ZÄÖÜ0-9„\"(]", text)))
                    # a heading line, or the line after one
                    or all_bold != prev_bold
                    # a list item
                    or text.lstrip().startswith(BULLETS)
                )
                if new:
                    groups.append([])
                groups[-1].append((spans, bbox))
            for g in groups:
                x0 = min(r[1][0] for r in g)
                y0 = min(r[1][1] for r in g)
                x1 = max(r[1][2] for r in g)
                y1 = max(r[1][3] for r in g)
                out.append({"lines": [r[0] for r in g], "bbox": (x0, y0, x1, y1)})
        return out

    @staticmethod
    def _merge_bullets(rows: list) -> list:
        """A bullet set as its own text ("•" left of the line) joins the text
        right of it, so the item stays a list item."""
        out, used = [], set()
        for i, r in enumerate(rows):
            if i in used:
                continue
            if r["text"].strip() in BULLETS:
                y = r["bbox"][1]
                nxt = min((j for j, q in enumerate(rows) if j not in used and j != i and q["bbox"][0] > r["bbox"][0]
                           and abs(q["bbox"][1] - y) < q["size"] and q["text"].strip() not in BULLETS),
                          key=lambda j: rows[j]["bbox"][0] - r["bbox"][2], default=None)
                if nxt is not None:
                    q = dict(rows[nxt])
                    q["text"] = f"{r['text'].strip()} {q['text']}"
                    q["html"] = f"{r['text'].strip()} {q['html']}"
                    q["marks"] = [m for m in q["marks"] if m != "tiny"]
                    rows[nxt] = q
                    continue
            out.append(i)
        return [rows[i] for i in out]

    def _xy_order(self, rows: list, strict: bool = True) -> list:
        """Reading order by recursive XY cuts: a region splits into columns
        at a vertical gap when the columns start together at its top (else a
        box spanning both columns would be read column by column), otherwise
        at its widest horizontal gap; left to right, top to bottom."""
        if len(rows) <= 1:
            return rows
        top = min(r["bbox"][1] for r in rows)
        line = 2 * self.body

        def v_gaps():
            spans = sorted((r["bbox"][0], r["bbox"][2]) for r in rows)
            gaps, reach = [], spans[0][1]
            for x0, x1 in spans[1:]:
                if x0 - reach >= 6:
                    gaps.append((reach + x0) / 2)
                reach = max(reach, x1)
            return gaps

        def h_gaps():
            spans = sorted((r["bbox"][1], r["bbox"][3]) for r in rows)
            gaps, reach = [], spans[0][1]
            for y0, y1 in spans[1:]:
                if y0 - reach >= 3:
                    gaps.append((y0 - reach, (reach + y0) / 2))
                reach = max(reach, y1)
            return gaps

        def split_v(xs):
            cols = [[] for _ in range(len(xs) + 1)]
            for r in rows:
                cols[sum(1 for x in xs if r["bbox"][0] > x)].append(r)
            return [c for c in cols if c]

        xs = v_gaps()
        if xs:
            cols = split_v(xs)
            # non-strict (--columns 2): columns even when they start apart
            if not strict or all(min(r["bbox"][1] for r in c) <= top + line for c in cols):
                return [r for c in cols for r in self._xy_order(c, strict)]
        hs = h_gaps()
        if hs:
            cut = max(hs)[1]
            upper = [r for r in rows if r["bbox"][3] <= cut]
            lower = [r for r in rows if r["bbox"][3] > cut]
            if upper and lower:
                return self._xy_order(upper, strict) + self._xy_order(lower, strict)
        if xs:
            return [r for c in split_v(xs) for r in self._xy_order(c, strict)]
        return sorted(rows, key=lambda r: (r["bbox"][1], r["bbox"][0]))

    def _page_blocks(self, pno: int, images: list) -> list:
        d = self.pages[pno]
        W = d["width"]
        boxes, tables, hidden = self._layout_marks(self.doc[pno])
        out = []
        for b in self._paragraph_groups(pno):
            lines = b["lines"]
            sizes = Counter()
            for spans in lines:
                for s in spans:
                    sizes[round(s["size"] * 2) / 2] += len(s["text"].strip())
            size = sizes.most_common(1)[0][0] if sizes else self.body
            x0, y0, x1, y1 = b["bbox"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            # text on an image (a map or profile label - or a caption printed
            # onto the photo): kept, marked; running text leaves it out
            on_image = any(i["bbox"][0] <= cx <= i["bbox"][2] and i["bbox"][1] <= cy <= i["bbox"][3] for i in images)
            text, h, bold, italic, total = self._join_lines(lines)
            if not text:
                continue
            marks = [m for m, rects in (("box", boxes), ("table", tables))
                     if any(r[0] - 2 <= cx <= r[2] + 2 and r[1] - 2 <= cy <= r[3] + 2 for r in rects)]
            if on_image:
                marks.append("on-image")
                self.labels += 1
            if any(r[0] - 1 <= cx <= r[2] + 1 and r[1] - 1 <= cy <= r[3] + 1 for r in hidden):
                marks.append("hidden")
                self.hidden += 1
            # axis labels, map numbers, icons ("i", "1.200 m")
            if size < self.label_size * self.body or len(re.sub(r"\W", "", text_of(lines))) <= 2:
                marks.append("tiny")
            out.append({"bbox": (x0, y0, x1, y1), "size": size, "text": text, "html": h, "marks": marks, "page": pno + 1,
                        "bold": total > 0 and bold >= 0.95 * total, "italic": total > 0 and italic >= 0.95 * total,
                        "font": Counter(s["font"] for spans in lines for s in spans).most_common(1)[0][0],
                        "col": 0 if x1 <= 0.55 * W else (1 if x0 >= 0.45 * W else -1)})
        out = self._merge_bullets(out)
        if self.columns == "1":
            return sorted(out, key=lambda r: (r["bbox"][1], r["bbox"][0]))
        return self._xy_order(out, strict=self.columns != "2")

    def _continues(self, prev: dict, cur: dict) -> bool:
        """A paragraph split by a page break, a column or an image."""
        near = (cur["page"] != prev["page"] or cur["bbox"][1] < prev["bbox"][1]
                or cur["bbox"][1] - prev["bbox"][3] < 1.6 * cur["size"])
        return (near and not prev["bold"] and not cur["bold"] and abs(prev["size"] - cur["size"]) < 0.6
                and prev["marks"] == cur["marks"] and not set(cur["marks"]) & {"on-image", "tiny", "hidden"}
                and not prev["text"].rstrip().endswith(END_PUNCT) and bool(LOWER_START.match(cur["text"]))
                and not cur["text"].startswith(BULLETS))

    def chapters(self):
        toc = [(lvl, title, page) for lvl, title, page in self.doc.get_toc() if page >= 1]
        level = 1 if sum(1 for t in toc if t[0] == 1) >= 3 else 2
        starts = [(title, page - 1) for lvl, title, page in toc if lvl <= level]
        if starts:
            if starts[0][1] > 0:
                starts.insert(0, (None, 0))
            bounds = [(t, s, (starts[i + 1][1] if i + 1 < len(starts) else len(self.pages)))
                      for i, (t, s) in enumerate(starts)]
            chapters = [PdfChapter(i, t, list(range(s, max(e, s + 1)))) for i, (t, s, e) in enumerate(bounds)]
        else:
            chapters = [PdfChapter(i, None, [i]) for i in range(len(self.pages))]
            self.notes.append("no outline (bookmarks) in the PDF: one chapter per page, c0 = page 1")
        self.xref_pages = Counter()
        for p in self.doc:
            for x in {i[0] for i in p.get_images()}:
                self.xref_pages[x] += 1
        self.labels = self.hidden = 0
        prev_block = None
        for ch in chapters:
            for pno in ch.pages:
                if pno + 1 in self.skip_pages:
                    continue
                page = self.doc[pno]
                images = self._page_images(pno, page)
                rows = self._page_blocks(pno, images)
                first_on_page = len(ch.blocks)
                for r in rows:
                    if prev_block is not None and prev_block["_ch"] is ch and self._continues(prev_block["_row"], r):
                        b = prev_block
                        joint = self._line_joint(b["text"], r["text"])
                        sep = "" if joint in ("join", "hyphen") else " "
                        if joint == "join":
                            b["text"], b["html"] = re.sub(r"[-­]$", "", b["text"]), re.sub(r"[-­]$", "", b["html"])
                        b["boxes"].append([pno + 1, *[round(v, 1) for v in r["bbox"]]])
                        b["marks"] = sorted(set(b["marks"]) | set(r["marks"]))
                        b["text"] = clean_ws(b["text"] + sep + r["text"])
                        b["html"] = clean_ws(b["html"] + sep + r["html"])
                        b["_row"] = r
                        continue
                    kind = "h2" if r["size"] >= 1.3 * self.body and "tiny" not in r["marks"] else "p"
                    rel = r["size"] / self.body
                    blk = {
                        "id": f"{ch.id}.b{len(ch.blocks)}", "kind": kind, "list": None,
                        "text": r["text"], "html": r["html"], "bold": r["bold"], "italic": r["italic"],
                        "cls": r["font"], "size": None if abs(rel - 1) < 0.06 else f"{rel:.2f}×",
                        "page": pno + 1, "marks": r["marks"],
                        "boxes": [[pno + 1, *[round(v, 1) for v in r["bbox"]]]], "_row": r, "_ch": ch,
                    }
                    # images still waiting for a block below them (end of a page)
                    for im in ch.images:
                        if im["before_block"] == "pending":
                            im["before_block"] = blk["id"]
                    ch.blocks.append(blk)
                    prev_block = blk
                # images: before the first block on the page that starts below them
                page_blocks = ch.blocks[first_on_page:]
                for im in images:
                    after = next((b for b in page_blocks if b["_row"]["bbox"][1] >= im["bbox"][1] - 2), None)
                    idx = ch.blocks.index(after) if after else len(ch.blocks)
                    # text lying on it (labels) - and the block below it, a caption
                    ix0, iy0, ix1, iy1 = im["bbox"]
                    on = [b["text"] for b in page_blocks
                          if ix0 <= (b["_row"]["bbox"][0] + b["_row"]["bbox"][2]) / 2 <= ix1
                          and iy0 <= (b["_row"]["bbox"][1] + b["_row"]["bbox"][3]) / 2 <= iy1]
                    caption = [after["text"]] if after and len(after["text"].split()) <= 15 else []
                    ch.images.append({
                        "id": f"{ch.id}.i{len(ch.images)}", "src": im["src"], "alt": "",
                        "width": im["width"], "height": im["height"], "bytes": im["bytes"],
                        "before_block": f"{ch.id}.b{idx}" if idx < len(ch.blocks) else "pending",
                        "in_block": None, "page": pno + 1,
                        "map_hint": map_hint(on + caption, labels=len(on)),
                    })
            # images after the chapter's last block
            for im in ch.images:
                if im["before_block"] == "pending":
                    im["before_block"] = "end"
        for ch in chapters:
            for b in ch.blocks:
                b.pop("_row", None)
                b.pop("_ch", None)
        if self.hidden:
            self.notes.append(f"hidden text: {self.hidden} blocks marked hidden (invisible, or painted over) - "
                              "left out of running text; check them on the page renders")
        if self.labels:
            self.notes.append(f"text on images: {self.labels} blocks marked on-image (map labels, captions printed on photos)"
                              " - left out of running text unless referenced on their own")
        return [c for c in chapters if c.blocks or c.images]
