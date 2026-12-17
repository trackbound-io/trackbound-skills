#!/usr/bin/env python3
"""
A made-up guidebook ("Bergpisten der Valdoria") in the style of a Kindle
Create EPUB, plus its tracks (GPX, a KML copy, a My Maps KML with points) -
to try the skill with any agent and model without real book data.

  python3 tests/make_sample_book.py SAMPLE_FOLDER

It has known quirks on purpose: the table of contents names a route 4
that has no chapter, and the GPX lines are shorter than the book says.
"""
import io
import math
import struct
import sys
import zipfile
import zlib
from pathlib import Path

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def png(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


CSS = """.c1{font-size:1.6666rem;font-weight:normal}.c2{font-weight:bold;font-size:1.0rem}
.c3{font-size:1.0rem}.c4{font-style:italic;font-size:1.0rem}.c5{font-weight:bold}"""


def div(cls, text):
    return f'<div class="{cls}">{text}</div>'


def img(name):
    return f'<div class="c3"><img src="../image/{name}" alt=""/></div>'


ROUTES = [
    # nr, title, subtitle, start, ziel, km, off, zeit, hmin, hmax, up, down, kfz, grad, season, coords start/end
    ("1", "Hochalm-Runde - über die Schotterpässe von Varena", "Weite Almen und alte Militärwege",
     ("Varena Dorfplatz", 46.512345, 11.654321), ("Passo Grigio", 46.587654, 11.701234), 46, "16,5", "ca. 3,5 Stunden",
     "980", "2.210", "1.480", "1.120", "1 + 2", "2 - 3 von 4", "Juni bis Oktober"),
    ("2", "Durch das Tal der Mühlen - von Passo Grigio nach Lardo", "Wasser, Stein und alte Handwerkskunst",
     ("Passo Grigio", 46.587654, 11.701234), ("Lardo Brücke", 46.633210, 11.802345), 38, "22", "3 - 4 h",
     "640", "2.210", "540", "2.050", "1 - 3", "2 von 4", "Mai bis November"),
    ("3", "Kammweg Monte Scuro", "Die anspruchsvollste Strecke des Buches",
     ("Lardo Brücke", 46.633210, 11.802345), ("Rifugio Scuro", 46.701111, 11.855555), 29, "27,5", "ca. 5 Stunden",
     "640", "2.480", "2.100", "400", "1", "3 - 4 von 4", "Juli bis September"),
]

chapters = []
chapters.append(("Inhalt", div("c1", "Inhalt") + "".join(div("c3", t) for t in [
    "Vorwort", "Benutzerhinweise", "1 - Hochalm-Runde", "2 - Durch das Tal der Mühlen", "3 - Kammweg Monte Scuro",
    "4 - Seenplatte von Orvieto Alto", "Stadterlebnis Lardo", "Unsere weiteren Bücher"])))
chapters.append(("Bergpisten der Valdoria", div("c1", "Bergpisten der Valdoria") + div("c2", "Offroad-Guide für Allrad und Camper")
                 + div("c3", "1. Auflage 2026") + img("cover-inner.png")))
chapters.append(("Impressum", div("c1", "Impressum") + div("c3", "Texte und Bilder © Erika Muster und Max Muster")
                 + div("c3", "Muster-Reiseverlag GbR, Bergweg 1, 12345 Beispielstadt") + div("c3", "ISBN 978-3-000000-00-0")
                 + div("c3", "Alle Angaben ohne Gewähr. Stand der Recherche: Sommer 2025.") + img("logo.png")))
chapters.append(("Vorwort", div("c1", "Vorwort") + "".join(div("c3", t) for t in [
    "Die Valdoria ist ein Gebirgsland voller Gegensätze: Im Norden schroffe Kalkgipfel, im Süden sanfte Hügel mit Weinbergen und alten Steindörfern.",
    "Wir sind die Strecken dieses Buches über drei Sommer hinweg mit unserem eigenen Fahrzeug gefahren und haben jede Route mehrfach überprüft.",
    "Viele der Pisten sind ehemalige Militärwege, die heute von Hirten, Förstern und wenigen Reisenden genutzt werden. Bitte fahrt rücksichtsvoll.",
]) + div("c4", "Erika & Max Muster")))
chapters.append(("Benutzerhinweise", div("c1", "Benutzerhinweise") + "".join(div("c3", t) for t in [
    "Jede Route beginnt mit einem Datenblock. Die Zeitangaben sind reine Fahrzeiten ohne Pausen.",
    "KFZ-Kategorie 1: Geländewagen bis 2,0 m Breite und 2,5 m Höhe, Allrad mit Untersetzung.",
    "KFZ-Kategorie 2: Allrad-Camper bis 2,3 m Breite, 3,4 m Höhe und 6,5 m Länge.",
    "KFZ-Kategorie 3: Kastenwagen mit Frontantrieb bis 2,1 m Breite.",
    "Grad/Niveau beschreibt die fahrerische Schwierigkeit von 1 (leicht) bis 4 (sehr schwer).",
])))
for i, (nr, title, sub, start, ziel, km, off, zeit, hmin, hmax, up, down, kfz, grad, season) in enumerate(ROUTES):
    body = div("c1", f"{nr} - {title}") + div("c2", sub) + img(f"photo{nr}.png")
    body += "".join(div("c3", t) for t in [
        f"Region: {'nördliche' if i == 0 else 'mittlere'} Valdoria",
        f"Start: {start[0]} ({start[1]:.6f}, {start[2]:.6f})",
        f"Ziel: {ziel[0]} ({ziel[1]:.6f}, {ziel[2]:.6f})",
        f"Routenlänge: {km} km | Offroad-Anteil: {off} km",
        f"Rundkurs: nein | Zeit: {zeit}",
        f"Höhen: {hmin} - {hmax} m ü. M. | aufwärts: {up} m | abwärts: {down} m",
        f"KFZ-Kategorie: {kfz} | Jahreszeit: {season}",
        f"Grad/Niveau: {grad} | 3 von 4 ab km 12,5" if i == 2 else f"Grad/Niveau: {grad}",
        f"Tanken: in {start[0].split()[0]} an der Hauptstraße (46.{510000 + i * 1111}, 11.{650000 + i * 2222})",
        f"Übernachten: Camping Alpenrose ({46.52 + i * 0.01:.6f}, {11.66 + i * 0.01:.6f}), Gasthof Krone im Ort",
    ])
    body += img(f"map{nr}.png") + img(f"profile{nr}.png")
    body += div("c2", "Wissenswertes zur Region:") + "".join(div("c3", t) for t in [
        f"Die Gegend um {start[0].split()[0]} war lange vom Bergbau geprägt; noch heute sieht man die alten Stollen am Hang.",
        "Im Frühsommer blühen hier ganze Hänge voller Enzian und Alpenrosen, im Herbst ziehen die Herden ins Tal.",
        "Wer Zeit hat, sollte einen Abstecher zum kleinen Bergsee einplanen – er liegt nur wenige Minuten von der Piste entfernt.",
    ])
    body += div("c2", "Streckendetails:") + "".join(div("c3", t) for t in [
        f"Vom Start in {start[0]} geht es zunächst auf Asphalt bergauf, nach 4 km beginnt die Schotterpiste.",
        "Ab km 12 wird der Weg schmaler und ausgewaschen; hier ist eine gute Bodenfreiheit nötig.",
        f"Die letzten Kilometer nach {ziel[0]} sind wieder einfach, die Aussicht über das Tal ist großartig.",
    ])
    if i == 1:
        body += div("c2", "Variante B: über die Alm Fontana") + div(
            "c3", "Wer den Abstecher über die Alm Fontana nimmt, fährt 9 km zusätzlich auf einer grasigen Spur mit zwei Furten.")
        body += div("c3", "Tipp: Die Furten führen nach Gewittern viel Wasser – dann lieber die Hauptroute nehmen.")
    chapters.append((f"{nr} - {title}", body))

chapters.append(("Stadterlebnis Lardo", div("c1", "Stadterlebnis Lardo") + div("c2", "Kleine Stadt mit großer Geschichte")
                 + img("lardo.png") + "".join(div("c3", t) for t in [
                     "Lardo liegt an der alten Salzstraße und war jahrhundertelang ein wichtiger Markt für die Bergdörfer.",
                     "Parken: großer Parkplatz am Fluss (46.633901, 11.801234), kostenlos",
                     "Einkaufen: Supermarkt Valdo an der Ortseinfahrt (46.634512, 11.799876)",
                     "Sehenswert: die Brücke der sieben Bögen (46.633210, 11.802345) und die Kirche San Rocco (46.635001, 11.803456)",
                     "Am Samstag findet auf dem Hauptplatz ein Bauernmarkt mit Käse und Speck aus den Tälern statt.",
                 ])))
chapters.append(("Unsere weiteren Bücher", div("c1", "Unsere weiteren Bücher") + div("c3", "Bergpisten der Nachbarländer – jetzt im Buchhandel!")
                 + img("ad.png")))

images = {"cover.png": png(800, 1200, (200, 120, 40)), "cover-inner.png": png(1200, 800, (90, 140, 60)),
          "logo.png": png(400, 120, (20, 20, 20)), "lardo.png": png(1600, 1000, (150, 150, 200)),
          "ad.png": png(600, 900, (230, 30, 30))}
for r in ROUTES:
    images[f"photo{r[0]}.png"] = png(1600, 1000, (60, 120, 160))
    images[f"map{r[0]}.png"] = png(787, 569, (240, 240, 200))
    images[f"profile{r[0]}.png"] = png(602, 169, (255, 255, 255))

opf = ('<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
       '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Bergpisten der Valdoria</dc:title>'
       '<dc:creator>Erika Muster</dc:creator><dc:publisher>Muster-Reiseverlag</dc:publisher><dc:language>de</dc:language>'
       '<dc:identifier id="id">test-valdoria</dc:identifier><meta name="generator" content="Kindle Create"/>'
       '<meta name="cover" content="cover"/></metadata><manifest>'
       '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
       '<item id="css" href="style.css" media-type="text/css"/>'
       '<item id="cover" href="image/cover.png" media-type="image/png" properties="cover-image"/>'
       + "".join(f'<item id="x{i}" href="xhtml/x{i}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(chapters)))
       + "".join(f'<item id="i{n}" href="image/{n}" media-type="image/png"/>' for n in images if n != "cover.png")
       + "</manifest><spine>" + "".join(f'<itemref idref="x{i}"/>' for i in range(len(chapters))) + "</spine></package>")
nav = ('<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>'
       '<nav epub:type="toc"><ol>' + "".join(f'<li><a href="xhtml/x{i}.xhtml">{t}</a></li>' for i, (t, _) in enumerate(chapters))
       + "</ol></nav></body></html>")
with zipfile.ZipFile(OUT / "Bergpisten-der-Valdoria.epub", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
    z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
               '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    z.writestr("OEBPS/content.opf", opf)
    z.writestr("OEBPS/nav.xhtml", nav)
    z.writestr("OEBPS/style.css", CSS)
    for n, d in images.items():
        z.writestr(f"OEBPS/image/{n}", d)
    for i, (t, body) in enumerate(chapters):
        z.writestr(f"OEBPS/xhtml/x{i}.xhtml", '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
                   '<head><link rel="stylesheet" type="text/css" href="../style.css"/></head><body>' + body + "</body></html>")


def line(a, b, n=40):
    pts = []
    for k in range(n):
        t = k / (n - 1)
        lat = a[0] + (b[0] - a[0]) * t + 0.004 * math.sin(t * 9)
        lng = a[1] + (b[1] - a[1]) * t
        pts.append((round(lat, 6), round(lng, 6), round(900 + 800 * math.sin(t * 3.1))))
    return pts


def gpx(name, pts):
    return ('<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>' + name
            + "</name><trkseg>" + "".join(f'<trkpt lat="{a}" lon="{b}"><ele>{e}</ele></trkpt>' for a, b, e in pts)
            + "</trkseg></trk></gpx>")


tracks = {}
for r in ROUTES:
    s, z_ = r[3], r[4]
    tracks[f"GPX/{r[0]} - {r[1].split(' - ')[0]}.gpx"] = gpx(r[1].split(" - ")[0], line((s[1], s[2]), (z_[1], z_[2])))
# a variant of route 2 and the KML copy of route 1
tracks["GPX/2B - Alm Fontana.gpx"] = gpx("Alm Fontana", line((46.60, 11.73), (46.62, 11.78), 20))
r1 = line((ROUTES[0][3][1], ROUTES[0][3][2]), (ROUTES[0][4][1], ROUTES[0][4][2]))
tracks["KML/1 - Hochalm-Runde.kml"] = ('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Hochalm</name><LineString><coordinates>'
                                        + " ".join(f"{b},{a},{e}" for a, b, e in r1) + "</coordinates></LineString></Placemark></Document></kml>")
points = [("Brücke der sieben Bögen", 46.633210, 11.802345, "1528"), ("Kirche San Rocco", 46.635001, 11.803456, "1670"),
          ("Parkplatz am Fluss", 46.633901, 11.801234, "1644"), ("Supermarkt Valdo", 46.634512, 11.799876, "1685")]
tracks["KML/Lardo Karte.kml"] = ('<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder><name>Lardo</name>'
                                 + "".join(f'<Placemark><name>{n}</name><styleUrl>#icon-{ic}-0288D1</styleUrl><Point><coordinates>{b},{a},0</coordinates></Point></Placemark>'
                                           for n, a, b, ic in points) + "</Folder></Document></kml>")
with zipfile.ZipFile(OUT / "Valdoria-Navidaten.zip", "w") as z:
    for n, d in tracks.items():
        z.writestr(f"Valdoria-Navidaten/{n}", d)
print("ok", OUT)
