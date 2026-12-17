# Trackbound skills for authors

Agent skills that help guidebook authors bring their books to [Trackbound](https://trackbound.io). They run locally with an AI coding agent (Claude Code, Codex CLI, Gemini CLI …) and plain Python 3.

| Skill                                                   | What it does                                                                      |
| ------------------------------------------------------- | --------------------------------------------------------------------------------- |
| [trackbound-book-import](skills/trackbound-book-import) | your book (EPUB or PDF) + GPX/KML tracks → a Trackbound ZIP for the studio import |

Install a skill with the [skills CLI](https://github.com/vercel-labs/skills) (it asks which agents to install for):

```
npx skills add https://github.com/trackbound-io/trackbound-skills --skill trackbound-book-import
```

Each skill folder has its own README (install, consent, privacy) and a copy of the Trackbound ZIP format in `reference/format/`.

This repository is published from Trackbound's main repository; please open issues here, changes are made there.

License: MIT. "Trackbound" is a trademark of its owner.
