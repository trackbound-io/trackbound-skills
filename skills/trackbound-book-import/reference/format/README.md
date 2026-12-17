# Trackbound-ZIP

Das Paketformat des Studios („Export & Import“) für einen ganzen Reiseführer.

| Datei                                                | Wofür                                                                                                |
| ---------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| [FORMAT.md](FORMAT.md)                               | Verbindliche Beschreibung: Dateien im Paket, jedes Feld, Versionsregeln, veraltete Felder, Changelog |
| [meta-inf.schema.json](meta-inf.schema.json)         | Schema für `META-INF/trackbound.json`                                                                |
| [guidebook.schema.json](guidebook.schema.json)       | Schema für `guidebook.json`                                                                          |
| [osm-sidecar.schema.json](osm-sidecar.schema.json)   | Schema für `osm/<gpx name>.json` (nur Trackbound)                                                    |
| [translations.schema.json](translations.schema.json) | Schema für `translations.json` (nur Trackbound)                                                      |

**Ein importfähiges Paket bauen** (Werkzeuge, Skills):

1. `META-INF/trackbound.json` mit `{"format": "trackbound-guidebook", "version": "<aktuelle Version aus FORMAT.md>", "generator": "<werkzeug>"}`.
2. `guidebook.json` nach `guidebook.schema.json`. Pflicht ist nur `title`, alles andere ist optional.
3. Ein GPX 1.1 je Track unter `gpx/`, referenziert über `stages[].gps.gpx_files[].filename`.
4. Bilder unter `images/…`, referenziert über ihren Paketpfad.
5. `osm/` und `translations.json` weglassen, die schreibt nur Trackbound.
6. Vor dem Zippen jede JSON-Datei gegen ihr Schema prüfen (z. B. Python `jsonschema`, Node `ajv`).

**Format ändern:** Schema, FORMAT.md (Feld + Changelog) und Version samt Schema-Hash in `src/domain/trackboundZip.ts` gehören in einen Commit. `src/services/trackboundZipFormat.test.ts` prüft das (ADR-165).
