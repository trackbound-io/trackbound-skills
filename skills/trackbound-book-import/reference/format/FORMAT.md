# Trackbound-ZIP – Formatbeschreibung

Aktuelle Version: **1.2**

Ein Trackbound-ZIP enthält einen ganzen Reiseführer: Texte, Einträge, Punkte, Bilder, GPX-Tracks und optional Sprachversionen. Das Studio erzeugt es mit „Export & Import“ → „Exportieren“ und liest es mit „Importieren“ wieder ein. Andere Werkzeuge (Buch-Import aus EPUB/PDF, künftig Skills) bauen dasselbe Format, damit das Studio ihre Pakete importieren kann.

Diese Datei ist verbindlich. Zu jeder Datei im Paket gibt es ein JSON-Schema (draft 2020-12) daneben, nämlich `meta-inf.schema.json`, `guidebook.schema.json`, `osm-sidecar.schema.json` und `translations.schema.json`. Der Test `src/services/trackboundZipFormat.test.ts` hält Code, Schemas und diese Beschreibung gleich (ADR-165).

## Dateien im Paket

```
META-INF/trackbound.json      Format und Version (Pflicht für neue Pakete)
guidebook.json                das Buch (Pflicht)
gpx/<name>.gpx                ein GPX 1.1 je Track
osm/<name>.json               OSM-Daten eines Tracks (nur Trackbound)
images/cover.<ext>            Titelbild, oder gestuft: images/cover_{l,m,s,xl}.webp
images/catalog.<ext>          Katalogbild (quer), oder gestuft: images/catalog_{l,m,s,xl}.webp
images/stages/<datei>         Kopf- und Galeriebilder der Einträge
images/topics/<datei>         Kopf- und Galeriebilder der Sonderthemen
images/extras/<datei>         Bilder von „Passend dazu“
images/text/<datei>           Bilder in den Texten
images/cover_<sprache>_{l,m,s}.webp   Titelbild einer Sprachversion
translations.json             Sprachversionen (nur Trackbound)
```

- **Ordner davor:** Alle Dateien dürfen auch unter einem gemeinsamen Ordner liegen (`buch/guidebook.json`, `buch/META-INF/trackbound.json` …), so wie ein neu gezipptes Paket sie hat.
- **Mindestpaket:** `META-INF/trackbound.json` + `guidebook.json`, Tracks unter `gpx/`. Bilder, `osm/` und `translations.json` sind optional.
- **Unbekannte Dateien** ignoriert der Import, z. B. `BUILD_REPORT.md` von tbimport.

## Versionen und Kompatibilität

- **Major.Minor.** Die Version steht in `META-INF/trackbound.json` → `version`. Die aktuelle Fassung steht in `src/domain/trackboundZip.ts` (`TB_ZIP_VERSION`).
- **Minor (kompatibel):**
  - ein neues optionales Feld oder eine neue optionale Datei, ohne die der Import auskommt;
  - ein Import, der mehr Schreibweisen annimmt.
  - Ein älterer Import liest das Paket weiter und überspringt nur, was er nicht kennt.
- **Major (breaking):**
  - ein Feld oder eine Datei entfernen oder umbenennen;
  - Typ oder Bedeutung eines Felds ändern;
  - ein neues Pflichtfeld;
  - ein neuer Enum-Wert, den ein älterer Import falsch liest (nicht bloß überspringt).
  - Der Import lehnt Pakete mit höherer Major-Version ab („Dieses Paket stammt aus einer neueren Trackbound-Version …“, Fehler `UNSUPPORTED_VERSION`).
- **Rückwärts:**
  - Der Import liest alle älteren Versionen weiter.
  - Ein Paket ohne `META-INF/trackbound.json` gilt als 1.0. Das sind alle Exporte vor dem 17.12.2026 und die bisherigen tbimport-Pakete.
  - Veraltete Schreibweisen, die der Import noch liest, stehen unter „Veraltete Felder“.
- **Jede Formatänderung** gehört in einen Commit zusammen mit:
  - Schema,
  - dieser Datei (Feld + Changelog),
  - Version und Schema-Hash in `src/domain/trackboundZip.ts`.
  - Ein geänderter Schema-Hash ohne neue Version lässt den Test scheitern.
- **Eigene Versionsnummern** haben die Seitendateien `osm/…json` (`version`) und `translations.json` (`format`). Sie bleiben 1, solange sich dort nichts Inkompatibles ändert.

## Allgemeine Regeln

- **Texte** sind HTML, wie der Editor sie speichert (`<p>`, `<h2>`, `<ul>`, `<a>`, `<strong>` …). Reiner Text geht auch, Absätze sind dann Leerzeilen. Der Import säubert jeden Text. `<img>` bleibt nur stehen, wenn die Datei im Paket liegt (`text_image_files`) oder schon im Storage dieser Trackbound-Installation; Bilder von anderen Servern lässt er weg und nennt ihre Zahl im Bericht.
- **`null`** gilt wie ein fehlendes Feld.
- **Interne Links** in Texten:
  - `pageref:<eintrags-id>` → ein anderer Eintrag des Buchs, `pageref:<id>#<anker>` → eine Überschrift darin;
  - `poipage:<punkt-id>` → ein Punkt desselben Eintrags;
  - `kmref:<km>` (auch `kmref:rel:<Δkm>` und `kmref:anchor:<id>:<Δkm>`) → eine Stelle am Track.
  - Die Ids sind die Ids im Paket (`stages[].id`, `special_topics[].id`, `pois[].id`). Der Import vergibt neue und schreibt die Links um.
- **Bilder** werden über ihren Paketpfad referenziert (`images/stages/foto.jpg`). Der Import sucht erst den genauen Pfad, dann den Dateinamen allein.
  - Formate: `.jpg`, `.jpeg`, `.png`, `.webp`.
  - **Gestufte Bilder** von Trackbound heißen `<name>_l.webp` mit den Geschwistern `_m`, `_s` und optional `_xl`. Die Referenz zeigt immer auf `_l`.
  - Liegen `_m` und `_s` daneben, übernimmt der Import alle Stufen unverändert. Sonst skaliert er das Bild neu.
  - Gleiche Dateinamen bekommen im Export `_2`, `_3` … angehängt.
  - Ein Bild, das sich beim Export nicht laden ließ, behält seine URL statt eines Paketpfads. Der Import übernimmt es nur, wenn die URL auf den eigenen Storage zeigt.
- **GPX** werden über den Dateinamen zugeordnet (`gpxFile.filename`, ohne Ordner).
  - Der Export schreibt nur echte Trackpunkte. Kehren und Kriechstrecken berechnet Trackbound nach dem Import neu.
  - Fehlen Höhen, ergänzt der Import sie.
- **Eigentum:** Der Import legt immer einen neuen Entwurf im Konto des Importierenden an, mit neuen Ids. `id` und `article_number` sind nur Hinweise.

## Dateien

### `META-INF/trackbound.json`

| Feld         | Typ                      | Pflicht | Bedeutung                                                                 |
| ------------ | ------------------------ | ------- | ------------------------------------------------------------------------- |
| `format`     | `"trackbound-guidebook"` | ja      | Kennung des Formats                                                       |
| `version`    | `"Major.Minor"`          | ja      | Formatversion, z. B. `"1.0"`                                              |
| `generator`  | string                   | nein    | Wer das Paket gebaut hat, z. B. `"trackbound-web <commit>"`, `"tbimport"` |
| `created_at` | string (ISO 8601)        | nein    | Erstellt am                                                               |

### `guidebook.json`

| Feld                                    | Typ                           | Bedeutung / Import                                                                                                                       |
| --------------------------------------- | ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `schema_version`                        | string                        | Veraltet, immer `"1.0.0"`; wird nicht gelesen. Maßgeblich ist META-INF.                                                                  |
| `id`                                    | string                        | Id des exportierten Buchs; der Import vergibt eine neue                                                                                  |
| `title`                                 | string, **Pflicht**           | Titel (fehlt er: „Reiseführer“)                                                                                                          |
| `subtitle`                              | string                        | Untertitel / Kurzbeschreibung                                                                                                            |
| `edition_year`                          | integer                       | Auflage (Jahr)                                                                                                                           |
| `book_vehicle_categories`               | `category[]`                  | Fahrzeugkategorien des Buchs mit Grenzwerten                                                                                             |
| `isbn`                                  | string                        | ISBN                                                                                                                                     |
| `image_copyright`                       | string                        | ©-Vermerk für neu hochgeladene Bilder; der Import nimmt den des Autorenprofils, der aus dem Paket bleibt nur, wenn das Profil keinen hat |
| `country`                               | string                        | Region/Land als Text                                                                                                                     |
| `countries`                             | string[] (ISO 3166-1 alpha-2) | Länder; sonst berechnet der Import sie aus den Tracks                                                                                    |
| `countries_manual`                      | boolean                       | `true` = Länder von Hand gesetzt, nicht neu berechnen                                                                                    |
| `language`                              | string (ISO 639-1)            | Sprache des Originaltexts                                                                                                                |
| `route_term`                            | `ROUTE` \| `TOUR` \| `ETAPPE` | Wie das Buch seine Routen nennt                                                                                                          |
| `article_number`                        | string                        | Artikelnummer „GD-0001“; ein Re-Import desselben Autors bekommt sie zurück                                                               |
| `cover_image_url`                       | Paketpfad                     | Titelbild (hochkant); fehlt es: Kopfbild des ersten Eintrags, sonst Platzhalter                                                          |
| `catalog_image_url`                     | Paketpfad                     | Katalogbild (quer)                                                                                                                       |
| `author`                                | Objekt                        | Autorenangaben                                                                                                                           |
| `author.name`                           | string                        | Autorenname; der Import nimmt den des Autorenprofils, der aus dem Paket bleibt nur, wenn das Profil keinen hat                           |
| `author.publisher`                      | string                        | Verlag; wie `author.name`                                                                                                                |
| `author.website`                        | string                        | Website; wie `author.name`                                                                                                               |
| `pricing`                               | Objekt                        | Preis                                                                                                                                    |
| `pricing.price_eur`                     | number                        | Preis in Euro (übernommen nur > 0)                                                                                                       |
| `pricing.free`                          | boolean                       | `true` = kostenlos                                                                                                                       |
| `editorial`                             | Objekt                        | Redaktionelle Texte; erzeugen Vorspann-Einträge, außer `special_topics` enthält schon einen mit derselben Id-Endung                      |
| `editorial.foreword`                    | string                        | Vorwort (Id-Endung `_foreword`)                                                                                                          |
| `editorial.imprint`                     | string                        | Impressum des Buchs                                                                                                                      |
| `editorial.user_guide`                  | string                        | Benutzerhinweise (`_user_guide`)                                                                                                         |
| `editorial.country_overview`            | string                        | Länderüberblick (`_country_overview`)                                                                                                    |
| `editorial.legal_and_wildcamping_rules` | string                        | Recht und Wildcampen (`_legal`)                                                                                                          |
| `editorial.emergency_contacts`          | string[]                      | Notfallkontakte, eine Zeile je Eintrag (`_emergency`)                                                                                    |
| `extras`                                | `extra[]`                     | „Passend dazu“                                                                                                                           |
| `sample_stage_ids`                      | string[]                      | Ids (`stages[].id` oder `special_topics[].id`) der kostenlosen Leseproben                                                                |
| `sample_stage_id`                       | string                        | Veraltet: erste Leseprobe, für ältere Importe; `sample_stage_ids` gewinnt                                                                |
| `text_image_files`                      | Objekt string → string        | Bilder in Texten: Storage-Pfad im exportierten Buch → Paketpfad. Der Import lädt sie hoch und ersetzt die URLs in allen Texten           |
| `stages`                                | `stage[]`                     | Einträge mit Route, Stadt oder Gebiet, in Buchreihenfolge                                                                                |
| `special_topics`                        | `topic[]`                     | Sonderthemen, Vor- und Nachspann                                                                                                         |

**Reihenfolge im Buch:** Haben alle `stages` und `special_topics` ein `book_order`, gilt es. Sonst stehen die `stages` in ihrer Reihenfolge. Ein Thema steht dann hinter `after_stage_id`, ersatzweise nach `source_pages`, sonst am Ende.

### `osm/<gpx name>.json`

OSM-Daten eines Tracks, die GPX nicht tragen kann. Der Dateiname ist der GPX-Name ohne `.gpx`. **Nur Trackbound schreibt diese Datei.** Andere Writer lassen sie weg, Trackbound lädt die OSM-Daten nach dem Import neu. Ist die Datei kaputt, gehen nur die OSM-Daten verloren, nicht der Import.

| Feld                                 | Typ                     | Bedeutung                                            |
| ------------------------------------ | ----------------------- | ---------------------------------------------------- |
| `version`                            | `1`                     | Version dieser Datei                                 |
| `line`                               | Objekt                  | OSM-Werte der Linie                                  |
| `line.max_width_mm`                  | number                  | Engste Breite (mm)                                   |
| `line.max_height_mm`                 | number                  | Niedrigste Durchfahrtshöhe (mm)                      |
| `line.max_length_mm`                 | number                  | Längenbeschränkung (mm)                              |
| `line.max_weight_kg`                 | number                  | Gewichtsbeschränkung (kg)                            |
| `line.surface_stats`                 | Objekt string → number  | km je Belag                                          |
| `line.tracktype_stats`               | Objekt string → number  | km je OSM-tracktype                                  |
| `line.surface_segments`              | Array                   | Belagsabschnitte                                     |
| `line.surface_segments[].startKm`    | number                  | Beginn (km)                                          |
| `line.surface_segments[].endKm`      | number                  | Ende (km)                                            |
| `line.surface_segments[].surface`    | string                  | OSM surface                                          |
| `line.surface_segments[].tracktype`  | string                  | OSM tracktype                                        |
| `line.surface_segments[].smoothness` | string                  | OSM smoothness                                       |
| `line.surface_segments[].ruts`       | string                  | Spurrillen                                           |
| `line.surface_segments[].obstacle`   | string                  | Hindernis                                            |
| `line.surface_segments[].ts`         | string                  | Monat der letzten OSM-Bearbeitung („2019-06“)        |
| `line.way_segments`                  | Array                   | Wegabschnitte                                        |
| `line.way_segments[].startKm`        | number                  | Beginn (km)                                          |
| `line.way_segments[].endKm`          | number                  | Ende (km)                                            |
| `line.way_segments[].name`           | string                  | Straßenname                                          |
| `line.way_segments[].ref`            | string                  | Straßennummer                                        |
| `line.way_segments[].highway`        | string                  | OSM highway                                          |
| `line.way_segments[].passingPlaces`  | boolean                 | Ausweichstellen                                      |
| `line.way_segments[].lanes`          | number                  | Fahrspuren                                           |
| `line.way_segments[].widthM`         | number                  | Fahrbahnbreite (m)                                   |
| `line.way_segments[].ban`            | `path` \| `access`      | Für Autos gesperrt laut OSM                          |
| `line.way_segments[].ts`             | string                  | Monat der letzten OSM-Bearbeitung                    |
| `line.way_segments[].structure`      | `bridge` \| `tunnel`    | Brücke/Tunnel                                        |
| `line.way_segments[].ban_open`       | boolean                 | Pfad ohne Fahrverbot (Befahrbarkeit unklar)          |
| `line.way_segments[].osm_ref`        | string                  | „way/<id>“ eines gesperrten Wegs                     |
| `is_osm_fetched`                     | boolean                 | OSM-Daten wurden geladen                             |
| `osm_gaps`                           | Array                   | Abschnitte ohne OSM-Daten                            |
| `osm_gaps[].from_km`                 | number                  | von km                                               |
| `osm_gaps[].to_km`                   | number                  | bis km                                               |
| `osm_gaps[].reason`                  | `failed` \| `uncovered` | Abfrage fehlgeschlagen / außerhalb der OSM-Datenbank |
| `osm_checked`                        | Array                   | OSM-Sperren, die der Autor vor Ort befahren hat      |
| `osm_checked[].ref`                  | string                  | „way/<id>“                                           |
| `osm_checked[].kind`                 | `path` \| `access`      | Art der Sperre                                       |
| `osm_checked[].at`                   | string                  | Monat der Prüfung (YYYY-MM)                          |
| `osm_checked[].note`                 | string                  | Notiz des Autors                                     |
| `osm_hidden`                         | Array                   | OSM-Hinweise, die der Autor ausgeblendet hat         |
| `osm_hidden[].key`                   | string                  | „node/123“, „way/45“ oder „pos:<typ>@<lat>,<lng>“    |
| `osm_hidden[].title`                 | string                  | Titel des Hinweises                                  |
| `osm_hidden[].at`                    | string                  | Tag (YYYY-MM-DD)                                     |
| `walk_from_km`                       | number                  | Ab hier zu Fuß                                       |
| `walk_to_km`                         | number                  | Bis hier zu Fuß (fehlt: bis zum Ende)                |
| `start_location_name`                | string                  | Name des Startorts                                   |
| `end_location_name`                  | string                  | Name des Zielorts                                    |

### `translations.json`

Sprachversionen des Buchs. **Nur Trackbound schreibt diese Datei.** Die Zeilen hängen am Hash des Originaltexts, andere Writer lassen sie weg. Übernommene Übersetzungen warten im neuen Buch auf Freigabe. Eine Zeile, deren Original sich geändert hat, wird ausgelassen.

| Feld                             | Typ                                                                        | Bedeutung                                                     |
| -------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `format`                         | `1`                                                                        | Version dieser Datei (andere Werte: Datei wird übersprungen)  |
| `languages`                      | Array                                                                      | eine je Sprachversion                                         |
| `languages[].language`           | string (ISO 639-1)                                                         | Sprache                                                       |
| `languages[].status`             | string                                                                     | Status der Sprachversion                                      |
| `languages[].fullRunAt`          | string \| null                                                             | Zeitpunkt der letzten Gesamtübersetzung                       |
| `languages[].rows`               | Array                                                                      | übersetzte Texte                                              |
| `languages[].rows[].ref`         | Objekt                                                                     | Woran der Text hängt, über die Position im Buch               |
| `languages[].rows[].ref.t`       | `BOOK` \| `PAGE` \| `PAGE_TRACK` \| `TRACK` \| `POI` \| `IMAGE` \| `POINT` | Art                                                           |
| `languages[].rows[].ref.page`    | string                                                                     | Eintrags-Id im Paket                                          |
| `languages[].rows[].ref.i`       | integer                                                                    | Index (Track, Punkt, Bild …)                                  |
| `languages[].rows[].ref.p`       | integer                                                                    | Index eines Punkts am Track                                   |
| `languages[].rows[].field`       | string                                                                     | Feldname                                                      |
| `languages[].rows[].text`        | string                                                                     | Übersetzung                                                   |
| `languages[].rows[].approved`    | boolean                                                                    | Freigegeben                                                   |
| `languages[].rows[].needsReview` | boolean                                                                    | Muss geprüft werden                                           |
| `languages[].rows[].origin`      | string                                                                     | Herkunft (z. B. `MACHINE`)                                    |
| `languages[].rows[].sourceHash`  | string                                                                     | Hash des Originals                                            |
| `languages[].rows[].refFreeHash` | string                                                                     | Hash des Originals ohne Link-Ids und Bild-URLs                |
| `languages[].glossary`           | Array                                                                      | Eigene Begriffe des Autors                                    |
| `languages[].glossary[].source`  | string                                                                     | Begriff im Original                                           |
| `languages[].glossary[].target`  | string                                                                     | Übersetzung                                                   |
| `languages[].cover`              | Paketpfad                                                                  | Titelbild der Sprachversion (`images/cover_<sprache>_l.webp`) |

## Typen in guidebook.json

### `stage`

Ein Eintrag mit Route(n), eine Stadt oder ein Gebiet.

| Feld                              | Typ                                                            | Bedeutung / Import                                                                 |
| --------------------------------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `id`                              | string                                                         | Id im Paket (Ziel von `pageref:`, `sample_stage_ids`, `after_stage_id`)            |
| `book_order`                      | integer                                                        | Platz im ganzen Buch (1, 2, …)                                                     |
| `stage_number`                    | integer                                                        | laufende Nummer                                                                    |
| `display_number`                  | string                                                         | angezeigte Nummer („1a“)                                                           |
| `type`                            | `CITY_EXPERIENCE` \| `NATURE_PARK` \| `SCENIC_TRAIL` \| `AREA` | Import: `CITY_EXPERIENCE` → Stadt; sonst mit GPX → Route, ohne → Gebiet            |
| `title`                           | string                                                         | Titel                                                                              |
| `subtitle`                        | string                                                         | Untertitel                                                                         |
| `summary`                         | string                                                         | Kurzfassung                                                                        |
| `story_text`                      | string (HTML)                                                  | Haupttext                                                                          |
| `author_tips`                     | string                                                         | Tipps des Autors                                                                   |
| `author_notice`                   | string                                                         | Hinweis des Autors (z. B. Strecke gesperrt)                                        |
| `track_display`                   | `MAIN_FIRST`                                                   | Bei mehreren Tracks zuerst die Hauptroute zeigen                                   |
| `header_image_url`                | Paketpfad                                                      | Kopfbild                                                                           |
| `header_image_caption`            | string                                                         | Bildunterschrift (fehlt: Titel)                                                    |
| `header_image_credit`             | string                                                         | Bildnachweis (nur für fremde Bilder)                                               |
| `header_image_alt_text`           | string                                                         | Beschreibung für Screenreader                                                      |
| `text_images`                     | `textImage[]`                                                  | Angaben zu den Bildern im Text                                                     |
| `vehicle_category_text`           | string                                                         | Fahrzeugeignung laut Autor (Text)                                                  |
| `metrics`                         | Objekt                                                         | Angaben des Autors zum Eintrag; nur Werte > 0 werden übernommen                    |
| `metrics.distance_total_km`       | number                                                         | Länge (km)                                                                         |
| `metrics.distance_offroad_km`     | number                                                         | davon offroad (km)                                                                 |
| `metrics.duration_estimate_hours` | number                                                         | Dauer (h)                                                                          |
| `metrics.elevation_gain_m`        | number                                                         | Anstieg (m)                                                                        |
| `metrics.elevation_loss_m`        | number                                                         | Abstieg (m); gilt für die Hauptroute, wenn deren `gpxFile.metrics` keinen Wert hat |
| `metrics.elevation_lowest_m`      | number                                                         | Tiefster Punkt (m); nur zur Plausibilitätsprüfung (tbimport)                       |
| `metrics.elevation_highest_m`     | number                                                         | Höchster Punkt (m); nur zur Plausibilitätsprüfung (tbimport)                       |
| `metrics.surface_description`     | string                                                         | Belag                                                                              |
| `gps`                             | Objekt                                                         | Lage und Tracks                                                                    |
| `gps.start_point`                 | `coordinates` \| null                                          | Start                                                                              |
| `gps.end_point`                   | `coordinates` \| null                                          | Ziel                                                                               |
| `gps.gpx_files`                   | `gpxFile[]`                                                    | Tracks des Eintrags                                                                |
| `pois`                            | `poi[]`                                                        | Punkte des Eintrags                                                                |
| `gallery`                         | `image[]`                                                      | Galerie- und Bildpool-Bilder                                                       |
| `source_pages`                    | integer[]                                                      | Seiten im gedruckten Buch                                                          |

### `topic`

Ein Sonderthema, der Vorspann (Vorwort …) oder der Nachspann.

| Feld                       | Typ                             | Bedeutung / Import                                                                                                     |
| -------------------------- | ------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `id`                       | string                          | Id im Paket; Endungen `_foreword`, `_user_guide`, `_country_overview`, `_legal`, `_emergency` = redaktionelle Einträge |
| `book_order`               | integer                         | Platz im ganzen Buch                                                                                                   |
| `section`                  | `FRONT_MATTER` \| `BACK_MATTER` | Vor- oder Nachspann; fehlt = Hauptteil                                                                                 |
| `after_stage_id`           | string                          | steht hinter diesem Eintrag (`stages[].id`)                                                                            |
| `slug`                     | string                          | Kurzname (tbimport)                                                                                                    |
| `associated_stage_numbers` | integer[]                       | Zugehörige Etappen (tbimport); nur für einen Hinweis im Importbericht                                                  |
| `title`                    | string                          | Titel                                                                                                                  |
| `subtitle`                 | string                          | Untertitel                                                                                                             |
| `summary`                  | string                          | Kurzfassung                                                                                                            |
| `author_tips`              | string                          | Tipps                                                                                                                  |
| `author_notice`            | string                          | Hinweis des Autors                                                                                                     |
| `header_image_url`         | Paketpfad                       | Kopfbild                                                                                                               |
| `header_image_caption`     | string                          | Bildunterschrift                                                                                                       |
| `header_image_credit`      | string                          | Bildnachweis                                                                                                           |
| `header_image_alt_text`    | string                          | Beschreibung für Screenreader                                                                                          |
| `text_images`              | `textImage[]`                   | Angaben zu den Bildern im Text                                                                                         |
| `content_markdown`         | string (HTML)                   | Haupttext (der Name ist historisch, der Inhalt ist HTML)                                                               |
| `source_pages`             | integer[]                       | Seiten im gedruckten Buch                                                                                              |
| `images`                   | `image[]`                       | Galerie- und Bildpool-Bilder                                                                                           |
| `pois`                     | `poi[]`                         | Punkte des Themas                                                                                                      |

### `gpxFile`

Ein Track eines Eintrags.

| Feld                                  | Typ                                   | Bedeutung / Import                                                         |
| ------------------------------------- | ------------------------------------- | -------------------------------------------------------------------------- |
| `filename`                            | string, **Pflicht**                   | Dateiname der GPX unter `gpx/`, Zuordnung über diesen Namen                |
| `relative_path`                       | string                                | Pfad im Paket (`gpx/<name>.gpx`)                                           |
| `variant_name`                        | string                                | Bezeichnung der Variante                                                   |
| `track_title`                         | string                                | Name des Tracks; sonst aus Eintragstitel + Variante                        |
| `track_country`                       | string                                | Land des Tracks; sonst `country` des Buchs                                 |
| `track_region`                        | string                                | Region des Tracks                                                          |
| `is_primary`                          | boolean                               | Hauptroute                                                                 |
| `role`                                | `APPROACH` \| `ALTERNATIVE` \| `HIKE` | Anfahrt / Alternative / Wanderweg; fehlt und nicht `is_primary` = Variante |
| `story_text`                          | string (HTML)                         | Streckenbeschreibung                                                       |
| `vehicle_category_text`               | string                                | Fahrzeugeignung laut Autor                                                 |
| `metrics`                             | Objekt                                | Angaben des Autors zum Track                                               |
| `metrics.distance_total_km`           | number                                | Länge (km)                                                                 |
| `metrics.distance_offroad_km`         | number                                | davon offroad (km)                                                         |
| `metrics.duration_estimate_hours`     | number                                | Dauer (h)                                                                  |
| `metrics.duration_estimate_max_hours` | number                                | Dauer bis (h)                                                              |
| `metrics.elevation_gain_m`            | number                                | Anstieg (m)                                                                |
| `metrics.elevation_loss_m`            | number                                | Abstieg (m)                                                                |
| `facts`                               | `fact[]`                              | Weitere Angaben „laut Autor“                                               |

### `fact`

| Feld    | Typ    | Bedeutung                                                       |
| ------- | ------ | --------------------------------------------------------------- |
| `id`    | string | Id, bleibt beim Re-Import erhalten (Übersetzungen hängen daran) |
| `label` | string | Bezeichnung („Furt“)                                            |
| `value` | string | Wert („40 cm“)                                                  |

### `poi`

| Feld          | Typ                                                                                                                                                                                                                                                                                                        | Bedeutung / Import                                                  |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| `id`          | string                                                                                                                                                                                                                                                                                                     | Id im Paket (Ziel von `poipage:` und `image.poi`)                   |
| `number`      | integer                                                                                                                                                                                                                                                                                                    | Nummer auf der Karte                                                |
| `name`        | string                                                                                                                                                                                                                                                                                                     | Name                                                                |
| `category`    | `SIGHT` \| `NATURE` \| `PARKING` \| `SUPPLY` \| `MONEY` \| `INTERNET` \| `CAMP` \| `WATER` \| `VIEWPOINT` \| `FUEL` \| `GASTRONOMY` \| `HAZARD` \| `CHURCH` \| `MOSQUE` \| `MUSEUM` \| `ACCOMMODATION` \| `WINERY` \| `INFO` \| `TRANSPORT` \| `CASTLE` \| `MEMORIAL` \| `WATERFALL` \| `BRIDGE` \| `CAVE` | Art; unbekannte Art → Punkt übersprungen (Hinweis im Importbericht) |
| `description` | string                                                                                                                                                                                                                                                                                                     | Beschreibung                                                        |
| `coordinates` | `coordinates`                                                                                                                                                                                                                                                                                              | Lage; ungültig → Punkt übersprungen                                 |

### `coordinates`

| Feld        | Typ               | Bedeutung      |
| ----------- | ----------------- | -------------- |
| `latitude`  | number (−90…90)   | Breite (WGS84) |
| `longitude` | number (−180…180) | Länge (WGS84)  |

### `image`

Ein Bild der Galerie oder des Bildpools eines Eintrags.

| Feld            | Typ                    | Bedeutung / Import                                                          |
| --------------- | ---------------------- | --------------------------------------------------------------------------- |
| `url`           | Paketpfad, **Pflicht** | Bild                                                                        |
| `filename`      | string                 | Dateiname                                                                   |
| `caption`       | string                 | Bildunterschrift                                                            |
| `author_credit` | string                 | Bildnachweis (nur für fremde Bilder)                                        |
| `alt_text`      | string                 | Beschreibung für Screenreader                                               |
| `in_gallery`    | boolean                | `false` = nur im Bildpool, nicht in der Galerie                             |
| `poi`           | string                 | Id eines Punkts desselben Eintrags                                          |
| `coordinates`   | `coordinates`          | Aufnahmeort; wird beim Import nicht gelesen (Lage kommt aus den EXIF-Daten) |

### `textImage`

Angaben zu einem Bild, das im Text steht. Zugeordnet wird es über die URL im Text.

| Feld            | Typ                 | Bedeutung                          |
| --------------- | ------------------- | ---------------------------------- |
| `url`           | string, **Pflicht** | URL wie im Text                    |
| `caption`       | string              | Bildunterschrift                   |
| `author_credit` | string              | Bildnachweis                       |
| `alt_text`      | string              | Beschreibung für Screenreader      |
| `poi`           | string              | Id eines Punkts desselben Eintrags |

### `category`

Eine Fahrzeugkategorie des Buchs.

| Feld             | Typ                 | Bedeutung                                        |
| ---------------- | ------------------- | ------------------------------------------------ |
| `id`             | string, **Pflicht** | wie das Buch sie schreibt („III“, „2“)           |
| `label`          | string, **Pflicht** | Anzeigename („Kategorie III“)                    |
| `description`    | string              | Beschreibung des Buchs („Kastenwagen, VW-Busse“) |
| `maxLengthMm`    | number              | Länge höchstens (mm)                             |
| `maxWidthMm`     | number              | Breite höchstens (mm)                            |
| `maxHeightMm`    | number              | Höhe höchstens (mm)                              |
| `maxWeightKg`    | number              | Gewicht höchstens (kg)                           |
| `trailer`        | boolean             | mit Anhänger/Wohnwagen                           |
| `requires4wd`    | boolean             | Allrad nötig                                     |
| `minClearanceMm` | number              | Bodenfreiheit mindestens (mm)                    |

### `extra`

Ein Eintrag in „Passend dazu“, entweder ein anderer Reiseführer oder ein eigener Link.

| Feld          | Typ                   | Bedeutung                                         |
| ------------- | --------------------- | ------------------------------------------------- |
| `kind`        | `GUIDEBOOK` \| `LINK` | Art                                               |
| `guidebookId` | string                | `GUIDEBOOK`: Id des anderen Reiseführers          |
| `id`          | string                | `LINK`: feste Id (Übersetzungen hängen daran)     |
| `label`       | string                | `LINK`: Kurzbezeichnung („Artikel“)               |
| `title`       | string                | `LINK`: Titel                                     |
| `description` | string                | `LINK`: Beschreibung                              |
| `url`         | string (https)        | `LINK`: Ziel                                      |
| `imageUrl`    | Paketpfad             | `LINK`: Bild (nur über den genauen Pfad gefunden) |

## Veraltete Felder

Der Import liest diese Schreibweisen älterer Pakete noch. Neue Writer verwenden sie nicht, die Schemas kennen sie nicht.

| Veraltet                                                                                                                                               | Stattdessen               |
| ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------- |
| `manifest.json` statt `guidebook.json`                                                                                                                 | `guidebook.json`          |
| `description` (Buch)                                                                                                                                   | `subtitle`                |
| `price_eur` (oberste Ebene)                                                                                                                            | `pricing.price_eur`       |
| `sample_stage_id`                                                                                                                                      | `sample_stage_ids`        |
| `regions[]`, `region`                                                                                                                                  | `country`                 |
| `vehicle_categories[]` (nur Wortlaut)                                                                                                                  | `book_vehicle_categories` |
| `stages[].description`                                                                                                                                 | `stages[].story_text`     |
| `vehicle_category_id` (Eintrag, Track)                                                                                                                 | `vehicle_category_text`   |
| `metrics.difficulty_grade`, `metrics.surface_description`, `metrics.last_updated`, `metrics.update_note` (Track); `metrics.difficulty_grade` (Eintrag) | `facts`                   |
| `special_topics[].special_role`                                                                                                                        | (wird ignoriert)          |
| Koordinaten als `{lat, lng}`                                                                                                                           | `{latitude, longitude}`   |
| Punktname „#12 – Name“                                                                                                                                 | `number` + `name`         |

## Nicht im Paket

`status` (ein Import ist immer ein Entwurf), Käufer, Verkaufszahlen, Konto- und Freigabedaten, `page_number_format`, `default_image_credit`, `currency` (immer EUR), der Offroad-Anteil (wird neu berechnet).

## Changelog

| Version | Datum      | Änderung                                                                                                                                                                                                                                                                                                                                                 |
| ------- | ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.2     | 2026-12-17 | Import: Autorenname, Verlag, Website und `image_copyright` kommen aus dem Profil des importierenden Kontos; abweichende Werte im Paket nennt der Import-Bericht, sie bleiben nur, wenn das Profil keinen Wert hat. Bilder (Texte, Bildpool, „Passend dazu“) nur aus dem Paket oder dem eigenen Storage, andere lässt der Import weg. Felder unverändert. |
| 1.1     | 2026-12-17 | Doku ergänzt: `stage.metrics.elevation_loss_m` (der Import las es schon); veraltete Track-Felder `metrics.surface_description` und Eintrags-`metrics.difficulty_grade` aufgeführt.                                                                                                                                                                       |
| 1.0     | 2026-12-17 | Erste dokumentierte Fassung: Stand aller bisherigen Exporte, dazu `META-INF/trackbound.json`. Import: `translations.json` und META-INF auch unter einem Ordner davor; Koordinaten auch als `{lat, lng}`.                                                                                                                                                 |
