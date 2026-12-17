# Writing mapping.json

`mapping.json` says how the book becomes a Trackbound guidebook: which blocks are an entry's title, text, tour data, images, tracks and points. It contains **references** into the book, not the book's text. Schema: `mapping.schema.json`. The builder copies the text and the check script verifies it.

## References

| What            | Form                                                                                                                                                                                                                                             | Example                                                                                                                                                                                         |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| a block         | block id from `inventory.md`                                                                                                                                                                                                                     | `"c12.b1"`                                                                                                                                                                                      |
| part of a block | `{"from": block, "text": "…"}`: the text exactly as in the block (whitespace, quotes and dashes may differ)                                                                                                                                      | `{"from": "c12.b0", "text": "Hochalm-Runde"}`                                                                                                                                                   |
| running text    | list of ranges                                                                                                                                                                                                                                   | `["c12.b17-b23", "c12.b30"]`, `"c12"` (whole chapter), `"c12.b40-c22.b3"` (across chapters); add `+marked` to a range to take its blocks marked on-image/tiny/hidden too (`"c21.b1-b6+marked"`) |
| an image        | image id                                                                                                                                                                                                                                         | `"c12.i0"`, or `"book:cover"` for the book's cover (EPUB cover image, PDF first page)                                                                                                           |
| a number        | `{"value": 46, "from": block}`: the number must appear in that block. Printed in another unit than the format's (minutes for a duration, miles, feet)? Add `"unit": "min"` (or `"mi"`, `"ft"`): the value stays as printed, the builder converts | `{"value": 16.5, "from": "c12.b5"}`, `{"value": 60, "from": "c12.b6", "unit": "min"}`                                                                                                           |
| a fact          | `{"label", "value", "from"}`: both appear in the block                                                                                                                                                                                           | `{"label": "Jahreszeit", "value": "Juni bis Oktober", "from": "c12.b11"}`                                                                                                                       |
| a position      | `{"lat", "lng", "from"}`: the coordinates appear in the block, or `"from": "track:start"` / `"track:end"` of the entry's main track                                                                                                              | `{"lat": 46.512345, "lng": 11.654321, "from": "c12.b3"}`                                                                                                                                        |
| a track         | file name from `tracks.md`                                                                                                                                                                                                                       | `"7 - Hochalm-Runde.gpx"`                                                                                                                                                                       |
| a waypoint      | `"<file>#<index>"` from `tracks.md`                                                                                                                                                                                                              | `"teil2.gpx#14"`                                                                                                                                                                                |

**A whole block used as a title, subtitle, summary, caption, name or description stays out of the running text automatically.** Tour data lines given in `data` stay out too. A _part_ of a block (`{from, text}`), a number, a fact or a position does not take the block out of the running text, so its other words aren't lost. If that block is in no running text, the check reports it as only partly taken over.

## The book (`book`)

```json
"book": {
  "title": "c1.b0", "subtitle": "c1.b1",
  "author": "Erika & Max Muster", "publisher": "…", "website": "https://…",
  "language": "de", "country": "Italien", "countries": ["IT"], "route_term": "TOUR",
  "edition_year": 2025, "isbn": "…", "image_copyright": "© …",
  "cover": "book:cover", "catalog": "c1.i0",
  "imprint": ["c2.b1-b5"], "metadata_blocks": ["c1.b2"],
  "vehicle_categories": [{"id": "1", "label": "Kategorie 1", "description": "…", "maxWidthMm": 2000, "requires4wd": true}],
  "price_eur": 24.9, "sample_entries": ["t01", "foreword"],
  "bold_blocks_are_headings": true
}
```

- `author`, `publisher`, `website`, `edition_year`, `isbn`, `image_copyright`, `language`, `country`, `countries`, `price_eur`, `vehicle_categories` come from the imprint, the book's metadata or the author. They are the only values you may type in, and only as the book or the author states them.
- `metadata_blocks`: blocks whose content you typed into those values (e.g. the edition line "1. Auflage 2026" on the title page). They count as taken over and stay out of every text.
- `imprint`: the imprint text without its heading ("Impressum" is shown by Trackbound).
- `cover`: portrait cover; `catalog`: an optional landscape image for the catalog (an image id).
- `sample_entries`: entry ids of any kind - a route and the foreword, for example.
- `headings` / `not_headings`: block ids that are a heading although not bold (`"c35.b29"`), or bold but no heading (a signature, an emphasised sentence).
- `route_term`: what the book calls a route: `ROUTE`, `TOUR` or `ETAPPE`.
- `bold_blocks_are_headings`: a short block (≤ 120 characters) that is bold as a whole becomes a heading `<h3>`. That is right for layout exports (Kindle Create). Set it to `false` if bold paragraphs in the book are emphasis, not headings.

## Entries (`entries`, in book order)

| Field                          | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `id`                           | short and stable, lower case: `t13`, `city-trento`, `foreword`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `kind`                         | `route` (has tracks), `city`, `area` (region without its own track), `topic` (background, foreword, user guide …)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `section`                      | `front` (before the routes: foreword, how to use …), `body` (default), `back` (appendix)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `display_number`               | the book's own number as text: `"13"`, `"18A"`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `title`, `subtitle`, `summary` | text references. Drop a tour number in front of the title with `{from, text}`; Trackbound numbers itself                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| `body`                         | running text (ranges). **Not** the tour data block, **not** a route's own description if that goes to the track (see `tracks[].text`)                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `exclude`                      | ranges inside `body`/`tips`/`notice` to leave out (e.g. a caption already used, a "see map" line)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `tips`, `notice`               | the author's tips; a warning box (closure, danger)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `header_image`                 | `{"image": "c12.i0", "caption": block?, "credit": "…"?}` - the first photo                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `images`                       | more photos: `[{"image", "caption", "credit"}]`. Leave out route maps and elevation profiles (Trackbound draws both), icons and symbols - list them in `skip_images`                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `vehicle_text`, `surface`      | the book's words on vehicle suitability and surface. A vehicle text like „Kategorie 1 + 2“ only helps readers when the book's categories are set (`book.vehicle_categories`, or by the author in the studio) - mention it to the author                                                                                                                                                                                                                                                                                                                                                           |
| `metrics`                      | `distance_total_km`, `distance_offroad_km`, `duration_estimate_hours`, `elevation_gain_m`, `elevation_loss_m` - numbers the book states for the whole entry. A range of hours ("4–6 h"): `duration_estimate_hours` 4 here, `duration_estimate_max_hours` 6 on the main track                                                                                                                                                                                                                                                                                                                      |
| `data`                         | the tour data block: `{"lines": ["c12.b2-b16"], "skip_labels": ["Start", "Ziel", "Routenlänge", "KFZ-Kategorie"]}` - every "Label: value" becomes a fact – split at the bold labels where the book has them, else at " \| "; a part without a label continues the value before it. An entry without a track (a city, an area) shows its facts as a list at the top of its text. A fact that repeats a figure, the start/end position, the vehicle or surface text taken from the same line is left out automatically (the reader shows those already). `skip_labels`: further labels to leave out |
| `facts`                        | single facts outside a data block: `{"label", "value", "from"}`. Data facts and these appear with the main track                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `start`, `end`                 | positions from the book or the main track                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `tracks`                       | see below                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `pois`                         | see below                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |

### Tracks (`tracks`)

```json
"tracks": [
  {"file": "7 - Hochalm-Runde.gpx", "role": "main", "text": ["c12.b24-b28"]},
  {"file": "7 - A-Talweg-Zufahrt.gpx", "role": "approach", "name": {"from": "c12.b5", "text": "14 km Zufahrt"}}
]
```

- **`role`:**
  - `main`: exactly one per route;
  - `variant`: another way along the same route;
  - `alternative`;
  - `approach`: the way there;
  - `hike`: a walking trail.
- **`name`:** the variant's name from the book. Without one, `title` (typed: the GPX track's name from `tracks.md`) or else the GPX name is shown.
- **`variant`** has no role of its own in the format: it is a track that is neither main nor one of the other roles.
- **`text`:** the description of this track, e.g. from "Route details" on. It then stays out of the entry's `body`: don't list the same blocks in both.
- **Per-track values:** `metrics`, `facts` and `vehicle_text`, when the book gives them per variant.

### Points (`pois`)

```json
"pois": [
  {"waypoint": "teil2.gpx#14", "category": "CHURCH"},
  {"name": {"from": "c12.b15", "text": "Gasthof Alpenblick"}, "lat": 41.510083, "lng": 19.793611, "from": "c12.b15", "category": "ACCOMMODATION"}
]
```

- **`category`:** one of `SIGHT NATURE PARKING SUPPLY MONEY INTERNET CAMP WATER VIEWPOINT FUEL GASTRONOMY HAZARD CHURCH MOSQUE MUSEUM ACCOMMODATION WINERY INFO TRANSPORT CASTLE MEMORIAL WATERFALL BRIDGE CAVE`. Choosing it is classification, not text.
- **KML icon numbers:** waypoints from KML may carry the Google My Maps icon number (`icon 1670`). The common ones:

  | Icon                   | Category      |
  | ---------------------- | ------------- |
  | 1670                   | CHURCH        |
  | 1673                   | MOSQUE        |
  | 1636                   | MUSEUM        |
  | 1602                   | ACCOMMODATION |
  | 1577                   | GASTRONOMY    |
  | 1859, 1765             | CAMP          |
  | 1644                   | PARKING       |
  | 1598                   | CASTLE        |
  | 1892                   | WATERFALL     |
  | 1528                   | BRIDGE        |
  | 1767                   | CAVE          |
  | 1659, 1675, 1538       | SIGHT         |
  | 1685, 1684, 1522       | SUPPLY        |
  | 1599, 1542             | MEMORIAL      |
  | 1580                   | WATER         |
  | 1532, 1716             | TRANSPORT     |
  | 1608, 1733, 1899       | INFO          |
  | 1517                   | WINERY        |
  | 1609                   | INTERNET      |
  | 1886, 1882, 1535, 1720 | NATURE        |
  | 1760                   | VIEWPOINT     |

  Unknown icon: choose by the point's name.

- **`number`:** the point's number on the book's map, if it has one.
- **`description`:** the book's words on the point (a block or a part of it), optional.
- **Coordinates in running text** become map links by themselves. Make a point only from what is clearly a place: a campsite, a sight, a fuel station.

## Leaving things out (`skip`, `unused_tracks`)

Everything in the book should be either in an entry or in `skip` with a reason. Typical candidates:

- table of contents;
- download/registration pages;
- ads for other books;
- an index;
- an empty page;
- the heading of a page whose content went into `book` values or `imprint`.

`unused_tracks` lists track files on purpose not used, e.g. the KML copy of a GPX ("same as" in `tracks.md`). `skip_images` lists images on purpose not used: route maps, elevation profiles, logos, QR codes, ads, the author's portrait.

```json
"skip": [{"range": "c0", "reason": "Inhaltsverzeichnis"}, {"range": "c4", "reason": "Hinweis zum Datendownload"}],
"unused_tracks": [{"file": "7 - Hochalm-Runde_2.gpx", "reason": "KML-Kopie der GPX"}],
"skip_images": [{"image": "c12.i1", "reason": "Routenkarte"}, {"image": "c12.i2", "reason": "Höhenprofil"}]
```

## Example: one route chapter

The inventory shows the pattern:

```
c12.b0  [size 1.67rem] 7 - Hochalm-Runde - über die Schotterpässe
c12.b1  [bold] Weite Almen und alte Militärwege
🖼 c12.i0 photo
c12.b2  Region: südliche Hochalpen
c12.b3  Start: Dorfplatz Unterberg (46.512345, 11.654321)
c12.b5  Routenlänge: 46 km | Offroad-Anteil: 16,5 km
c12.b8  KFZ-Kategorie: 1 + 2
c12.b11 Jahreszeit: Juni bis Oktober;
🖼 c12.i1 route map, 🖼 c12.i2 wide strip (elevation profile)
c12.b17 [bold] Wissenswertes zur Region:
c12.b18–b23 text
c12.b24 [bold] Streckendetails:
c12.b25–b28 text
```

Its entry:

```json
{
  "id": "t07",
  "kind": "route",
  "display_number": "7",
  "title": {
    "from": "c12.b0",
    "text": "Hochalm-Runde - über die Schotterpässe"
  },
  "subtitle": "c12.b1",
  "header_image": { "image": "c12.i0" },
  "body": ["c12.b17-b23"],
  "start": { "lat": 46.512345, "lng": 11.654321, "from": "c12.b3" },
  "vehicle_text": { "from": "c12.b8", "text": "1 + 2" },
  "metrics": {
    "distance_total_km": { "value": 46, "from": "c12.b5" },
    "distance_offroad_km": { "value": 16.5, "from": "c12.b5" }
  },
  "data": {
    "lines": ["c12.b2-b16"],
    "skip_labels": ["KFZ-Kategorie", "Routenlänge"]
  },
  "tracks": [
    { "file": "7 - Hochalm-Runde.gpx", "role": "main", "text": ["c12.b24-b28"] }
  ]
}
```

Once the pattern is clear for one chapter, the others of the same kind usually follow it. Check each one anyway: block numbers differ, and some chapters have several tours or extra boxes.
