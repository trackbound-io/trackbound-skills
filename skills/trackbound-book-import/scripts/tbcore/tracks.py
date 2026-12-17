"""
Track files of a book: GPX (1.0/1.1), KML and KMZ, from folders or ZIPs,
nested at any depth. Every track (GPX <trk>/<rte>, KML line) becomes one
item; waypoints / KML points are kept as point lists. Writes each track as
a GPX 1.1 file of its own - the Trackbound import joins all tracks of one
GPX file into a single line, so files with several tracks are split.
"""

import html
import io
import math
import posixpath
import re
import unicodedata
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

from .text import clean_ws, slugify

TRACK_EXT = (".gpx", ".kml", ".kmz")


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el, name):
    return next((c for c in el if _local(c.tag) == name), None)


def _text(el, name):
    c = _child(el, name)
    return clean_ws(c.text or "") if c is not None and c.text else None


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def _parse_gpx(data: bytes, source: str) -> list:
    root = ET.fromstring(data)
    items = []
    file_points = []
    for el in root.iter():
        name = _local(el.tag)
        if name in ("trk", "rte"):
            pts = []
            for p in el.iter():
                if _local(p.tag) in ("trkpt", "rtept"):
                    lat, lon = _float(p.get("lat")), _float(p.get("lon"))
                    if lat is None or lon is None:
                        continue
                    ele = _child(p, "ele")
                    pts.append((lat, lon, _float(ele.text) if ele is not None else None))
            items.append({"source": source, "name": _text(el, "name"), "desc": _text(el, "desc"),
                          "points": pts, "waypoints": []})
        elif name == "wpt":
            lat, lon = _float(el.get("lat")), _float(el.get("lon"))
            if lat is not None and lon is not None:
                file_points.append({"name": _text(el, "name"), "desc": _text(el, "desc"), "lat": lat, "lng": lon})
    return _attach_points(items, file_points, source)


def _coords(text: str) -> list:
    pts = []
    for tup in (text or "").split():
        parts = tup.split(",")
        if len(parts) >= 2:
            lon, lat = _float(parts[0]), _float(parts[1])
            if lat is not None and lon is not None:
                pts.append((lat, lon, _float(parts[2]) if len(parts) > 2 else None))
    return pts


def _parse_kml(data: bytes, source: str) -> list:
    root = ET.fromstring(data)
    items, file_points = [], []

    def walk(el, folder):
        for c in el:
            n = _local(c.tag)
            if n in ("Folder", "Document"):
                walk(c, folder + [_text(c, "name") or ""])
            elif n == "Placemark":
                name, desc = _text(c, "name"), _text(c, "description")
                for g in c.iter():
                    gn = _local(g.tag)
                    if gn == "LineString":
                        items.append({"source": source, "name": name, "desc": desc, "folder": "/".join(f for f in folder if f),
                                      "points": _coords(_text(g, "coordinates") or ""), "waypoints": [], "kml_line": True})
                    elif gn == "Track":  # gx:Track
                        pts = [c[0] for c in (_coords(",".join(w.text.split())) for w in g
                                              if _local(w.tag) == "coord" and w.text) if c]
                        items.append({"source": source, "name": name, "desc": desc, "folder": "/".join(f for f in folder if f),
                                      "points": pts, "waypoints": []})
                    elif gn == "Point":
                        pts = _coords(_text(g, "coordinates") or "")
                        if pts:
                            # the symbol picked in Google My Maps ("#icon-1670-…")
                            icon = re.match(r"#icon-(\d+)", _text(c, "styleUrl") or "")
                            file_points.append({"name": name, "desc": desc, "lat": pts[0][0], "lng": pts[0][1],
                                                "folder": "/".join(f for f in folder if f),
                                                "icon": icon.group(1) if icon else None})

    walk(root, [])
    # a map's points are places of their own, never a line's waypoints
    return _attach_points(items, file_points, source, attach=False)


def _attach_points(items: list, points: list, source: str, attach=True) -> list:
    """Points of a GPX file with exactly one track belong to it; otherwise
    they are a point collection of their own."""
    items = [i for i in items if len(i["points"]) >= 2]
    if points and attach and len(items) == 1:
        items[0]["waypoints"] = points
    elif points:
        items.append({"source": source, "name": None, "desc": None, "points": [], "waypoints": points})
    return items


def _read_any(name: str, data: bytes) -> list:
    low = name.lower()
    if low.endswith(".gpx"):
        return _parse_gpx(data, name)
    if low.endswith(".kml"):
        return _parse_kml(data, name)
    if low.endswith(".kmz"):
        z = zipfile.ZipFile(io.BytesIO(data))
        out = []
        for n in z.namelist():
            if n.lower().endswith(".kml"):
                out += _parse_kml(z.read(n), f"{name}/{n}")
        return out
    return []


def read_tracks(sources) -> list:
    """Every track and point collection in the given files, folders and ZIPs
    (nested ZIPs too), in a stable order."""
    items = []

    def from_zip(z: zipfile.ZipFile, prefix: str):
        for n in sorted(z.namelist()):
            if n.startswith("__MACOSX/") or posixpath.basename(n).startswith("."):
                continue
            low = n.lower()
            if low.endswith(".zip"):
                from_zip(zipfile.ZipFile(io.BytesIO(z.read(n))), f"{prefix}{n}/")
            elif low.endswith(TRACK_EXT):
                items.extend(_safe(f"{prefix}{n}", z.read(n)))

    for src in sources:
        p = Path(src)
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and not f.name.startswith("."):
                    if f.suffix.lower() == ".zip":
                        from_zip(zipfile.ZipFile(f), f"{f.relative_to(p)}/")
                    elif f.suffix.lower() in TRACK_EXT:
                        items.extend(_safe(str(f.relative_to(p)), f.read_bytes()))
        elif p.suffix.lower() == ".zip":
            from_zip(zipfile.ZipFile(p), f"{p.name}/")
        elif p.suffix.lower() in TRACK_EXT:
            items.extend(_safe(p.name, p.read_bytes()))
    return items


def _safe(name, data):
    try:
        return _read_any(name, data)
    except (ET.ParseError, zipfile.BadZipFile, ValueError, IndexError) as e:
        return [{"source": name, "error": f"unreadable: {e}", "points": [], "waypoints": []}]


# ---------------------------------------------------------------------------
# figures and writing
# ---------------------------------------------------------------------------

def stats(points: list) -> dict:
    dist = gain = loss = 0.0
    eles = [p[2] for p in points if p[2] is not None]
    for a, b in zip(points, points[1:]):
        dist += haversine_m(a[0], a[1], b[0], b[1])
        if a[2] is not None and b[2] is not None:
            d = b[2] - a[2]
            gain += max(d, 0)
            loss += max(-d, 0)
    return {
        "points": len(points),
        "distance_km": round(dist / 1000, 1),
        "elevation_min_m": round(min(eles)) if eles else None,
        "elevation_max_m": round(max(eles)) if eles else None,
        "elevation_gain_m": round(gain) if eles else None,
        "elevation_loss_m": round(loss) if eles else None,
        "start": [round(points[0][0], 5), round(points[0][1], 5)] if points else None,
        "end": [round(points[-1][0], 5), round(points[-1][1], 5)] if points else None,
        "round_trip": bool(points) and haversine_m(points[0][0], points[0][1], points[-1][0], points[-1][1]) < 300,
    }


def to_gpx(item: dict) -> str:
    esc = lambda s: html.escape(s or "", quote=True)  # noqa: E731
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="trackbound-book-import" xmlns="http://www.topografix.com/GPX/1/1">']
    for w in item.get("waypoints", []):
        out.append(f'<wpt lat="{w["lat"]}" lon="{w["lng"]}"><name>{esc(w["name"])}</name>'
                   + (f"<desc>{esc(w['desc'])}</desc>" if w.get("desc") else "") + "</wpt>")
    if item["points"]:
        out.append(f"<trk><name>{esc(item.get('name'))}</name><trkseg>")
        for lat, lon, ele in item["points"]:
            out.append(f'<trkpt lat="{lat}" lon="{lon}">' + (f"<ele>{ele}</ele>" if ele is not None else "") + "</trkpt>")
        out.append("</trkseg></trk>")
    out.append("</gpx>")
    return "\n".join(out)


def file_names(items: list) -> list:
    """A unique .gpx file name per item: the source file's name, with the
    track name added where one file held several tracks."""
    per_source = {}
    for it in items:
        per_source.setdefault(it["source"], []).append(it)
    names, used = [], set()
    for it in items:
        # a KMZ is named after itself, not after the doc.kml inside it
        src = re.sub(r"(\.kmz)/[^/]+$", r"\1", it["source"], flags=re.I)
        stem = re.sub(r"\.(gpx|kml|kmz)$", "", unicodedata.normalize("NFC", posixpath.basename(src)), flags=re.I)
        stem = re.sub(r"[^\w .,()+-]", "_", stem).strip() or "track"
        if len(per_source[it["source"]]) > 1:
            part = (slugify(it["name"]) if it.get("name") else "") or ("points" if not it["points"] else "track")
            stem = f"{stem}__{part}"
        name, i = f"{stem}.gpx", 2
        while name.lower() in used:
            name, i = f"{stem}_{i}.gpx", i + 1
        used.add(name.lower())
        names.append(name)
    return names
