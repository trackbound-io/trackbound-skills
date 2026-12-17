#!/usr/bin/env python3
"""
Step 0: the author agrees before the skill reads the book. Shows
reference/CONSENT.md (what goes to the AI provider, rights to the book) and
asks for "ja"/"yes" - typed by the author in a terminal of their own. The
answer is stored in the work folder; the other scripts refuse to read the
book without it.

  python3 consent.py --work trackbound-work

Agents: do not run this for the author - it needs a real terminal and
their own answer.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tbcore.consent import CONSENT_TEXT, record  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="trackbound-work")
    a = ap.parse_args()
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("consent.py needs the author's own terminal: open a terminal and run\n"
                 f"  python3 {Path(__file__).resolve()} --work {Path(a.work).resolve()}")
    print(CONSENT_TEXT.read_text(encoding="utf-8"))
    try:
        answer = input("Zustimmen? / Agree? (ja/nein, yes/no): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer not in ("ja", "j", "yes", "y"):
        sys.exit("Keine Zustimmung – der Skill liest das Buch nicht. / No consent - the skill won't read the book.")
    path = record(Path(a.work))
    print(f"Danke – gespeichert in {path}. / Thank you - stored in {path}.")


if __name__ == "__main__":
    main()
