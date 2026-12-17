"""
EPUB reading, book-independent: metadata, chapters in reading order with
their table-of-contents titles, and every chapter as a flat list of text
blocks (paragraphs, headings, list items) and images.

Works for semantic EPUBs (<h2>, <p>, <strong>) and for layout exports
such as Kindle Create, where every paragraph is a <div class="…"> and bold
or italic comes from the stylesheet.
"""

import html
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from .text import COORD, clean_ws, coord_values, geo_link, linkify_coords, map_hint

BLOCK_TAGS = {
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "figcaption",
    "dt", "dd", "td", "th", "pre", "caption", "section", "article", "aside", "header",
    "footer", "figure", "ul", "ol", "dl", "table", "tr", "tbody", "thead", "nav", "main", "body",
}
CONTAINERS = {"section", "article", "aside", "header", "footer", "figure", "ul", "ol", "dl",
              "table", "tr", "tbody", "thead", "nav", "main", "body"}
SKIP_TAGS = {"script", "style", "head", "title"}
FONT_OBFUSCATION = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
VOID = {"br", "img", "hr", "meta", "link", "input", "col", "area", "base", "source", "wbr"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag, self.attrs, self.children, self.parent = tag, dict(attrs or {}), [], parent

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def iter(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.iter()


class _Builder(HTMLParser):
    """XHTML/HTML -> Node tree (forgiving: unknown entities, unclosed tags)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        tag = tag.split(":")[-1].lower()
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        tag = tag.split(":")[-1].lower()
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        tag = tag.split(":")[-1].lower()
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def parse_html(data: bytes) -> Node:
    b = _Builder()
    b.feed(data.decode("utf-8", errors="replace"))
    b.close()
    return b.root


# ---------------------------------------------------------------------------
# CSS (only what tells structure: bold, italic, size)
# ---------------------------------------------------------------------------

def css_rules(css_text: str) -> dict:
    """{".cls" | "tag" | "tag.cls": {prop: value}} - simple selectors only."""
    rules = {}
    css_text = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{([^}]*)\}", css_text):
        decls = {}
        for decl in m.group(2).split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                decls[k.strip().lower()] = v.strip().lower()
        for sel in m.group(1).split(","):
            sel = sel.strip()
            if re.fullmatch(r"[a-z0-9]*(\.[\w-]+)?", sel, re.I) and sel:
                rules.setdefault(sel.lower(), {}).update(decls)
    return rules


def _inline_style(node: Node) -> dict:
    out = {}
    for decl in (node.attrs.get("style") or "").split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            out[k.strip().lower()] = v.strip().lower()
    return out


def style_of(node: Node, rules: dict) -> dict:
    st = dict(rules.get(node.tag, {}))
    for cls in (node.attrs.get("class") or "").split():
        st.update(rules.get(f".{cls.lower()}", {}))
        st.update(rules.get(f"{node.tag}.{cls.lower()}", {}))
    st.update(_inline_style(node))
    return st


def _is_bold(node: Node, rules: dict) -> bool:
    if node.tag in ("b", "strong") or node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return True
    w = style_of(node, rules).get("font-weight", "")
    return w in ("bold", "bolder") or (w.isdigit() and int(w) >= 600)


def _is_italic(node: Node, rules: dict) -> bool:
    return node.tag in ("i", "em") or style_of(node, rules).get("font-style") == "italic"


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def image_size(data: bytes):
    """(width, height) of a JPEG, PNG, GIF or WebP, else None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        if data[12:16] == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if data[12:16] == b"VP8 ":
            return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
        if data[12:16] == b"VP8L":
            b = data[21:25]
            return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
            i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


# ---------------------------------------------------------------------------
# The book
# ---------------------------------------------------------------------------

class Book:
    def __init__(self, path):
        self.path = str(path)
        self.zip = zipfile.ZipFile(path)
        names = set(self.zip.namelist())
        if "META-INF/encryption.xml" in names:
            # font obfuscation (IDPF, Adobe) is harmless; any other
            # encryption algorithm means DRM
            enc = self.zip.read("META-INF/encryption.xml").decode("utf-8", "replace")
            algos = re.findall(r"EncryptionMethod[^>]*Algorithm=\"([^\"]+)\"", enc)
            if re.search(r"EncryptedData", enc) and (not algos or any(a not in FONT_OBFUSCATION for a in algos)):
                raise ValueError("The EPUB is DRM-protected - export a DRM-free EPUB from your own source file.")
        container = self.zip.read("META-INF/container.xml").decode("utf-8", "replace")
        self.opf_path = re.search(r'full-path="([^"]+)"', container).group(1)
        self.opf_dir = posixpath.dirname(self.opf_path)
        opf = ET.fromstring(self.zip.read(self.opf_path))
        ns = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}

        def dc(name):
            return [clean_ws(e.text or "") for e in opf.findall(f".//dc:{name}", ns) if (e.text or "").strip()]

        self.meta = {
            "title": (dc("title") or [None])[0],
            "creators": dc("creator"),
            "publisher": (dc("publisher") or [None])[0],
            "language": (dc("language") or [None])[0],
            "date": (dc("date") or [None])[0],
            "identifiers": dc("identifier"),
            "description": (dc("description") or [None])[0],
            "generator": None,
        }
        for m in opf.findall(".//opf:meta", ns):
            if m.get("name") == "generator":
                self.meta["generator"] = m.get("content")
        self.manifest = {}
        for item in opf.findall(".//opf:manifest/opf:item", ns):
            href = posixpath.normpath(posixpath.join(self.opf_dir, unquote(item.get("href"))))
            self.manifest[item.get("id")] = {
                "href": href, "type": item.get("media-type"), "props": (item.get("properties") or "").split(),
            }
        self.spine = [
            self.manifest[i.get("idref")]["href"]
            for i in opf.findall(".//opf:spine/opf:itemref", ns)
            if i.get("idref") in self.manifest and i.get("linear") != "no"
        ]
        cover_id = next((m.get("content") for m in opf.findall(".//opf:meta", ns) if m.get("name") == "cover"), None)
        self.cover = next(
            (v["href"] for v in self.manifest.values() if "cover-image" in v["props"]),
            self.manifest.get(cover_id, {}).get("href") if cover_id else None,
        )
        if self.cover and self.cover not in names:
            self.cover = next((n for n in names if n.endswith("/" + posixpath.basename(self.cover))), None)
        if not self.cover:
            self.cover = next((n for n in names if re.search(r"cover[^/]*\.(jpe?g|png|webp)$", n, re.I)), None)
        self.toc = self._toc()
        self.rules_cache = {}

    def read(self, name: str) -> bytes:
        return self.zip.read(name)

    def _toc(self) -> dict:
        """{chapter file: [toc titles]} from the EPUB 3 nav or the NCX."""
        out = {}
        nav = next((v["href"] for v in self.manifest.values() if "nav" in v["props"]), None)
        if nav:
            root = parse_html(self.read(nav))
            for a in root.iter():
                if a.tag == "a" and a.attrs.get("href"):
                    f = posixpath.normpath(posixpath.join(posixpath.dirname(nav), unquote(a.attrs["href"].split("#")[0])))
                    t = clean_ws(a.text())
                    if t:
                        out.setdefault(f, []).append(t)
            if out:
                return out
        ncx = next((v["href"] for v in self.manifest.values() if v["type"] == "application/x-dtbncx+xml"), None)
        if ncx:
            root = ET.fromstring(self.read(ncx))
            for np in root.iter("{http://www.daisy.org/z3986/2005/ncx/}navPoint"):
                label = np.find(".//{http://www.daisy.org/z3986/2005/ncx/}text")
                src = np.find("{http://www.daisy.org/z3986/2005/ncx/}content")
                if label is not None and src is not None:
                    f = posixpath.normpath(posixpath.join(posixpath.dirname(ncx), unquote(src.get("src").split("#")[0])))
                    out.setdefault(f, []).append(clean_ws(label.text or ""))
        return out

    def _rules(self, doc: Node, href: str) -> dict:
        rules = {}
        for n in doc.iter():
            if n.tag == "link" and "stylesheet" in (n.attrs.get("rel") or "") and n.attrs.get("href"):
                css = posixpath.normpath(posixpath.join(posixpath.dirname(href), unquote(n.attrs["href"])))
                if css not in self.rules_cache:
                    try:
                        self.rules_cache[css] = css_rules(self.read(css).decode("utf-8", "replace"))
                    except KeyError:
                        self.rules_cache[css] = {}
                rules.update(self.rules_cache[css])
            elif n.tag == "style":
                rules.update(css_rules(n.text()))
        return rules

    def chapters(self):
        """Every spine document as a Chapter, in reading order."""
        for idx, href in enumerate(self.spine):
            if not href.lower().endswith((".xhtml", ".html", ".htm", ".xml")):
                continue
            doc = parse_html(self.read(href))
            yield Chapter(self, idx, href, doc, self._rules(doc, href))


class Chapter:
    def __init__(self, book: Book, idx: int, href: str, doc: Node, rules: dict):
        self.book, self.idx, self.href, self.doc, self.rules = book, idx, href, doc, rules
        self.id = f"c{idx}"
        self.toc_titles = book.toc.get(href, [])
        self.blocks, self.images = [], []
        body = next((n for n in doc.iter() if n.tag == "body"), doc)
        self._walk(body)
        # a short block right after an image (its caption) may name a map
        by_id = {b["id"]: b for b in self.blocks}
        for img in self.images:
            nxt = by_id.get(img["before_block"])
            if not img["map_hint"] and nxt and len(nxt["text"].split()) <= 15:
                img["map_hint"] = map_hint([nxt["text"]])
        # an image after the last block stands at the chapter's end
        for img in self.images:
            if img["before_block"] == f"{self.id}.b{len(self.blocks)}":
                img["before_block"] = "end"

    # -- extraction --------------------------------------------------------
    def _has_block_child(self, node: Node) -> bool:
        return any(isinstance(c, Node) and (c.tag in BLOCK_TAGS or self._has_block_child(c))
                   for c in node.children if isinstance(c, Node) and c.tag not in SKIP_TAGS)

    def _walk(self, node: Node, list_id=None):
        for c in node.children:
            if isinstance(c, str):
                if c.strip():
                    self._block_from_parts(node, [c], list_id)
                continue
            if c.tag in SKIP_TAGS:
                continue
            if c.tag in ("img", "image", "svg"):
                self._image(c, None)
                continue
            if c.tag in BLOCK_TAGS and not self._has_block_child(c):
                self._block(c, list_id if c.tag == "li" else None)
            elif c.tag in BLOCK_TAGS:
                self._walk(c, f"{self.id}.l{len(self.blocks)}" if c.tag in ("ul", "ol") else list_id)
            else:
                # inline element directly in a container: its own block
                if clean_ws(c.text()) or any(isinstance(n, Node) and n.tag in ("img", "image") for n in c.iter()):
                    self._block(c, None)

    def _image(self, node: Node, block_id):
        src = node.attrs.get("src") or node.attrs.get("xlink:href") or node.attrs.get("href")
        if node.tag == "svg":
            img = next((n for n in node.iter() if n.tag == "image"), None)
            if not img:
                return
            src = img.attrs.get("xlink:href") or img.attrs.get("href")
        if not src or src.startswith("data:"):
            return
        path = posixpath.normpath(posixpath.join(posixpath.dirname(self.href), unquote(src)))
        try:
            data = self.book.read(path)
        except KeyError:
            return
        size = image_size(data)
        self.images.append({
            "id": f"{self.id}.i{len(self.images)}",
            "src": path,
            "alt": clean_ws(node.attrs.get("alt") or ""),
            "width": size[0] if size else None,
            "height": size[1] if size else None,
            "bytes": len(data),
            "before_block": f"{self.id}.b{len(self.blocks)}",
            "in_block": block_id,
            "map_hint": map_hint([node.attrs.get("alt") or "", posixpath.basename(path)]),
        })

    def _block_from_parts(self, node: Node, parts, list_id):
        text = clean_ws("".join(parts))
        if text:
            self.blocks.append({
                "id": f"{self.id}.b{len(self.blocks)}", "kind": "p", "text": text,
                "html": linkify_coords(html.escape(text, quote=False)), "bold": False, "italic": False,
                "cls": None, "size": None,
            })

    def _block(self, node: Node, list_id):
        bid = f"{self.id}.b{len(self.blocks)}"
        first_image = len(self.images)
        for n in node.iter():
            # an <image> inside an <svg> is read with its svg, not twice
            if n.tag in ("img", "svg") or (n.tag == "image" and getattr(n.parent, "tag", None) != "svg"):
                self._image(n, bid)
        inline, bold_chars, total_chars, italic_chars = self._inline(node)
        text = clean_ws(re.sub(r"<[^>]+>", "", inline))
        text = html.unescape(text)
        if not text:
            # an image-only block: the images stand between blocks
            for img in self.images[first_image:]:
                img["in_block"] = None
            return
        kind = node.tag if re.fullmatch(r"h[1-6]", node.tag) else ("li" if node.tag == "li" else "p")
        st = style_of(node, self.rules)
        self.blocks.append({
            "id": bid,
            "kind": kind,
            "list": list_id,
            "text": text,
            "html": inline,
            "bold": total_chars > 0 and bold_chars >= 0.95 * total_chars,
            "italic": total_chars > 0 and italic_chars >= 0.95 * total_chars,
            "cls": node.attrs.get("class"),
            "size": st.get("font-size"),
        })

    def _inline(self, el: Node):
        """The element's runs as inline HTML (strong/em/a); also counts the
        bold and italic characters to tell a heading from a paragraph."""
        out = []
        counts = [0, 0, 0]  # bold, total, italic

        def walk(node: Node, bold: bool, italic: bool):
            b = bold or _is_bold(node, self.rules)
            i = italic or _is_italic(node, self.rules)
            if node.tag == "a":
                text = clean_ws(node.text())
                href = node.attrs.get("href", "")
                c = COORD.fullmatch(text)
                if c:
                    out.append(geo_link(text, *coord_values(c)))
                elif href.startswith(("http://", "https://")):
                    out.append(f'<a href="{html.escape(href)}">{html.escape(text, quote=False)}</a>')
                else:
                    out.append(html.escape(text, quote=False))
                n = len(text.replace(" ", ""))
                counts[1] += n
                counts[0] += n if b else 0
                counts[2] += n if i else 0
                return
            for c in node.children:
                if isinstance(c, str):
                    t = c.replace("\n", " ")
                    n = len(clean_ws(t).replace(" ", ""))
                    counts[1] += n
                    counts[0] += n if b else 0
                    counts[2] += n if i else 0
                    t = linkify_coords(html.escape(t, quote=False))
                    if b and t.strip():
                        t = f"<strong>{t}</strong>"
                    if i and t.strip():
                        t = f"<em>{t}</em>"
                    out.append(t)
                elif c.tag == "br":
                    out.append(" ")
                elif c.tag not in SKIP_TAGS and c.tag not in ("img", "image", "svg"):
                    walk(c, b, i)

        walk(el, False, False)
        s = clean_ws("".join(out))
        s = re.sub(r"</strong>(\s*)<strong>", r"\1", s)
        s = re.sub(r"</em>(\s*)<em>", r"\1", s)
        s = re.sub(r"<(strong|em)>\s*</\1>", "", s)
        return s, counts[0], counts[1], counts[2]

    # -- summaries ---------------------------------------------------------
    def title(self) -> str:
        if self.toc_titles:
            return self.toc_titles[0]
        h = next((b for b in self.blocks if b["kind"].startswith("h") or b["bold"]), None)
        return h["text"] if h else (self.blocks[0]["text"][:80] if self.blocks else "")

    def words(self) -> int:
        return sum(len(b["text"].split()) for b in self.blocks)
