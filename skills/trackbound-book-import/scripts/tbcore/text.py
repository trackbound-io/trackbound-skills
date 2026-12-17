"""Text helpers: whitespace, coordinates, numbers, verbatim checks."""

import html
import re
import unicodedata

ZWSP = "​"
SOFT_HYPHEN = "­"

# "44.4912, 16.1302" or "41.47278°N, 45.16989°E" - decimal degrees with at
# least three decimals (a "°S"/"°W" makes the value negative)
COORD = re.compile(r"(-?\d{1,2}\.\d{3,})\s*°?\s*([NS])?\s*,\s*(-?\d{1,3}\.\d{3,})\s*°?\s*([EOW])?")
# the same in brackets: "(44.4912, 16.1302)", "(44.4912, 16.1302, 512 m)"
PAREN_COORD = re.compile(r"\((-?\d{1,2}\.\d{3,})\s*°?\s*([NS])?\s*,\s*(-?\d{1,3}\.\d{3,})\s*°?\s*([EOW])?(?:,[^)]*)?\)")


def coord_values(m) -> tuple:
    """(lat, lng) of a COORD/PAREN_COORD match, signs from N/S/E/W."""
    lat, ns, lng, ew = float(m.group(1)), m.group(2), float(m.group(3)), m.group(4)
    return (-abs(lat) if ns == "S" else lat), (-abs(lng) if ew == "W" else lng)


def coords_in(text: str) -> list:
    return [coord_values(m) for m in COORD.finditer(text)]


def clean_ws(s: str) -> str:
    """One space for any run of whitespace, no zero-width or soft hyphens;
    Unicode NFC (a PDF's U+037E "Greek question mark" becomes ";")."""
    s = unicodedata.normalize("NFC", s)
    s = s.replace(ZWSP, "").replace(SOFT_HYPHEN, "").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


def strip_tags(s: str) -> str:
    """Text without tags: block tags become a space, inline tags (links,
    bold) vanish - "(<a …>41.37, 19.76</a>)" stays "(41.37, 19.76)"."""
    s = re.sub(r"</?(?:p|h\d|li|ul|ol|br|div|blockquote)\b[^>]*>", " ", s or "")
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def norm(s: str) -> str:
    """For verbatim comparison: tags dropped, entities decoded, Unicode NFC,
    typographic quotes and dashes folded, whitespace collapsed, lower case."""
    s = unicodedata.normalize("NFC", strip_tags(s))
    for a, b in (("„", '"'), ("“", '"'), ("”", '"'), ("‚", "'"), ("‘", "'"), ("’", "'"),
                 ("«", '"'), ("»", '"'), ("–", "-"), ("—", "-"), ("‐", "-"), ("…", "...")):
        s = s.replace(a, b)
    return clean_ws(s).lower()


def parse_number(s: str):
    """ "12,5" / "1.490" / "12.5" / "1,490.5" -> float, else None."""
    s = s.strip().rstrip(".")
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.match(r"^\d{1,3}(\.\d{3})+$", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def numbers_in(text: str) -> list:
    return [n for n in (parse_number(m) for m in re.findall(r"\d+(?:[.,]\d+)*", text)) if n is not None]


def geo_link(text: str, lat: str, lng: str) -> str:
    return f'<a href="geo:{float(lat)},{float(lng)}">{html.escape(text, quote=False)}</a>'


def linkify_coords(escaped: str) -> str:
    """Coordinates in already escaped text -> a geo: link: bracketed ones
    ("(44.49, 16.13)") and ones with degrees ("41.47278°N, 45.16989°E")."""
    def link(m):
        lat, lng = coord_values(m)
        return geo_link(m.group(0), lat, lng)
    out = PAREN_COORD.sub(lambda m: "(" + link(COORD.match(m.group(0)[1:]) or m)[:] + ")"
                          if COORD.match(m.group(0)[1:]) else m.group(0), escaped)
    # degrees outside brackets
    return re.sub(r"(?<![\d.>\"])(-?\d{1,2}\.\d{3,}\s*°\s*[NS]\s*,\s*-?\d{1,3}\.\d{3,}\s*°\s*[EOW])",
                  lambda m: link(COORD.match(m.group(1))), out)


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "book"


# signs that an image is map material: an attribution or a scale on it or in
# its caption, or words naming a map (owner 2026-12-17: map excerpts of
# publishers, Google or OSM-based maps need rights and a source)
MAP_SOURCE = re.compile(
    r"©\s*(open\s*street\s*map|osm\b|google|esri|mapbox|maptiler|tomtom|here\b|kompass|freytag)"
    r"|openstreetmap|google\s*(maps|earth)|freytag|kompass[- ]?karte|reise know[- ]how|map data|kartendaten"
    r"|ma(ß|ss)stab|\bscale\b|\b1\s*:\s*\d{2,3}[.\s]?\d{3}\b", re.I)
MAP_WORDS = re.compile(r"\b(karte|landkarte|übersichtskarte|routenkarte|tourenkarte|straßenkarte|strassenkarte"
                       r"|wanderkarte|regionskarte|lageplan|stadtplan|routenverlauf|map|route map|overview map)\b", re.I)


def map_hint(texts, labels: int = 0) -> str:
    """Why an image looks like map material, "" if it doesn't: an
    attribution or scale in the given texts (labels on it, alt text,
    caption, file name), a word naming a map, or 3+ labels lying on it."""
    joined = " ".join(t for t in texts if t)
    m = MAP_SOURCE.search(joined)
    if m:
        return f"map? ({m.group(0).strip()})"
    if labels >= 3:
        return f"map? ({labels} labels on it)"
    m = MAP_WORDS.search(joined)
    return f"map? ({m.group(0)})" if m else ""
