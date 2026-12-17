"""
PDF reading on made-up layouts with known content (needs PyMuPDF - skipped
without it): one and two columns, a running head and page numbers, a box,
a table, labels on an image, hyphenation, a paragraph across a page break,
an outline, and a scan without text layer.

  python3 -m unittest discover -s tests   (with pymupdf installed)
"""
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))

try:
    import pymupdf
except ImportError:  # the EPUB part of the skill needs no PDF library
    pymupdf = None

BODY = 10


def png(w, h):
    import struct
    import zlib
    raw = b"".join(b"\x00" + b"\x80\xa0\xc0" * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def lines(page, x, y, rows, size=BODY, font="helv", lead=1.35):
    """Writes the rows as lines (a row is text, (text, font) or (text, font, indent))."""
    for r in rows:
        text, f, dx = (r, font, 0) if isinstance(r, str) else (*r, 0)[:3]
        page.insert_text((x + dx, y), text, fontsize=size, fontname=f)
        y += size * lead
    return y


def furniture(page, n):
    page.insert_text((60, 30), "Bergpisten der Valdoria", fontsize=8, fontname="helv")
    page.insert_text((290, 815), str(n), fontsize=8, fontname="helv")


def make_book(path: Path):
    doc = pymupdf.open()
    # p1: one column - heading, indented paragraphs, hyphenation, a paragraph
    # going on on the next page
    p = doc.new_page()
    furniture(p, 1)
    y = lines(p, 60, 80, [("Hochalm-Runde", "hebo")], size=16)
    y = lines(p, 60, y + 10, [
        "Die Wanderung beginnt am Dorfplatz und folgt dem alten",
        "Militärweg bis zur Alm. Unterwegs gibt es zwei Quellen.",
        ("Der zweite Absatz ist eingerückt und erzählt von der Wan-", "helv", 15),
        "derung über den Kamm nach Nord-",
        "Albanien, wo die Hirten im Sommer leben und der Weg",
    ])
    p = doc.new_page()
    furniture(p, 2)
    y = lines(p, 60, 80, [
        "weiter nach Süden führt, bis er an der Brücke endet.",
    ])
    # p2: a box with a heading and text
    p.draw_rect(pymupdf.Rect(55, 150, 540, 260), color=None, fill=(0.85, 0.85, 0.8))
    lines(p, 65, 170, [("Gut zu wissen", "hebo")], size=12)
    lines(p, 65, 195, ["Die Furten führen nach Gewittern viel Wasser."])
    # an image with small labels on it, and its caption below
    p.insert_image(pymupdf.Rect(60, 300, 400, 500), stream=png(340, 200))
    p.insert_text((100, 350), "Passo Grigio", fontsize=6, fontname="helv")
    p.insert_text((250, 420), "1.850 m", fontsize=6, fontname="helv")
    p.insert_text((70, 490), "© OpenStreetMap contributors", fontsize=5, fontname="helv")
    lines(p, 60, 520, ["Blick vom Pass ins Tal"], size=9)
    # a table with ruling lines
    x0, y0, cw, rh = 60, 600, 160, 22
    for r in range(4):
        p.draw_line((x0, y0 + r * rh), (x0 + 2 * cw, y0 + r * rh))
    for c in range(3):
        p.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + 3 * rh))
    for r, (a, b) in enumerate([("Länge", "46 km"), ("Zeit", "4 Stunden"), ("Grad", "2 von 4")]):
        p.insert_text((x0 + 5, y0 + r * rh + 15), a, fontsize=BODY, fontname="helv")
        p.insert_text((x0 + cw + 5, y0 + r * rh + 15), b, fontsize=BODY, fontname="helv")
    lines(p, 60, 760, ["Eine Wanderung ist hier das schönste Erlebnis."])  # vocabulary: "wanderung"
    # p3: two columns under a full-width title
    p = doc.new_page()
    furniture(p, 3)
    lines(p, 60, 80, [("Stadterlebnis Lardo mit seiner langen Geschichte am Fluss", "hebo")], size=14)
    lines(p, 60, 130, ["Links eins: Lardo liegt an der", "alten Salzstraße im Tal.", "", "Links zwei: Der Markt ist", "am Samstag sehr belebt."])
    lines(p, 320, 130, ["Rechts eins: Die Brücke hat", "sieben steinerne Bögen.", "", "Rechts zwei: Im Herbst ziehen", "die Herden ins Tal hinab."])
    lines(p, 60, 330, ["Ganze Breite: Dieser Satz läuft über beide Spalten der Seite hinweg und trennt sie."])
    lines(p, 60, 400, ["Links drei: Am Abend ist es", "auf der Piazza ruhig."])
    lines(p, 320, 400, ["Rechts drei: Parken geht am", "Fluss ohne Gebühr."])
    # p4: one block with a bold heading line, paragraphs indented with spaces
    # and one ending short, coordinates with degrees
    p = doc.new_page()
    furniture(p, 4)
    lines(p, 60, 80, [
        ("Sehenswertes - Stadtrundgang", "hebo"),
        "Der Rundgang beginnt an der Kirche San Rocco und führt durch die",
        "Altstadt bis zum Fluss.",
        "    Am Fluss liegt der Markt (41.84208°N, 46.28266°E), dort gibt es",
        "jeden Samstag Käse aus den Tälern.",
        "Danach geht es zurück zur Piazza.",
    ])
    # p5: a box across both columns between text above and below; a bullet
    # set apart from its text; hidden text behind a white fill
    p = doc.new_page()
    furniture(p, 5)
    lines(p, 60, 80, ["Oben: Ein Absatz über die ganze Breite der Seite, bevor der Kasten beginnt."])
    p.draw_rect(pymupdf.Rect(55, 110, 540, 200), color=None, fill=(0.9, 0.85, 0.8))
    lines(p, 65, 130, ["Kasten links: Parken am Fluss", "ist kostenlos."])
    lines(p, 320, 130, ["Kasten rechts: Geld gibt es", "an zwei Automaten."])
    lines(p, 60, 240, ["Unten links: Am Abend wird", "es in der Altstadt ruhig."])
    lines(p, 320, 240, ["Unten rechts: Die Brücke ist", "abends beleuchtet."])
    p.insert_text((60, 330), "•", fontsize=BODY, fontname="helv")
    p.insert_text((75, 330), "Trinkwasser am Brunnen.", fontsize=BODY, fontname="helv")
    p.insert_text((60, 420), "Alte Vorlage: 99 km", fontsize=BODY, fontname="helv")
    p.draw_rect(pymupdf.Rect(55, 405, 300, 430), color=None, fill=(1, 1, 1))
    p.insert_text((60, 470), "Neue Angabe: 12 km", fontsize=BODY, fontname="helv")
    doc.set_toc([[1, "Hochalm-Runde", 1], [1, "Stadterlebnis Lardo", 3]])
    doc.save(path)


@unittest.skipIf(pymupdf is None, "PyMuPDF not installed")
class PdfReading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tbcore.pdf import PdfBook
        cls.tmp = Path(tempfile.mkdtemp())
        make_book(cls.tmp / "book.pdf")
        cls.book = PdfBook(cls.tmp / "book.pdf", cls.tmp / "work")
        cls.chapters = cls.book.chapters()
        cls.blocks = [b for c in cls.chapters for b in c.blocks]
        cls.texts = [b["text"] for b in cls.blocks]

    def find(self, start):
        return next(b for b in self.blocks if b["text"].startswith(start))

    def test_chapters_follow_the_outline(self):
        self.assertEqual([c.toc_titles for c in self.chapters], [["Hochalm-Runde"], ["Stadterlebnis Lardo"]])

    def test_running_head_and_page_numbers_are_left_out(self):
        self.assertFalse(any("Bergpisten der Valdoria" in t for t in self.texts))
        self.assertFalse(any(t.strip() in ("1", "2", "3") for t in self.texts))

    def test_heading_and_indented_paragraphs(self):
        h = self.find("Hochalm-Runde")
        self.assertTrue(h["bold"])
        self.assertEqual(h["kind"], "h2")
        self.assertTrue(self.find("Die Wanderung beginnt")["text"].endswith("zwei Quellen."))

    def test_hyphenation_and_a_paragraph_across_the_page_break(self):
        t = self.find("Der zweite Absatz")["text"]
        # "Wan-derung" joined (the book writes "Wanderung"), "Nord-Albanien" kept,
        # and the paragraph goes on on page 2
        self.assertIn("von der Wanderung über den Kamm nach Nord-Albanien, wo", t)
        self.assertTrue(t.endswith("an der Brücke endet."), t)

    def test_box_and_table_are_marked(self):
        self.assertIn("box", self.find("Gut zu wissen")["marks"])
        self.assertIn("box", self.find("Die Furten")["marks"])
        self.assertIn("table", self.find("Länge")["marks"])

    def test_labels_on_an_image_are_marked_its_caption_is_text(self):
        # kept (a caption printed on a photo must not get lost) but marked -
        # running text leaves them out unless named on their own
        self.assertIn("on-image", self.find("Passo Grigio")["marks"])
        self.assertIn("on-image", self.find("1.850 m")["marks"])
        self.assertNotIn("on-image", self.find("Blick vom Pass ins Tal")["marks"])
        img = next(i for c in self.chapters for i in c.images if i["page"] == 2)
        self.assertTrue((self.tmp / "work" / img["src"]).exists())

    def test_two_columns_are_read_column_by_column(self):
        # a full-width line splits the page into bands; each band left, then right
        order = [t.split(":")[0] for t in self.texts if t.startswith(("Links", "Rechts", "Ganze"))]
        self.assertEqual(order, ["Links eins", "Links zwei", "Rechts eins", "Rechts zwei", "Ganze Breite",
                                 "Links drei", "Rechts drei"])

    def test_the_whole_pipeline(self):
        import json
        import subprocess
        import zipfile
        work, out = self.tmp / "pw", self.tmp / "out"
        from tbcore.consent import record
        record(work, method="test")
        run = lambda *a: subprocess.run([sys.executable, str(SKILL / "scripts" / a[0]), *map(str, a[1:]), "--work", str(work)],  # noqa: E731
                                        capture_output=True, text=True)
        r = run("inspect_pdf.py", self.tmp / "book.pdf")
        self.assertEqual(r.returncode, 0, r.stderr)
        blocks = [b for f in sorted((work / "blocks").glob("*.json"))
                  for b in json.loads(f.read_text(encoding="utf-8"))["blocks"]]

        def bid(start):
            return next(b["id"] for b in blocks if b["text"].startswith(start))
        imgs = [i for f in sorted((work / "blocks").glob("*.json"))
                for i in json.loads(f.read_text(encoding="utf-8"))["images"]]
        mapping = {
            "book": {"title": bid("Hochalm-Runde"), "author": "Erika Muster", "cover": "epub:cover"},
            "entries": [
                {"id": "r1", "kind": "area", "title": bid("Hochalm-Runde"),
                 "body": [f"{bid('Die Wanderung')}-{bid('Blick vom Pass').split('.')[1]}"],
                 "header_image": {"image": imgs[0]["id"], "caption": bid("Blick vom Pass")}},
                {"id": "lardo", "kind": "city", "title": bid("Stadterlebnis"),
                 "body": [bid("Links eins").split(".")[0]]},
            ],
        }
        (work / "mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
        r = run("build_package.py", "--out", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run("check_package.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        z = zipfile.ZipFile(next(out.glob("*.zip")))
        names = z.namelist()
        self.assertIn("images/cover.jpg", names)
        self.assertTrue(any(n.startswith("images/stages/p2_") for n in names))
        gb = json.loads(z.read("guidebook.json"))
        self.assertIn("Nord-Albanien", gb["stages"][0]["story_text"])
        # the area's range ran over the map labels: not in the text
        self.assertNotIn("Passo Grigio", json.dumps(gb))

    def test_paragraph_starts_inside_one_block(self):
        h = self.find("Sehenswertes - Stadtrundgang")
        self.assertTrue(h["bold"])
        self.assertEqual(h["text"], "Sehenswertes - Stadtrundgang")
        self.assertTrue(self.find("Der Rundgang beginnt")["text"].endswith("bis zum Fluss."))
        markt = self.find("Am Fluss liegt der Markt")
        self.assertTrue(markt["text"].endswith("aus den Tälern."))
        self.assertIn('href="geo:41.84208,46.28266"', markt["html"])
        self.find("Danach geht es zurück")

    def test_a_box_across_both_columns(self):
        order = [t.split(":")[0] for t in self.texts if t.startswith(("Oben", "Kasten", "Unten"))]
        self.assertEqual(order, ["Oben", "Kasten links", "Kasten rechts", "Unten links", "Unten rechts"])

    def test_a_bullet_set_apart_joins_its_text(self):
        b = next(b for b in self.blocks if b["text"].endswith("Trinkwasser am Brunnen."))
        self.assertIn(b["text"][0], "•·")

    def test_text_hidden_behind_a_fill_is_marked(self):
        self.assertIn("hidden", self.find("Alte Vorlage")["marks"])
        self.assertNotIn("hidden", self.find("Neue Angabe")["marks"])

    def test_map_material_is_hinted(self):
        img = next(i for c in self.chapters for i in c.images if i["page"] == 2)
        self.assertIn("OpenStreetMap", img["map_hint"])

    def test_a_scan_is_refused(self):
        from tbcore.pdf import PdfBook
        doc = pymupdf.open()
        for _ in range(3):
            doc.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), stream=png(60, 80))
        doc.save(self.tmp / "scan.pdf")
        with self.assertRaises(ValueError):
            PdfBook(self.tmp / "scan.pdf", self.tmp / "scanwork")


if __name__ == "__main__":
    unittest.main()
