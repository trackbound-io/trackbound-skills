#!/usr/bin/env python3
"""
Step 5: check the package before the author imports it.

Errors (exit code 1) - fix mapping.json and build again:
  - META-INF/trackbound.json or guidebook.json don't match the format schema
  - a referenced image or GPX file is missing in the ZIP
  - a text that is not in the book (the package may only carry the author's
    own words)
Warnings - look at them, fix or explain to the author:
  - routes without a track, entries without text, tracks nobody uses
  - book text that ended up nowhere (neither in the package nor in "skip")

  python3 check_package.py [ZIP] [--work trackbound-work]
"""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.fmt import format_version, schema  # noqa: E402
from tbcore.schema import validate  # noqa: E402
from tbcore.text import norm, strip_tags  # noqa: E402

WORD = re.compile(r"\w+")
PARA = re.compile(r"<(p|h\d|li)>(.*?)</\1>", re.S)


def paragraphs(html_text: str) -> list:
    found = [m.group(2) for m in PARA.finditer(html_text or "")]
    return found or ([html_text] if html_text else [])


def texts(gb: dict):
    """(where, text) for every piece of book text in guidebook.json."""
    yield "title", gb.get("title")
    yield "subtitle", gb.get("subtitle")
    for p in paragraphs((gb.get("editorial") or {}).get("imprint")):
        yield "editorial.imprint", p
    for kind in ("stages", "special_topics"):
        for e in gb.get(kind, []):
            w = f"{kind}[{e.get('id')}]"
            for k in ("title", "subtitle", "summary", "header_image_caption", "vehicle_category_text"):
                yield f"{w}.{k}", e.get(k)
            yield f"{w}.metrics.surface_description", (e.get("metrics") or {}).get("surface_description")
            for k in ("story_text", "content_markdown", "author_tips", "author_notice"):
                for p in paragraphs(e.get(k)):
                    yield f"{w}.{k}", p
            for im in e.get("gallery", []) + e.get("images", []):
                yield f"{w}.image caption", im.get("caption")
            for poi in e.get("pois", []):
                yield f"{w}.poi description", poi.get("description")
            for t in (e.get("gps") or {}).get("gpx_files", []):
                yield f"{w}.{t['filename']}.variant_name", t.get("variant_name")
                yield f"{w}.{t['filename']}.vehicle_category_text", t.get("vehicle_category_text")
                for p in paragraphs(t.get("story_text")):
                    yield f"{w}.{t['filename']}.story_text", p
                for f in t.get("facts", []):
                    yield f"{w}.{t['filename']}.fact", f.get("label")
                    yield f"{w}.{t['filename']}.fact", f.get("value")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", nargs="?")
    ap.add_argument("--work", default="trackbound-work")
    a = ap.parse_args()
    work = Path(a.work)
    build = json.loads((work / "build.json").read_text(encoding="utf-8")) if (work / "build.json").exists() else {}
    zpath = Path(a.zip or build.get("zip", ""))
    if not zpath.is_file():
        sys.exit("No package - run build_package.py first or name the ZIP.")
    z = zipfile.ZipFile(zpath)
    names = set(z.namelist())
    errors, warnings = [], []

    # 1. format
    if "META-INF/trackbound.json" not in names:
        errors.append("META-INF/trackbound.json fehlt")
    else:
        meta = json.loads(z.read("META-INF/trackbound.json"))
        errors += [f"META-INF: {e}" for e in validate(meta, schema("meta-inf"))]
        if meta.get("version") != format_version():
            warnings.append(f"META-INF version {meta.get('version')} ≠ format {format_version()}")
    gb = json.loads(z.read("guidebook.json"))
    errors += [f"guidebook.json: {e}" for e in validate(gb, schema("guidebook"))]

    # 2. files
    refs = set()
    for kind in ("stages", "special_topics"):
        for e in gb.get(kind, []):
            refs.update(x for x in [e.get("header_image_url")] if x)
            refs.update(im["url"] for im in e.get("gallery", []) + e.get("images", []))
            for t in (e.get("gps") or {}).get("gpx_files", []):
                refs.add(t.get("relative_path") or f"gpx/{t['filename']}")
    for k in ("cover_image_url", "catalog_image_url"):
        if gb.get(k):
            refs.add(gb[k])
    for r in sorted(refs - names):
        errors.append(f"Datei fehlt im ZIP: {r}")
    for n in sorted(names):
        if n.startswith("gpx/") and n not in refs:
            warnings.append(f"GPX im ZIP, aber keinem Eintrag zugeordnet: {n}")
        info = z.getinfo(n)
        if n.startswith("images/") and info.file_size > 15 * 1024 * 1024:
            errors.append(f"Bild über 15 MB (Trackbound lehnt es ab): {n}")

    # 3. only the author's words
    blocks_text = []
    chapters = []
    if (work / "book.json").exists():
        chapters = json.loads((work / "book.json").read_text(encoding="utf-8"))["chapters"]
        for ch in chapters:
            data = json.loads((work / "blocks" / f"{ch['id']}.json").read_text(encoding="utf-8"))
            blocks_text += [b["text"] for b in data["blocks"]]
    source = norm("\n".join(blocks_text))
    if source:
        found = list(texts(gb)) + [("Punktname", n) for n in build.get("book_poi_names", [])]
        bad = [(w, t) for w, t in found if t and norm(strip_tags(t)) and norm(strip_tags(t)) not in source]
        for w, t in bad[:40]:
            errors.append(f"Text nicht im Buch ({w}): {strip_tags(t)[:80]!r}")
        if len(bad) > 40:
            errors.append(f"… und {len(bad) - 40} weitere Texte nicht im Buch")
    else:
        warnings.append("Kein Inventar im Arbeitsordner - Textprüfung übersprungen (--work angeben).")

    # 4. structure
    for st in gb.get("stages", []):
        files = (st.get("gps") or {}).get("gpx_files", [])
        if st.get("type") == "SCENIC_TRAIL" and not files:
            warnings.append(f"Route ohne Track: {st['id']} „{st.get('title')}“")
        if files and not any(t.get("is_primary") for t in files):
            warnings.append(f"Keine Hauptroute markiert: {st['id']}")
        if not st.get("story_text"):
            warnings.append(f"Eintrag ohne Text: {st['id']} „{st.get('title')}“")
    for t in gb.get("special_topics", []):
        if not t.get("content_markdown"):
            warnings.append(f"Thema ohne Text: {t['id']} „{t.get('title')}“")
    ids = [e["id"] for k in ("stages", "special_topics") for e in gb.get(k, [])]
    for s in gb.get("sample_stage_ids", []):
        if s not in ids:
            errors.append(f"Leseprobe {s} ist kein Eintrag")

    # 5. book text, images and points that ended up nowhere
    mapping_path = work / "mapping.json"
    if chapters and build and mapping_path.exists():
        mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
        from build_package import Builder  # noqa: E402
        b = Builder(work)
        whole = set(build.get("rendered", [])) | set(build.get("used", [])) | set(build.get("data", []))
        skipped = set()
        for x in mapping.get("skip", []):
            skipped.update(b.range_ids(x["range"]))
        partial = build.get("partial", {})
        total = taken = left_out = auto = 0
        on_image = []
        missing, part_warn = {}, []
        for bid in b.order:
            text = b.blocks[bid]["text"]
            n = len(WORD.findall(text))
            total += n
            if bid in whole:
                taken += n
            elif bid in skipped:
                left_out += n
            elif set(b.blocks[bid].get("marks") or []) & {"on-image", "tiny", "hidden"}:
                auto += n
                if "on-image" in b.blocks[bid]["marks"] and n >= 4:
                    on_image.append(bid)
            elif bid in partial:
                carried = min(n, len(WORD.findall(" ".join(partial[bid]))))
                taken += carried
                if carried < 0.7 * n:
                    part_warn.append(f"{bid} („{text[:50]}“: {carried} von {n} Wörtern)")
            else:
                missing.setdefault(bid.split(".")[0], []).append(bid)
        for ch, bids in missing.items():
            words = sum(len(WORD.findall(b.blocks[x]["text"])) for x in bids)
            warnings.append(f"Nicht übernommen und nicht in „skip“: {ch} – {len(bids)} Blöcke, {words} Wörter "
                            f"({', '.join(bids[:6])}{' …' if len(bids) > 6 else ''})")
        if part_warn:
            warnings.append(f"Nur teilweise übernommen ({len(part_warn)} Blöcke, der Rest fehlt im Paket – als Text, "
                            f"Tourdaten oder „skip“ aufnehmen): " + "; ".join(part_warn[:8]) + (" …" if len(part_warn) > 8 else ""))
        if on_image:
            warnings.append(f"{len(on_image)} Blöcke auf Bildern mit 4+ Wörtern ungenutzt – Bildunterschriften? "
                            "Als caption verwenden oder in „skip“: " + ", ".join(on_image[:12]) + (" …" if len(on_image) > 12 else ""))
        print(f"Text: {100 * taken / max(total, 1):.1f} % übernommen, {100 * left_out / max(total, 1):.1f} % bewusst "
              f"ausgelassen, {100 * auto / max(total, 1):.1f} % Beschriftungen auf Bildern/Kleinsttext, "
              f"{100 * (total - taken - left_out - auto) / max(total, 1):.1f} % fehlen (Wörter des Buchs)")

        used_img = set(build.get("used_images", [])) | {x["image"] for x in mapping.get("skip_images", [])}
        unused = [i for i, img in b.images.items() if i not in used_img
                  and (img.get("width") or 0) >= 200 and (img.get("height") or 0) >= 100]
        if unused:
            warnings.append(f"{len(unused)} Bilder weder verwendet noch in „skip_images“: "
                            + ", ".join(unused[:12]) + (" …" if len(unused) > 12 else ""))

        # map material in the package: only with a source, and the author
        # must hold the rights (publishers' maps, Google, OSM-based maps)
        credits = build.get("image_credits", {})
        maps = [f"{i} ({b.images[i]['map_hint']})" for i in credits
                if i in b.images and b.images[i].get("map_hint") and not credits[i]]
        if maps:
            warnings.append("Bilder sehen nach Kartenmaterial aus und stehen ohne Quelle im Paket – weglassen "
                            "(Trackbound zeichnet Karte und Höhenprofil selbst) oder mit Quelle (credit) aufnehmen, "
                            "wenn der Autor die Rechte hat: " + ", ".join(maps[:10]) + (" …" if len(maps) > 10 else ""))
        if build.get("unused_tracks"):
            ut = build["unused_tracks"]
            warnings.append(f"{len(ut)} Track-Dateien weder zugeordnet noch in „unused_tracks“: "
                            + ", ".join(ut[:8]) + (" …" if len(ut) > 8 else ""))

        # the book's own figures against the GPX - for the author to look at
        stats = {t["file"]: t.get("stats") for t in b.tracks.values()}
        for e in gb.get("stages", []):
            files = (e.get("gps") or {}).get("gpx_files", [])
            main = next((t for t in files if t.get("is_primary")), None)
            gs = stats.get(main["filename"]) if main else None
            km = ((main or {}).get("metrics") or {}).get("distance_total_km") or (e.get("metrics") or {}).get("distance_total_km")
            if gs and km and abs(km - gs["distance_km"]) > max(3, 0.2 * km):
                warnings.append(f"{e['id']}: Länge laut Buch {km:g} km, GPX {gs['distance_km']:g} km – Autor fragen")

    st = gb.get("stages", [])
    print(f"{len(st)} Einträge, {len(gb.get('special_topics', []))} Themen, "
          f"{sum(len((s.get('gps') or {}).get('gpx_files', [])) for s in st)} Tracks, "
          f"{sum(len(s.get('pois', [])) for s in st + gb.get('special_topics', []))} Punkte, "
          f"{sum(1 for n in names if n.startswith('images/'))} Bilder, {zpath.stat().st_size / 1e6:.1f} MB")
    for w in warnings:
        print("WARNUNG:", w)
    for e in errors:
        print("FEHLER:", e)
    print("OK – bereit zum Import." if not errors else f"{len(errors)} Fehler.")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
