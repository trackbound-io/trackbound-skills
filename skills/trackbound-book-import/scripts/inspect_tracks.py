#!/usr/bin/env python3
"""
Step 2: the book's track files. Reads GPX, KML and KMZ from folders and
ZIPs (nested too), writes every track as a GPX file of its own and lists
them with their figures:

  gpx/<name>.gpx   one track (or one point collection) per file
  tracks.md        the overview: file, track name, km, start/end, points
  tracks.json      the same for the later steps

  python3 inspect_tracks.py FOLDER_OR_ZIP [...] [--work trackbound-work]

KML lines are flagged: a line drawn by Google's route planner is Google's
content, not the author's - ask the author before using one as a track.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import require as require_consent  # noqa: E402
from tbcore.tracks import file_names, haversine_m, read_tracks, stats, to_gpx  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="+")
    ap.add_argument("--work", default="trackbound-work")
    a = ap.parse_args()
    require_consent(a.work)

    work = Path(a.work)
    out = work / "gpx"
    out.mkdir(parents=True, exist_ok=True)
    items = read_tracks(a.sources)
    names = file_names(items)
    rows, md = [], ["# Tracks", "", "| file | folder | track name | km | start | end | round trip | points | same as | note |",
                    "|---|---|---|---|---|---|---|---|---|---|"]
    # the same line in two files (a GPX and its KML copy, a track also in a
    # collection file): "same as" always points to the copy to use - a
    # .gpx before a .kml/.kmz, a file of its own before one split from a
    # collection, else the first
    stats_all = [stats(it["points"]) if it.get("points") else None for it in items]

    def same_line(a, b):
        return (a and b and abs(a["distance_km"] - b["distance_km"]) <= max(0.2, 0.01 * a["distance_km"])
                and haversine_m(*a["start"], *b["start"]) < 100 and haversine_m(*a["end"], *b["end"]) < 100)

    def rank(i):
        src = items[i]["source"].lower()
        return (not src.endswith(".gpx"), "__" in names[i], i)

    preferred = {}
    for i, a in enumerate(stats_all):
        group = [j for j, b in enumerate(stats_all) if same_line(a, b)]
        if len(group) > 1:
            best = min(group, key=rank)
            if best != i:
                preferred[i] = names[best]

    for it, name in zip(items, names):
        if it.get("error"):
            md.append(f"| {it['source']} | | | | | | | {it['error']} |")
            continue
        st = stats(it["points"]) if it["points"] else None
        (out / name).write_text(to_gpx(it), encoding="utf-8")
        note = []
        if it.get("kml_line"):
            note.append("KML line – ask the author if it is their own track")
        if not it["points"]:
            note.append("points only")
        if it.get("folder"):
            note.append(f"folder: {it['folder']}")
        rows.append({
            "file": name, "source": it["source"], "name": it.get("name"), "desc": it.get("desc"),
            "folder": it.get("folder"), "kml_line": bool(it.get("kml_line")), "stats": st,
            "waypoints": it["waypoints"],
        })
        dup = preferred.get(items.index(it), "")
        folder = it["source"].rsplit("/", 1)[0] if "/" in it["source"] else ""
        rows[-1]["same_as"] = dup or None
        md.append(f"| {name} | {folder} | {(it.get('name') or '').replace('|', '/')} | {st['distance_km'] if st else ''} "
                  f"| {st['start'] if st else ''} | {st['end'] if st else ''} | {'yes' if st and st['round_trip'] else ''} "
                  f"| {len(it['waypoints'])} | {dup} | {'; '.join(note)} |")
    pts = [(r["file"], i, w) for r in rows for i, w in enumerate(r["waypoints"])]
    if pts:
        md += ["", "## Points (waypoints / placemarks)", "", "Refer to a point as `<file>#<index>`.", ""]
        md += [f"- `{f}#{i}` {w.get('name') or ''} ({w['lat']:.5f}, {w['lng']:.5f})"
               + (f" – folder {w['folder']}" if w.get("folder") else "") + (f" – icon {w['icon']}" if w.get("icon") else "")
               for f, i, w in pts]
    (work / "tracks.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (work / "tracks.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{sum(1 for r in rows if r['stats'])} tracks, {len(pts)} points -> {work / 'tracks.md'}")


if __name__ == "__main__":
    main()
