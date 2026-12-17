"""Where the skill's copy of the Trackbound ZIP format lives, and its version."""

import json
import re
from pathlib import Path

FORMAT_DIR = Path(__file__).resolve().parent.parent.parent / "reference" / "format"


def format_version() -> str:
    """The current format version, from FORMAT.md ("Aktuelle Version: **1.0**")."""
    m = re.search(r"Aktuelle Version: \*\*(\d+\.\d+)\*\*", (FORMAT_DIR / "FORMAT.md").read_text(encoding="utf-8"))
    if not m:
        raise RuntimeError("format version not found in reference/format/FORMAT.md")
    return m.group(1)


def schema(name: str) -> dict:
    """"guidebook", "meta-inf", "osm-sidecar" or "translations"."""
    return json.loads((FORMAT_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
