#!/usr/bin/env python3
"""
Step 4: build the Trackbound ZIP from mapping.json. Every text is copied
from the EPUB block the mapping names - the script never writes book text
itself. Writes

  <out>/<slug>/               the package unpacked (for a look)
  <out>/<slug>.zip            the package to import in the studio
  <out>/<slug>.BUILD_REPORT.md what was left out or looked odd

  python3 build_package.py [--work trackbound-work] [--out trackbound-out]

Then run check_package.py. Format: reference/format/FORMAT.md.
"""
import argparse
import json
import posixpath
import re
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402
from tbcore.source import Source  # noqa: E402
from tbcore.fmt import format_version  # noqa: E402
from tbcore.schema import validate  # noqa: E402
from tbcore.text import clean_ws, coords_in, norm, numbers_in, slugify  # noqa: E402
from html import unescape as html_unescape  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent
GENERATOR = "trackbound-book-import"
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")
STAGE_TYPE = {"route": "SCENIC_TRAIL", "city": "CITY_EXPERIENCE", "area": "NATURE_PARK"}
SECTION = {"front": "FRONT_MATTER", "back": "BACK_MATTER"}
ROLE = {"approach": "APPROACH", "alternative": "ALTERNATIVE", "hike": "HIKE"}
# a bullet at the start, maybe inside opening <strong>/<em> (kept)
LIST_MARK = re.compile(r"^((?:<(?:strong|em)>)*)\s*[*•–-]\s+")


# a figure printed in another unit than the format's (metric key prefix, unit)
UNIT_FACTORS = {
    ("duration", "h"): 1, ("duration", "min"): 1 / 60,
    ("distance", "km"): 1, ("distance", "mi"): 1.609344,
    ("elevation", "m"): 1, ("elevation", "ft"): 0.3048,
}

# units that tell which figure a fact repeats (metric key prefix -> unit)
METRIC_UNITS = {
    "distance": r"km|mi|kilomet\w*|miles?",
    "duration": r"h|std\.?|stunden?|hours?|hrs?|min\.?|minuten?|minutes?",
    "elevation": r"m|hm|meter|metres?|ft",
}


class MappingError(Exception):
    pass


def facts_html(facts: list) -> str:
    """Facts as the book wrote them, for an entry without a track."""
    import html as _h
    return "<ul>" + "".join(f"<li><strong>{_h.escape(f['label'], quote=False)}:</strong> "
                            f"{_h.escape(f['value'], quote=False)}</li>" for f in facts) + "</ul>"


def data_parts(block: dict) -> list:
    """A tour data line split into "Label: value" parts: at its bold labels
    when it has them (a PDF line break turns " | " into a plain space), else
    at " | "."""
    h = block.get("html") or ""
    labels = [m for m in re.finditer(r"<strong>([^<]{1,60}?)</strong>", h)
              if re.match(r"\s*:", h[m.end():]) or m.group(1).rstrip().endswith(":")]
    if len(labels) >= 2:
        parts = []
        for i, m in enumerate(labels):
            end = labels[i + 1].start() if i + 1 < len(labels) else len(h)
            text = clean_ws(re.sub(r"<[^>]+>", "", h[m.start():end]))
            text = re.sub(r"\s*\|\s*$", "", text)
            parts.append(html_unescape(text))
        return parts
    parts = re.split(r"\s+\|\s+", block["text"])
    if len(parts) == 1:
        # labels one per line, joined into one block: "Bodenfreiheit: 24 cm
        # Kratzgefahr: 2 Länge: 5,8 km" - split before every "Label:"
        parts = [p for p in re.split(r"\s+(?=[A-ZÄÖÜ][\w/().-]{1,30}(?: [\w/().-]{1,20}){0,2}:\s)", block["text"]) if p]
    return parts


class Builder:
    def __init__(self, work: Path):
        self.work = work
        self.bookinfo = json.loads((work / "book.json").read_text(encoding="utf-8"))
        self.blocks, self.order, self.images, self.chapter_blocks = {}, [], {}, {}
        for ch in self.bookinfo["chapters"]:
            data = json.loads((work / "blocks" / f"{ch['id']}.json").read_text(encoding="utf-8"))
            self.chapter_blocks[ch["id"]] = [b["id"] for b in data["blocks"]]
            for b in data["blocks"]:
                self.blocks[b["id"]] = b
                self.order.append(b["id"])
            for img in data["images"]:
                self.images[img["id"]] = img
        self.pos = {bid: i for i, bid in enumerate(self.order)}
        tracks = work / "tracks.json"
        self.tracks = {t["file"]: t for t in json.loads(tracks.read_text(encoding="utf-8"))} if tracks.exists() else {}
        self.report, self.used, self.data, self.partial = [], set(), set(), {}
        self.deduped = 0
        self.source = Source(self.bookinfo, work)

    # -- references --------------------------------------------------------
    def block(self, bid: str) -> dict:
        if bid not in self.blocks:
            raise MappingError(f"unknown block {bid}")
        return self.blocks[bid]

    def range_ids(self, r: str) -> list:
        r = r.removesuffix("+marked")
        m = re.fullmatch(r"(c\d+)(?:\.(b\d+)(?:-(?:(c\d+)\.)?(b\d+))?)?", r)
        if not m:
            raise MappingError(f"bad range {r}")
        ch, b1, ch2, b2 = m.groups()
        if ch not in self.chapter_blocks:
            raise MappingError(f"unknown chapter {ch}")
        if not b1:
            return list(self.chapter_blocks[ch])
        start = self.pos[self.block(f"{ch}.{b1}")["id"]]
        if not b2:
            return [self.order[start]]
        end = self.pos[self.block(f"{ch2 or ch}.{b2}")["id"]]
        if end < start:
            raise MappingError(f"range {r} runs backwards")
        return self.order[start:end + 1]

    def carry(self, bid: str, *parts):
        """A part of a block went into the package (a name, number, fact):
        the block stays in the running text, the check counts the part."""
        self.partial.setdefault(bid, []).extend(str(p) for p in parts if p is not None)

    def text(self, ref):
        """Book text by reference: a block id (the whole block - it then
        stays out of the running text) or {from, text} (a part of it)."""
        if ref is None:
            return None
        if isinstance(ref, str):
            self.used.add(ref)
            return self.block(ref)["text"]
        b = self.block(ref["from"])
        if norm(ref["text"]) not in norm(b["text"]):
            raise MappingError(f"text not found in {ref['from']}: {ref['text'][:60]!r}")
        self.carry(ref["from"], ref["text"])
        return ref["text"].strip()

    def number(self, n, key: str = ""):
        """The book's figure (as printed, checked against the block), in the
        format's unit: a duration in hours, a distance in km, a height in m -
        "unit" says what the book printed ("min", "mi", "ft")."""
        if not n:
            return None
        b = self.block(n["from"])
        self.carry(n["from"], n["value"])
        if not any(abs(v - n["value"]) < 1e-6 for v in numbers_in(b["text"])):
            raise MappingError(f"number {n['value']} not in {n['from']}: {b['text'][:80]!r}")
        factor = UNIT_FACTORS.get((key.split("_")[0], n.get("unit") or ""))
        if n.get("unit") and factor is None:
            raise MappingError(f"unit {n['unit']} does not fit {key}")
        return round(n["value"] * factor, 3) if factor else n["value"]

    def fact(self, f):
        b = self.block(f["from"])
        for part in (f["label"], f["value"]):
            if norm(part) not in norm(b["text"]):
                raise MappingError(f"fact text not in {f['from']}: {part[:60]!r}")
        self.carry(f["from"], f["label"], f["value"])
        # a line's closing ";" is punctuation of the book's list, not of the value
        return {"label": f["label"].strip(), "value": f["value"].strip().rstrip(";").strip(), "_from": f["from"]}

    def point(self, p, track_file=None):
        if not p:
            return None
        src = p["from"]
        if src in ("track:start", "track:end"):
            st = (self.tracks.get(track_file) or {}).get("stats")
            if not st:
                raise MappingError(f"{src} needs a track")
            lat, lng = st["start"] if src == "track:start" else st["end"]
        else:
            b = self.block(src)
            if not any(abs(a - p["lat"]) < 1e-5 and abs(c - p["lng"]) < 1e-5 for a, c in coords_in(b["text"])):
                raise MappingError(f"coordinates {p['lat']}, {p['lng']} not in {src}")
            self.carry(src, p["lat"], p["lng"])
            lat, lng = p["lat"], p["lng"]
        return {"latitude": lat, "longitude": lng}

    # -- running text ------------------------------------------------------
    def render(self, ranges, exclude=(), headings=True) -> str | None:
        if not ranges:
            return None
        skip = set()
        for r in exclude:
            skip.update(self.range_ids(r))
        # text on images (labels) and tiny text (axis labels, icons) only
        # when a range names that single block
        ids = [bid for r in ranges for bid in self.range_ids(r)
               if re.fullmatch(r"c\d+\.b\d+", r) or r.endswith("+marked") or not set(self.blocks[bid].get("marks") or []) & {"on-image", "tiny", "hidden"}]
        out, items = [], []

        def flush():
            if items:
                out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
                items.clear()

        for bid in ids:
            if bid in skip or bid in self.used or bid in self.data:
                continue
            b = self.blocks[bid]
            self.rendered.add(bid)
            h = b["html"]
            mark = LIST_MARK.match(h)
            if b["kind"] == "li" or mark:
                items.append(LIST_MARK.sub(r"\1", h) if mark else h)
                continue
            flush()
            is_heading = bid in self.force_heading or bid not in self.force_paragraph and (
                b["kind"] in ("h1", "h2", "h3", "h4", "h5", "h6") or (headings and b["bold"] and len(b["text"]) <= 120))
            if is_heading:
                out.append(f"<h3>{re.sub(r'</?strong>', '', h)}</h3>")
            else:
                out.append(f"<p>{h}</p>")
        flush()
        return "".join(out) or None

    # -- images ------------------------------------------------------------
    def pack_image(self, img_id: str, folder: str):
        if img_id in ("epub:cover", "book:cover"):
            src = self.bookinfo.get("cover")
            if not src:
                raise MappingError("the book has no cover image")
        else:
            if img_id not in self.images:
                raise MappingError(f"unknown image {img_id}")
            src = self.images[img_id]["src"]
        ext = posixpath.splitext(src)[1].lower()
        if ext not in IMAGE_TYPES:
            self.report.append(f"Bild {src} ausgelassen: Format {ext} wird nicht importiert (nur JPG, PNG, WebP).")
            return None
        name = posixpath.basename(src)
        stem, e = posixpath.splitext(name)
        path, i = f"images/{folder}/{name}" if folder else f"images/{name}", 2
        while path in self.files and self.files[path] != src:
            name = f"{stem}_{i}{e}"
            path, i = f"images/{folder}/{name}" if folder else f"images/{name}", i + 1
        self.files[path] = src
        return path

    def image(self, im: dict, folder: str) -> dict | None:
        path = self.pack_image(im["image"], folder)
        if not path:
            return None
        caption = self.text(im.get("caption"))
        credit = im.get("credit")
        if im.get("credit_from"):
            if norm(credit or "") not in norm(self.block(im["credit_from"])["text"]):
                raise MappingError(f"credit not in {im['credit_from']}")
            self.carry(im["credit_from"], credit)
        self.used_images.add(im["image"])
        self.image_credits[im["image"]] = credit or ""
        return {"url": path, "filename": path.split("/")[-1], "caption": caption,
                **({"author_credit": credit} if credit else {})}

    TEXT_KEYS = {"title", "subtitle", "summary", "vehicle_text", "surface", "name", "caption", "description"}
    RANGE_KEYS = {"body", "tips", "notice", "text", "exclude", "imprint", "range"}

    def premark(self, node, key=None):
        """Before any text is rendered: a whole block used as a short text
        (title, subtitle, caption …) and the tour data lines stay out of
        the running texts. A part of a block ({from, text}, a number, a
        fact) does not - the block's other words would be lost."""
        if isinstance(node, dict):
            for k, v in node.items():
                if k in self.RANGE_KEYS:
                    continue
                if k in self.TEXT_KEYS and isinstance(v, str) and re.fullmatch(r"c\d+\.b\d+", v):
                    self.used.add(v)
                    if len(self.block(v)["text"]) > 160:
                        self.report.append(f"{v} ist ein ganzer Absatz, als „{k}“ verwendet - fehlt im Fließtext.")
                elif k == "data" and isinstance(v, dict):
                    for r in v.get("lines", []):
                        self.data.update(self.range_ids(r))
                else:
                    self.premark(v, k)
        elif isinstance(node, list):
            for v in node:
                self.premark(v, key)

    def data_facts(self, d: dict | None) -> list:
        """Tour data lines ("Label: value | Label: value") as facts, in book
        order. A part without a label continues the value before it; labels
        in skip_labels are left out (the mapping gives them as metrics,
        start/end, vehicle or surface)."""
        if not d:
            return []
        skip = [norm(x) for x in d.get("skip_labels", [])]
        facts = []
        for r in d.get("lines", []):
            for bid in self.range_ids(r):
                prev = None
                for part in data_parts(self.blocks[bid]):
                    m = re.match(r"^([^:]{1,60}?)\s*:\s*(.+)$", part)
                    if m:
                        label, value = m.group(1).strip(), m.group(2).strip().rstrip(";").strip()
                        prev = (None if any(norm(label).startswith(x) for x in skip)
                                else {"label": label, "value": value, "_from": bid})
                        if prev:
                            facts.append(prev)
                    elif prev:
                        prev["value"] += " | " + part.strip().rstrip(";").strip()
                    elif part.strip():
                        self.report.append(f"{bid}: Tourdaten ohne Bezeichnung nicht übernommen: „{part.strip()[:60]}“")
        return [f for f in facts if f["value"]]

    # -- the package -------------------------------------------------------
    def pois(self, e: dict, entry_id: str) -> list:
        out = []
        for i, p in enumerate(e.get("pois", []), 1):
            if p.get("waypoint"):
                f, _, idx = p["waypoint"].partition("#")
                t = self.tracks.get(f)
                if not t or not idx.isdigit() or int(idx) >= len(t["waypoints"]):
                    raise MappingError(f"unknown waypoint {p['waypoint']}")
                w = t["waypoints"][int(idx)]
                self.assigned.add(f)
                name, lat, lng = (w.get("name") or "").strip()[:70], w["lat"], w["lng"]
                desc = self.text(p.get("description"))
            else:
                name = self.text(p.get("name"))
                self.book_poi_names.append(name)
                c = self.point({"lat": p["lat"], "lng": p["lng"], "from": p["from"]})
                lat, lng = c["latitude"], c["longitude"]
                desc = self.text(p.get("description"))
            if not name:
                raise MappingError(f"point without a name in {entry_id}")
            out.append({"id": f"{entry_id}_p{i}", **({"number": p["number"]} if p.get("number") else {}),
                        "name": name, "category": p["category"], **({"description": desc} if desc else {}),
                        "coordinates": {"latitude": lat, "longitude": lng}})
        return out

    @staticmethod
    def claims(holder: dict) -> list:
        """(block, value) of everything an entry or track already shows as a
        figure, start/end or vehicle/surface text - a fact repeating it from
        the same block is left out (the reader showed it twice)."""
        out = []
        for key, n in (holder.get("metrics") or {}).items():
            out.append((n["from"], (key, n["value"])))
        for k in ("start", "end"):
            p = holder.get(k)
            if p and p["from"] not in ("track:start", "track:end"):
                out.append((p["from"], (p["lat"], p["lng"])))
        for k in ("vehicle_text", "surface"):
            r = holder.get(k)
            if isinstance(r, dict):
                out.append((r["from"], r["text"]))
            elif isinstance(r, str):
                out.append((r, None))
        return out

    def dedupe(self, facts: list, claims: list) -> list:
        out = []
        for f in facts:
            src = f.pop("_from", None)
            text = f"{f['label']}: {f['value']}"
            dup = False
            for bid, v in claims:
                if bid != src:
                    continue
                if v is None:
                    dup = True
                elif isinstance(v, tuple) and isinstance(v[0], str):
                    # a figure: only with its unit ("Dauer: 1 h" is the
                    # duration, "Orientierung: 1" is not) and when the value
                    # says nothing else ("88 km; 100 km bis …" stays)
                    key, num = v
                    unit = METRIC_UNITS.get(key.split("_")[0], r"\S+")
                    hits = re.findall(r"(\d+(?:[.,]\d+)*)\s*(" + unit + r")", f["value"], re.I)
                    nums = numbers_in(f["value"])
                    words = re.findall(r"[^\W\d_]{3,}", re.sub(r"(?i)\b(" + unit + r")\b", "", f["value"]))
                    claimed = [c[1] for b2, c in claims if b2 == src and isinstance(c, tuple) and isinstance(c[0], str)]
                    dup = (bool(hits) and any(abs(numbers_in(h[0])[0] - num) < 1e-6 for h in hits if numbers_in(h[0]))
                           and all(any(abs(n - c) < 1e-6 for c in claimed) for n in nums) and len(words) <= 2)
                elif isinstance(v, tuple):
                    # start/end: the reader shows the position, OSM names it
                    dup = any(abs(a - v[0]) < 1e-5 and abs(b - v[1]) < 1e-5 for a, b in coords_in(text))
                elif isinstance(v, str):
                    dup = norm(v) in norm(f["value"]) and len(f["value"]) <= 1.3 * len(v) + 3
                if dup:
                    break
            if dup:
                self.deduped += 1
            else:
                out.append(f)
        return out

    def metrics(self, m: dict | None) -> dict:
        return {k: self.number(v, k) for k, v in (m or {}).items()}

    def track(self, t: dict, entry: dict) -> dict:
        f = t["file"]
        if f not in self.tracks or not self.tracks[f].get("stats"):
            raise MappingError(f"unknown track file {f} (see tracks.md)")
        self.files[f"gpx/{f}"] = ("track", f)
        self.assigned.add(f)
        out = {"filename": f, "relative_path": f"gpx/{f}"}
        name = self.text(t.get("name")) if t.get("name") else None
        if name:
            out["variant_name"] = name
        out["track_title"] = name or t.get("title") or self.tracks[f].get("name") or posixpath.splitext(f)[0]
        out["is_primary"] = t["role"] == "main"
        if t["role"] in ROLE:
            out["role"] = ROLE[t["role"]]
        if t.get("text"):
            out["story_text"] = self.render(t["text"], entry.get("exclude", []), self.headings)
        if t.get("vehicle_text"):
            out["vehicle_category_text"] = self.text(t["vehicle_text"])
        if t.get("metrics"):
            out["metrics"] = self.metrics(t["metrics"])
        facts = self.dedupe(self.data_facts(t.get("data")) + [self.fact(x) for x in t.get("facts", [])],
                            self.claims(t) + (self.claims(entry) if t["role"] == "main" else []))
        if facts:
            out["facts"] = facts
        return out

    def build(self, mapping: dict, out_root: Path) -> Path:
        errs = validate(mapping, json.loads((SKILL / "reference" / "mapping.schema.json").read_text(encoding="utf-8")))
        if errs:
            raise MappingError("mapping.json:\n  " + "\n  ".join(errs[:30]))
        bk = mapping["book"]
        self.headings = bk.get("bold_blocks_are_headings", True)
        self.force_heading = set(bk.get("headings", []))
        self.force_paragraph = set(bk.get("not_headings", []))
        self.premark(mapping)
        self.files, self.rendered, self.assigned = {}, set(), set()
        self.used_images, self.book_poi_names, self.image_credits = set(), [], {}
        ids = [e["id"] for e in mapping["entries"]]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise MappingError(f"entry ids twice: {sorted(dup)}")

        # first every short text that marks blocks as used, then the running texts
        entries = []
        for e in mapping["entries"]:
            # the number dropped from a title lives on as the display number
            if isinstance(e.get("title"), dict) and e.get("display_number"):
                self.carry(e["title"]["from"], e["display_number"])
            entries.append({
                "e": e, "title": self.text(e["title"]), "subtitle": self.text(e.get("subtitle")),
                "summary": self.text(e.get("summary")), "vehicle": self.text(e.get("vehicle_text")),
                "surface": self.text(e.get("surface")), "metrics": self.metrics(e.get("metrics")),
                "facts": self.dedupe(self.data_facts(e.get("data")) + [self.fact(f) for f in e.get("facts", [])],
                                     self.claims(e) + [c for t in e.get("tracks", []) if t["role"] == "main"
                                                       for c in self.claims(t)]),
            })
        title = self.text(bk["title"])
        subtitle = self.text(bk.get("subtitle"))

        stages, topics = [], []
        for order, x in enumerate(entries, 1):
            e = x["e"]
            folder = "topics" if e["kind"] == "topic" else "stages"
            header = self.image(e["header_image"], folder) if e.get("header_image") else None
            gallery = [g for g in (self.image(im, folder) for im in e.get("images", [])) if g]
            common = {
                "id": e["id"], "book_order": order, "title": x["title"],
                **({"subtitle": x["subtitle"]} if x["subtitle"] else {}),
                **({"summary": x["summary"]} if x["summary"] else {}),
                **({"author_tips": self.render(e["tips"], e.get("exclude", []), self.headings)} if e.get("tips") else {}),
                **({"author_notice": self.render(e["notice"], e.get("exclude", []), self.headings)} if e.get("notice") else {}),
                **({"header_image_url": header["url"], "header_image_caption": header["caption"] or x["title"]} if header else {}),
                **({"header_image_credit": header["author_credit"]} if header and header.get("author_credit") else {}),
                **({"header_image_alt_text": header["alt_text"]} if header and header.get("alt_text") else {}),
            }
            pois = self.pois(e, e["id"])
            if e["kind"] == "topic":
                topics.append({
                    **common, **({"section": SECTION[e["section"]]} if e.get("section") in SECTION else {}),
                    "content_markdown": self.render(e.get("body"), e.get("exclude", []), self.headings) or "",
                    "images": gallery, **({"pois": pois} if pois else {}),
                })
                continue
            tracks = [self.track(t, e) for t in e.get("tracks", [])]
            main_file = next((t["file"] for t in e.get("tracks", []) if t["role"] == "main"), None)
            stages.append({
                **common, "stage_number": len(stages) + 1,
                **({"display_number": e["display_number"]} if e.get("display_number") else {}),
                "type": STAGE_TYPE[e["kind"]],
                "story_text": self.render(e.get("body"), e.get("exclude", []), self.headings) or "",
                **({"vehicle_category_text": x["vehicle"]} if x["vehicle"] else {}),
                "metrics": {**x["metrics"], **({"surface_description": x["surface"]} if x["surface"] else {})},
                "gps": {"start_point": self.point(e.get("start"), main_file), "end_point": self.point(e.get("end"), main_file),
                        "gpx_files": tracks},
                "pois": pois, "gallery": gallery,
            })
            if x["facts"]:
                # entry-level facts belong to the main track (the format keeps facts per track)
                main = next((t for t in tracks if t["is_primary"]), None)
                if main:
                    main["facts"] = x["facts"] + main.get("facts", [])
                else:
                    # facts belong to a track; without one they open the text
                    stages[-1]["story_text"] = facts_html(x["facts"]) + stages[-1]["story_text"]
            if e["kind"] == "route" and not tracks:
                self.report.append(f"{e['id']} „{x['title']}“: Route ohne Track.")

        sample = bk.get("sample_entries", [])
        missing = [s for s in sample if s not in ids]
        if missing:
            raise MappingError(f"sample_entries not among the entries: {missing}")
        cover = self.pack_image(bk["cover"], "") if bk.get("cover") else None
        if bk.get("cover"):
            self.used_images.add(bk["cover"])
            self.image_credits.setdefault(bk["cover"], "")
        catalog = self.pack_image(bk["catalog"], "") if bk.get("catalog") else None
        if bk.get("catalog"):
            self.used_images.add(bk["catalog"])
        # blocks whose content is in typed book values (edition, ISBN, publisher …)
        self.used.update(bk.get("metadata_blocks", []))
        gb = {
            "schema_version": "1.0.0", "title": title, **({"subtitle": subtitle} if subtitle else {}),
            **{k: bk[k] for k in ("edition_year", "isbn", "image_copyright", "country", "countries", "language", "route_term") if bk.get(k)},
            **({"book_vehicle_categories": bk["vehicle_categories"]} if bk.get("vehicle_categories") else {}),
            **({"cover_image_url": cover} if cover else {}),
            **({"catalog_image_url": catalog} if catalog else {}),
            "author": {k: v for k, v in (("name", bk.get("author")), ("publisher", bk.get("publisher")), ("website", bk.get("website"))) if v},
            **({"pricing": {k: v for k, v in (("price_eur", bk.get("price_eur")), ("free", bk.get("free"))) if v}}
               if bk.get("price_eur") or bk.get("free") else {}),
            **({"editorial": {"imprint": self.render(bk["imprint"], (), self.headings)}} if bk.get("imprint") else {}),
            **({"sample_stage_ids": sample} if sample else {}),
            "stages": stages, "special_topics": topics,
        }
        if self.deduped:
            self.report.append(f"{self.deduped} Angaben weggelassen, weil Kennzahlen, Start/Ziel oder Fahrzeug-/Belagstext "
                               f"sie schon zeigen.")
        # track files (also point-only files) nobody uses and nobody skipped
        self.unused_tracks = sorted(set(self.tracks) - self.assigned - {u["file"] for u in mapping.get("unused_tracks", [])})
        return self.write(gb, mapping, out_root)

    def write(self, gb: dict, mapping: dict, out_root: Path) -> Path:
        slug = slugify(gb["title"])
        pkg = out_root / slug
        if pkg.exists():
            shutil.rmtree(pkg)
        (pkg / "META-INF").mkdir(parents=True)
        (pkg / "META-INF" / "trackbound.json").write_text(json.dumps({
            "format": "trackbound-guidebook", "version": format_version(), "generator": GENERATOR,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }, indent=2) + "\n", encoding="utf-8")
        (pkg / "guidebook.json").write_text(json.dumps(gb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for path, src in self.files.items():
            dest = pkg / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(src, tuple):
                shutil.copyfile(self.work / "gpx" / src[1], dest)
            else:
                dest.write_bytes(self.source.read(src))
        skipped = ([f"- {s['range']}: {s['reason']}" for s in mapping.get("skip", [])]
                   + [f"- Bild {s['image']}: {s['reason']}" for s in mapping.get("skip_images", [])]
                   + [f"- Track {s['file']}: {s['reason']}" for s in mapping.get("unused_tracks", [])])
        # next to the ZIP, not in it: the notes are for the author, not the studio
        (out_root / f"{slug}.BUILD_REPORT.md").write_text(
            "# Build-Bericht\n\n" + ("\n".join(f"- {r}" for r in self.report) or "- keine Auffälligkeiten") + "\n\n"
            + ("## Bewusst ausgelassen\n\n" + "\n".join(skipped) + "\n" if skipped else ""), encoding="utf-8")
        zpath = out_root / f"{slug}.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(pkg.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(pkg).as_posix())
        (self.work / "build.json").write_text(json.dumps({
            "zip": str(zpath.resolve()), "package": str(pkg.resolve()), "rendered": sorted(self.rendered),
            "used": sorted(self.used), "data": sorted(self.data), "partial": self.partial,
            "used_images": sorted(self.used_images), "book_poi_names": self.book_poi_names,
            "unused_tracks": self.unused_tracks, "image_credits": self.image_credits, "report": self.report,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        return zpath


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="trackbound-work")
    ap.add_argument("--out", default="trackbound-out")
    a = ap.parse_args()
    require_consent(a.work)
    work = Path(a.work)
    mapping = json.loads((work / "mapping.json").read_text(encoding="utf-8"))
    try:
        b = Builder(work)
        z = b.build(mapping, Path(a.out))
    except MappingError as e:
        sys.exit(f"mapping.json: {e}")
    print(f"{z} ({z.stat().st_size / 1e6:.1f} MB)")
    for r in b.report:
        print(" -", r)


if __name__ == "__main__":
    main()
