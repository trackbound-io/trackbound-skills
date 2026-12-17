# Trackbound book import (skill)

Turns your own guidebook – an EPUB or a PDF plus your GPX/KML/KMZ tracks – into a **Trackbound ZIP** that you import in the [Trackbound](https://trackbound.io) studio („Export & Import“). It is an agent skill: an AI coding agent on your computer follows `SKILL.md`, runs the scripts and asks you about structure. Your book text is copied, never rewritten.

**Deutsch:** Dieser Skill macht aus deinem eigenen Reiseführer (EPUB oder PDF) und deinen GPX/KML-Tracks ein Trackbound-ZIP für den Import im Studio. Ein KI-Agent auf deinem Rechner führt die Schritte aus und fragt dich, wo die Struktur nicht eindeutig ist. Dein Text wird kopiert, nie umgeschrieben.

## What you need

- Your EPUB **without DRM** (exported from Kindle Create, Vellum, InDesign or calibre from your own source file) – or your PDF **with a text layer** (exported from your layout program, not scanned). The EPUB usually gives the cleaner result.
- Your track files (GPX, KML or KMZ; a folder or ZIP).
- Python 3.10 or newer. For a PDF also [PyMuPDF](https://pypi.org/project/PyMuPDF/): the agent installs it on the first run (with [uv](https://docs.astral.sh/uv/) into its own environment, or with pip into a virtual environment). EPUB needs no extra packages.
- An AI agent that can run local commands and read skills: Claude Code, Codex CLI, Gemini CLI or a similar tool.

## Install

With the [skills CLI](https://github.com/vercel-labs/skills) – it copies the skill into the skills folder of the agents you choose (Claude Code, Codex, Cursor, Gemini CLI …):

```
npx skills add https://github.com/trackbound-io/trackbound-skills --skill trackbound-book-import
```

Add `-g` to install it for all your projects instead of the current folder. The CLI only copies files; PyMuPDF for PDFs is installed by the agent on the first PDF run.

Without the CLI, copy the folder `skills/trackbound-book-import` by hand:

| Agent                                  | Folder                                                                                                                         |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Claude Code                            | `~/.claude/skills/` (all projects) or `.claude/skills/` in your project                                                        |
| other agents (Codex CLI, Gemini CLI …) | the skills folder named in the agent's documentation – or simply tell the agent: "read `SKILL.md` in `<folder>` and follow it" |

Then start the agent in a folder with your book and tracks and say e.g. _"Make a Trackbound ZIP from my book."_

## Try it first

`python3 tests/make_sample_book.py sample` writes a made-up book with tracks into `sample/`. Run the skill on it to see how your agent handles it.

## Consent first

Before the skill reads your book, you agree to [`reference/CONSENT.md`](reference/CONSENT.md) yourself, in your own terminal: `python3 scripts/consent.py --work trackbound-work` (the agent will ask you to). Without it, the scripts don't read the book.

## Privacy

The scripts read your book on your computer. The agent sends what it reads (the inventory, single paragraphs, its plan) to the AI provider you use, under that provider's terms. Trackbound receives nothing until you import the ZIP yourself.

## Result

`trackbound-out/<book>.zip` – import it in the studio, check price, categories and samples, then publish (Trackbound loads the road data for every track when you publish). The format is documented in `reference/format/FORMAT.md`.

## License

MIT (see `LICENSE`). "Trackbound" is a trademark of its owner; the license covers the code and documentation, not the name.
