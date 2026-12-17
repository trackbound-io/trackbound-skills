"""
The whole pipeline on a small made-up book (no real book data): an EPUB in
the style of a layout export (divs, bold from CSS) and track files as GPX
(two tracks + waypoints), KML (a line and points) and KMZ inside a ZIP.

  python3 -m unittest discover -s tests   (from the skill folder)
"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from tbcore.epub import Book  # noqa: E402
from tbcore.schema import validate  # noqa: E402
from tbcore.text import norm, parse_number  # noqa: E402
from tbcore.tracks import file_names, read_tracks  # noqa: E402

# a 1x1 JPEG with a size header (2x1 px)
JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffc0000b080001000201011100ffd9")

CSS = ".t{font-size:1.6rem}.b{font-weight:bold}.n{font-size:1rem}.i{font-style:italic}"


def chapter(body: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head>'
            '<link rel="stylesheet" href="../style.css" type="text/css"/></head><body>' + body + "</body></html>")


def make_epub(path: Path, drm=False):
    chapters = {
        "x/c0.xhtml": chapter('<div class="t">Inhalt</div><div class="n">1 - Passrunde</div>'),
        "x/c1.xhtml": chapter(
            '<div class="t">1 - Passrunde - über den hohen Pass</div>'
            '<div class="b">Ein Tag in den Bergen</div>'
            '<div><img src="../img/photo.jpg" alt=""/></div>'
            '<div class="n">Start: Dorfplatz (42.123456, 19.654321)</div>'
            '<div class="n">Routenlänge: 46 km | Offroad-Anteil: 16,5 km</div>'
            '<div class="n">Jahreszeit: Mai bis Oktober;</div>'
            '<div class="b">Wissenswertes:</div>'
            '<div class="n">Die Gegend ist <span class="b">wild</span> und &#173;einsam &amp; schön.</div>'
            '<div class="n">* Parken: am Dorfplatz</div>'
            '<div class="b">Streckendetails:</div>'
            '<div class="n">Ab dem Dorf geht es steil bergauf (42.2, 19.7 ist zu kurz).</div>'
            '<div class="n">Camping Alm (42.234567, 19.765432) liegt am Weg.</div>'),
        "x/c2.xhtml": chapter('<h2>Wildcampen</h2><p>Wildcampen ist <em>nicht</em> überall erlaubt.</p>'),
    }
    opf = ('<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Testbuch Berge</dc:title>'
           '<dc:creator>Erika Muster</dc:creator><dc:language>de</dc:language>'
           '<meta name="cover" content="cov"/><meta name="generator" content="Kindle Create"/></metadata><manifest>'
           '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
           '<item id="cov" href="img/cover.jpg" media-type="image/jpeg"/>'
           + "".join(f'<item id="c{i}" href="{h}" media-type="application/xhtml+xml"/>' for i, h in enumerate(chapters))
           + '</manifest><spine>' + "".join(f'<itemref idref="c{i}"/>' for i in range(len(chapters))) + "</spine></package>")
    nav = chapter('<nav><ol><li><a href="x/c0.xhtml">Inhalt</a></li><li><a href="x/c1.xhtml#a">1 - Passrunde</a></li>'
                  '<li><a href="x/c2.xhtml">Wildcampen</a></li></ol></nav>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
        if drm:
            z.writestr("META-INF/encryption.xml", "<encryption><EncryptedData><CipherData/></EncryptedData></encryption>")
        z.writestr("OPS/book.opf", opf)
        z.writestr("OPS/nav.xhtml", nav)
        z.writestr("OPS/style.css", CSS)
        z.writestr("OPS/img/photo.jpg", JPEG)
        z.writestr("OPS/img/cover.jpg", JPEG)
        for h, body in chapters.items():
            z.writestr(f"OPS/{h}", body)


def gpx(tracks, wpts=()):
    w = "".join(f'<wpt lat="{a}" lon="{b}"><name>{n}</name></wpt>' for a, b, n in wpts)
    t = "".join(f"<trk><name>{n}</name><trkseg>" + "".join(f'<trkpt lat="{a}" lon="{b}"><ele>{e}</ele></trkpt>' for a, b, e in pts)
                + "</trkseg></trk>" for n, pts in tracks)
    return f'<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">{w}{t}</gpx>'


def make_tracks(folder: Path):
    folder.mkdir()
    (folder / "1 - Passrunde.gpx").write_text(gpx(
        [("Passrunde", [(42.123456, 19.654321, 800), (42.2, 19.7, 1200), (42.3, 19.8, 900)]),
         ("Abstecher", [(42.2, 19.7, 1200), (42.25, 19.72, 1300)])],
        [(42.234567, 19.765432, "Camping Alm")]))
    kml = ('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder><name>Pass</name>'
           '<Placemark><name>Kirche</name><styleUrl>#icon-1670-0288D1</styleUrl><Point><coordinates>19.7,42.2,0</coordinates></Point></Placemark>'
           '<Placemark><name>Linie</name><LineString><coordinates>19.65,42.12 19.7,42.2</coordinates></LineString></Placemark>'
           '</Folder></Document></kml>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.kml", kml)
    with zipfile.ZipFile(folder / "extra.zip", "w") as z:
        z.writestr("karte.kmz", buf.getvalue())
        z.writestr("__MACOSX/._karte.kmz", b"junk")


MAPPING = {
    "book": {"title": {"from": "c1.b0", "text": "Passrunde"}, "author": "Erika Muster", "language": "de",
             "route_term": "TOUR", "cover": "epub:cover", "sample_entries": ["r1"]},
    "entries": [
        {"id": "r1", "kind": "route", "display_number": "1",
         "title": {"from": "c1.b0", "text": "Passrunde - über den hohen Pass"}, "subtitle": "c1.b1",
         "header_image": {"image": "c1.i0", "caption": {"from": "c1.b1", "text": "Ein Tag in den Bergen"}},
         "body": ["c1.b5-b7"],
         "start": {"lat": 42.123456, "lng": 19.654321, "from": "c1.b2"},
         "metrics": {"distance_total_km": {"value": 46, "from": "c1.b3"}, "distance_offroad_km": {"value": 16.5, "from": "c1.b3"}},
         "data": {"lines": ["c1.b2-b4"]},
         "tracks": [{"file": "1 - Passrunde__passrunde.gpx", "role": "main", "text": ["c1.b8-b10"]},
                    {"file": "1 - Passrunde__abstecher.gpx", "role": "variant"}],
         "pois": [{"name": {"from": "c1.b10", "text": "Camping Alm"}, "lat": 42.234567, "lng": 19.765432,
                   "from": "c1.b10", "category": "CAMP"},
                  {"waypoint": "karte__points.gpx#0", "category": "CHURCH"}]},
        {"id": "wild", "kind": "topic", "section": "back", "title": "c2.b0", "body": ["c2.b1"]},
    ],
    "skip": [{"range": "c0", "reason": "Inhaltsverzeichnis"}],
    "unused_tracks": [{"file": "karte__linie.gpx", "reason": "von Google berechnete Linie"}],
}


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        make_epub(cls.tmp / "book.epub")
        make_tracks(cls.tmp / "tracks")
        cls.work, cls.out = cls.tmp / "work", cls.tmp / "out"
        from tbcore.consent import record
        record(cls.work, method="test")

    def run_script(self, name, *args, ok=True):
        r = subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args), "--work", str(self.work)],
                           capture_output=True, text=True, cwd=self.tmp)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_1_reads_the_epub(self):
        b = Book(self.tmp / "book.epub")
        self.assertEqual(b.meta["title"], "Testbuch Berge")
        self.assertTrue(b.cover.endswith("cover.jpg"))
        chs = list(b.chapters())
        self.assertEqual([c.toc_titles for c in chs], [["Inhalt"], ["1 - Passrunde"], ["Wildcampen"]])
        c1 = chs[1]
        self.assertTrue(c1.blocks[1]["bold"])  # bold from the stylesheet
        self.assertFalse(c1.blocks[6]["bold"])  # partly bold is a paragraph
        self.assertIn("<strong>wild</strong>", c1.blocks[6]["html"])
        self.assertEqual(c1.blocks[6]["text"], "Die Gegend ist wild und einsam & schön.")  # soft hyphen gone
        self.assertIn('href="geo:42.123456,19.654321"', c1.blocks[2]["html"])
        self.assertEqual(c1.images[0]["width"], 2)
        self.assertEqual(chs[2].blocks[0]["kind"], "h2")
        self.assertIn("<em>nicht</em>", chs[2].blocks[1]["html"])

    def test_1_refuses_drm(self):
        make_epub(self.tmp / "drm.epub", drm=True)
        with self.assertRaises(ValueError):
            Book(self.tmp / "drm.epub")

    def test_1_reads_tracks(self):
        items = read_tracks([self.tmp / "tracks"])
        names = file_names(items)
        self.assertIn("1 - Passrunde__passrunde.gpx", names)
        self.assertIn("1 - Passrunde__abstecher.gpx", names)
        line = items[names.index("karte__linie.gpx")]
        self.assertTrue(line["kml_line"])
        pts = items[names.index("karte__points.gpx")]["waypoints"]
        self.assertEqual((pts[0]["name"], pts[0]["icon"]), ("Kirche", "1670"))
        self.assertFalse(any("__MACOSX" in i["source"] for i in items))

    def test_2_builds_and_checks(self):
        self.run_script("inspect_epub.py", self.tmp / "book.epub")
        self.run_script("inspect_tracks.py", self.tmp / "tracks")
        (self.work / "mapping.json").write_text(json.dumps(MAPPING, ensure_ascii=False), encoding="utf-8")
        self.run_script("build_package.py", "--out", self.out)
        r = self.run_script("check_package.py")
        self.assertIn("OK", r.stdout)
        self.assertIn("% übernommen", r.stdout)
        # the tour number dropped from the title lives on as display_number
        self.assertIn(" 0.0 % fehlen", r.stdout)
        self.assertNotIn("Nicht übernommen", r.stdout)
        self.assertIn("Länge laut Buch 46 km, GPX", r.stdout)
        z = zipfile.ZipFile(self.out / "passrunde.zip")
        gb = json.loads(z.read("guidebook.json"))
        st = gb["stages"][0]
        self.assertEqual(st["title"], "Passrunde - über den hohen Pass")
        self.assertEqual(st["metrics"], {"distance_total_km": 46, "distance_offroad_km": 16.5})
        # tour data and the track's text stay out of the entry's text
        self.assertNotIn("Routenlänge", st["story_text"])
        self.assertNotIn("Streckendetails", st["story_text"])
        self.assertIn("<ul><li>Parken: am Dorfplatz</li></ul>", st["story_text"])
        main = st["gps"]["gpx_files"][0]
        self.assertTrue(main["is_primary"])
        self.assertIn("<h3>Streckendetails:</h3>", main["story_text"])
        # tour data lines become facts; "Start" (the position), "Routenlänge"
        # and "Offroad-Anteil" (the metrics) are shown already - not twice
        self.assertEqual(main["facts"], [{"label": "Jahreszeit", "value": "Mai bis Oktober"}])
        self.assertEqual([p["category"] for p in st["pois"]], ["CAMP", "CHURCH"])
        self.assertEqual(gb["special_topics"][0]["section"], "BACK_MATTER")
        self.assertIn("images/cover.jpg", z.namelist())
        self.assertEqual(json.loads(z.read("META-INF/trackbound.json"))["format"], "trackbound-guidebook")

    def test_2b_unused_point_file_is_reported(self):
        m = json.loads(json.dumps(MAPPING))
        m["entries"][0]["pois"] = m["entries"][0]["pois"][:1]  # the KML points are no longer used
        (self.work / "mapping.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        self.run_script("build_package.py", "--out", self.out)
        r = self.run_script("check_package.py")
        self.assertIn("karte__points.gpx", r.stdout)
        self.assertIn("weder zugeordnet noch in „unused_tracks“", r.stdout)

    def test_3_refuses_invented_text(self):
        bad = json.loads(json.dumps(MAPPING))
        bad["entries"][0]["title"] = {"from": "c1.b0", "text": "Die schönste Runde"}
        (self.work / "mapping.json").write_text(json.dumps(bad), encoding="utf-8")
        r = self.run_script("build_package.py", "--out", self.out, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("text not found in c1.b0", r.stderr)
        bad = json.loads(json.dumps(MAPPING))
        bad["entries"][0]["metrics"]["distance_total_km"]["value"] = 47
        (self.work / "mapping.json").write_text(json.dumps(bad), encoding="utf-8")
        r = self.run_script("build_package.py", "--out", self.out, ok=False)
        self.assertIn("number 47 not in c1.b3", r.stderr)

    def test_4_check_finds_text_not_in_the_book(self):
        (self.work / "mapping.json").write_text(json.dumps(MAPPING, ensure_ascii=False), encoding="utf-8")
        self.run_script("build_package.py", "--out", self.out)
        src = self.out / "passrunde.zip"
        gb = json.loads(zipfile.ZipFile(src).read("guidebook.json"))
        gb["stages"][0]["story_text"] += "<p>Ein Satz, den das Buch nicht hat.</p>"
        tampered = self.tmp / "tampered.zip"
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(tampered, "w") as b:
            for n in a.namelist():
                b.writestr(n, json.dumps(gb) if n == "guidebook.json" else a.read(n))
        r = self.run_script("check_package.py", tampered, ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Text nicht im Buch", r.stdout)


class ReviewFindings(unittest.TestCase):
    """Cases from the code review 2026-12-17."""

    def epub(self, files: dict, encryption=None) -> Path:
        path = Path(tempfile.mkdtemp()) / "b.epub"
        opf = ('<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
               '<dc:title>T</dc:title></metadata><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>'
               '</manifest><spine><itemref idref="a"/></spine></package>')
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
            if encryption:
                z.writestr("META-INF/encryption.xml", encryption)
            z.writestr("book.opf", opf)
            for n, data in files.items():
                z.writestr(n, data)
        return path

    def test_drm_with_fonts_is_refused_font_obfuscation_alone_is_not(self):
        enc = ('<encryption><EncryptedData><EncryptionMethod Algorithm="{}"/><CipherData>'
               '<CipherReference URI="{}"/></CipherData></EncryptedData></encryption>')
        page = {"a.xhtml": chapter("<p>x</p>")}
        drm = enc.format("http://www.w3.org/2001/04/xmlenc#aes128-cbc", "a.xhtml") + enc.format(
            "http://www.idpf.org/2008/embedding", "fonts/x.otf")
        with self.assertRaises(ValueError):
            Book(self.epub(page, drm))
        Book(self.epub(page, enc.format("http://www.idpf.org/2008/embedding", "fonts/x.otf")))

    def test_svg_image_counted_once(self):
        b = Book(self.epub({"a.xhtml": chapter(
            '<p>Bild<svg xmlns:xlink="http://www.w3.org/1999/xlink"><image xlink:href="i.jpg"/></svg></p>'),
            "i.jpg": JPEG}))
        self.assertEqual(len(next(b.chapters()).images), 1)

    def test_bullet_inside_bold_keeps_the_markup(self):
        from build_package import LIST_MARK
        h = "<strong>• Wasser</strong>"
        self.assertEqual(LIST_MARK.sub(r"\1", h), "<strong>Wasser</strong>")

    def test_number_next_to_a_date(self):
        from tbcore.text import numbers_in
        self.assertIn(1490.5, numbers_in("Stand 12.05.2024 – Länge 1.490,5 km"))

    def test_broken_track_files_are_listed_not_fatal(self):
        d = Path(tempfile.mkdtemp())
        (d / "bad.kmz").write_bytes(b"not a zip")
        (d / "gx.kml").write_text('<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">'
                                  '<Placemark><gx:Track><gx:coord>16.1  44.4 512</gx:coord><gx:coord>x</gx:coord>'
                                  '<gx:coord>16.2 44.5 520</gx:coord></gx:Track></Placemark></kml>')
        (d / "ok.gpx").write_text(gpx([("A", [(42.0, 19.0, 1), (42.1, 19.1, 2)])]))
        items = read_tracks([d])
        self.assertTrue(any(i.get("error") for i in items if i["source"] == "bad.kmz"))
        self.assertEqual(len(next(i for i in items if i["source"] == "gx.kml")["points"]), 2)
        self.assertTrue(any(i["source"] == "ok.gpx" and i["points"] for i in items))


class Consent(unittest.TestCase):
    def run_in(self, work, *args):
        return subprocess.run([sys.executable, *map(str, args), "--work", str(work)], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def test_no_script_reads_the_book_without_consent(self):
        d = Path(tempfile.mkdtemp())
        make_epub(d / "b.epub")
        for script, arg in (("inspect_epub.py", d / "b.epub"), ("inspect_tracks.py", d)):
            r = self.run_in(d / "w", SCRIPTS / script, arg)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("no consent", r.stderr)
        self.assertFalse((d / "w" / "blocks").exists())

    def test_a_changed_text_needs_a_new_consent(self):
        from tbcore.consent import given, record
        d = Path(tempfile.mkdtemp())
        p = record(d, method="test")
        self.assertTrue(given(d))
        p.write_text(p.read_text().replace('"text_sha": "', '"text_sha": "x'))
        self.assertFalse(given(d))

    def test_consent_in_a_terminal(self):
        import os
        import pty
        import select
        for answer, ok in (("ja", True), ("nein", False)):
            d = Path(tempfile.mkdtemp())
            master, slave = pty.openpty()
            proc = subprocess.Popen([sys.executable, str(SCRIPTS / "consent.py"), "--work", str(d)],
                                    stdin=slave, stdout=slave, stderr=slave)
            os.close(slave)
            out = b""
            while b"Agree?" not in out:
                if select.select([master], [], [], 10)[0]:
                    out += os.read(master, 4096)
                else:
                    break
            os.write(master, f"{answer}\n".encode())
            proc.wait(timeout=10)
            os.close(master)
            self.assertIn(b"Trackbound", out)
            self.assertEqual((d / ".consent.json").exists(), ok, answer)

    def test_consent_needs_the_authors_terminal(self):
        d = Path(tempfile.mkdtemp())
        r = self.run_in(d, SCRIPTS / "consent.py")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("own terminal", r.stderr)
        self.assertFalse((d / ".consent.json").exists())


class DataLines(unittest.TestCase):
    def test_split_at_bold_labels(self):
        from build_package import data_parts
        block = {"text": "Start: Dorf Ziel: Pass Routenlänge: 88 km; 100 km bis zum Checkpoint",
                 "html": "<strong>Start:</strong> Dorf <strong>Ziel:</strong> Pass "
                         "<strong>Routenlänge:</strong> 88 km; 100 km bis zum Checkpoint"}
        self.assertEqual(data_parts(block), ["Start: Dorf", "Ziel: Pass", "Routenlänge: 88 km; 100 km bis zum Checkpoint"])
        self.assertEqual(data_parts({"text": "Zeit: 4 h | Grad: 2", "html": "Zeit: 4 h | Grad: 2"}), ["Zeit: 4 h", "Grad: 2"])

    def test_dedupe_keeps_a_fact_that_says_more(self):
        from build_package import Builder
        b = Builder.__new__(Builder)
        b.deduped = 0
        facts = [{"label": "Routenlänge", "value": "88 km; 100 km bis zum Checkpoint", "_from": "c1.b1"},
                 {"label": "Offroad", "value": "16,5 km", "_from": "c1.b1"}]
        out = b.dedupe(facts, [("c1.b1", ("distance_total_km", 88)), ("c1.b1", ("distance_offroad_km", 16.5))])
        self.assertEqual([f["label"] for f in out], ["Routenlänge"])
        # the same number without the unit is another fact
        facts = [{"label": "Orientierung", "value": "1", "_from": "c2.b1"},
                 {"label": "Dauer", "value": "1 h", "_from": "c2.b1"}]
        out = b.dedupe(facts, [("c2.b1", ("duration_estimate_hours", 1))])
        self.assertEqual([f["label"] for f in out], ["Orientierung"])

    def test_labels_one_per_line(self):
        from build_package import data_parts
        block = {"text": "Bodenfreiheit: 24 cm Kratzgefahr: 2 Orientierung: 1 Länge: 5,8 km Dauer: 60 min", "html": ""}
        self.assertEqual(data_parts(block), ["Bodenfreiheit: 24 cm", "Kratzgefahr: 2", "Orientierung: 1",
                                             "Länge: 5,8 km", "Dauer: 60 min"])


class Units(unittest.TestCase):
    def test_minutes_become_hours_feet_metres(self):
        from build_package import Builder, MappingError
        b = Builder.__new__(Builder)
        b.blocks = {"c1.b1": {"text": "Dauer: 60 min | Anstieg: 1000 ft"}}
        b.partial = {}
        self.assertEqual(b.number({"value": 60, "from": "c1.b1", "unit": "min"}, "duration_estimate_hours"), 1.0)
        self.assertEqual(b.number({"value": 1000, "from": "c1.b1", "unit": "ft"}, "elevation_gain_m"), 304.8)
        with self.assertRaises(MappingError):
            b.number({"value": 60, "from": "c1.b1", "unit": "km"}, "duration_estimate_hours")


class MarkedBlocks(unittest.TestCase):
    def test_range_with_marked_takes_text_on_images(self):
        from build_package import Builder
        b = Builder.__new__(Builder)
        b.blocks = {"c1.b0": {"id": "c1.b0", "kind": "p", "text": "Fließtext.", "html": "Fließtext.", "bold": False},
                    "c1.b1": {"id": "c1.b1", "kind": "p", "text": "Text auf einem Foto.", "html": "Text auf einem Foto.",
                              "bold": False, "marks": ["on-image"]}}
        b.order, b.chapter_blocks = ["c1.b0", "c1.b1"], {"c1": ["c1.b0", "c1.b1"]}
        b.pos = {"c1.b0": 0, "c1.b1": 1}
        b.used, b.data, b.rendered, b.force_heading, b.force_paragraph = set(), set(), set(), set(), set()
        self.assertEqual(b.render(["c1.b0-b1"]), "<p>Fließtext.</p>")
        self.assertEqual(b.render(["c1.b0-b1+marked"]), "<p>Fließtext.</p><p>Text auf einem Foto.</p>")


class SameAs(unittest.TestCase):
    def test_points_to_the_gpx_not_the_kml_copy(self):
        d = Path(tempfile.mkdtemp())
        (d / "tracks").mkdir()
        pts = [(42.1, 19.6, 100), (42.15, 19.65, 200), (42.2, 19.7, 300)]
        (d / "tracks" / "a-kopie.kml").write_text(
            '<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><name>A</name><LineString><coordinates>'
            + " ".join(f"{b},{a},{e}" for a, b, e in pts) + "</coordinates></LineString></Placemark></kml>")
        (d / "tracks" / "b-route.gpx").write_text(gpx([("A", pts)]))
        from tbcore.consent import record
        record(d / "w", method="test")
        r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_tracks.py"), str(d / "tracks"), "--work", str(d / "w")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = {t["file"]: t for t in json.loads((d / "w" / "tracks.json").read_text())}
        self.assertEqual(rows["a-kopie.gpx"]["same_as"], "b-route.gpx")
        self.assertIsNone(rows["b-route.gpx"]["same_as"])


class MapHints(unittest.TestCase):
    def test_signs_of_map_material(self):
        from tbcore.text import map_hint
        self.assertIn("OpenStreetMap", map_hint(["© OpenStreetMap contributors"]))
        self.assertIn("freytag", map_hint(["Kartenausschnitt freytag & berndt"]))
        self.assertTrue(map_hint(["Maßstab 1:50.000"]))
        self.assertIn("1:50.000", map_hint(["1:50.000"]))
        self.assertIn("Übersichtskarte", map_hint(["Übersichtskarte der Touren"]))
        self.assertIn("4 labels", map_hint(["A", "B", "C", "D"], labels=4))
        self.assertEqual(map_hint(["Blick vom Pass ins Tal"]), "")
        self.assertEqual(map_hint(["Eintrittskarte und Kreditkarte nicht vergessen"]), "")


class Helpers(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(parse_number("16,5"), 16.5)
        self.assertEqual(parse_number("1.232"), 1232)
        self.assertEqual(parse_number("1,490.5"), 1490.5)

    def test_clean_ws_normalises(self):
        from tbcore.text import clean_ws
        self.assertEqual(clean_ws("Tanken:\u00a0ja\u037e  Wasser"), "Tanken: ja; Wasser")

    def test_norm_folds_typography(self):
        self.assertEqual(norm("„Ein – Test“"), norm('"Ein - Test"'))

    def test_schema_subset(self):
        s = {"type": "object", "additionalProperties": False, "required": ["a"],
             "properties": {"a": {"type": ["string", "null"], "pattern": "^x"}, "b": {"$ref": "#/$defs/n"}},
             "$defs": {"n": {"type": "integer", "minimum": 1}}}
        self.assertEqual(validate({"a": "xy", "b": 2}, s), [])
        self.assertEqual(validate({"a": None}, s), [])
        self.assertTrue(validate({"a": "y"}, s))
        self.assertTrue(validate({"b": 0}, s))
        self.assertTrue(validate({"a": "x", "c": 1}, s))


if __name__ == "__main__":
    unittest.main()
