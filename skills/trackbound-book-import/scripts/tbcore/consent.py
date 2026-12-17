"""
The author's consent before any script reads the book (owner 2026-12-17):
reference/CONSENT.md says what goes to the AI provider and that the author
holds the rights. consent.py shows it and records the answer the author
types in a terminal; every script that reads the book checks it. A changed
text needs a new consent.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

CONSENT_TEXT = Path(__file__).resolve().parent.parent.parent / "reference" / "CONSENT.md"
FILE = ".consent.json"


def text_hash() -> str:
    return hashlib.sha256(CONSENT_TEXT.read_bytes()).hexdigest()[:16]


def record(work: Path, method: str = "terminal") -> Path:
    work.mkdir(parents=True, exist_ok=True)
    path = work / FILE
    path.write_text(json.dumps({
        "text": "reference/CONSENT.md", "text_sha": text_hash(), "method": method,
        "accepted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2) + "\n", encoding="utf-8")
    return path


def given(work: Path) -> bool:
    try:
        data = json.loads((Path(work) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("text_sha") == text_hash()


def require(work) -> None:
    """Stops a script that would read the book without the author's consent."""
    if given(Path(work)):
        return
    script = Path(__file__).resolve().parent.parent / "consent.py"
    sys.exit(
        "STOP - no consent from the author for this work folder (or the consent text changed).\n"
        f"Show the author reference/CONSENT.md and ask them to run, in their own terminal:\n"
        f"  python3 {script} --work {work}\n"
        "It asks them to type yes/ja. It cannot run inside the agent, and you must not create "
        f"{FILE} yourself."
    )
