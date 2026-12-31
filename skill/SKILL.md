---
name: xdp
description: Package any book manuscript into X Article drafts with the XDP CLI, free and ungated, and create those drafts on X only when the user asks. Drafts only; never posts and never publishes.
license: MIT
---

# XDP

XDP lets anyone turn a book into X Article drafts, one per chapter, so the book can be shared openly without a publisher, a paywall, or a gate.

The CLI is `scripts/xdp.py` (Python 3.9+, standard library only, no network).

## Package

1. Put the manuscript (`.txt`, `.md`, or `.docx`) in `manuscript/` inside a project folder, optionally with `xdp.json` (`title`, `subtitle`, `author`).
2. Run `python3 scripts/xdp.py package --project <folder>`. Exit code 2 means a key-like string was found: report the file and line only, never the value.
3. Run `python3 scripts/xdp.py check --project <folder>` and report the result, including any open `REVIEW.md` items.
4. Output lands in `<folder>/edition/`: `chapters/`, `articles/` (X Article draft JSON), `launch-post.txt`, and `package-report.md`.

## Drafts on X

1. Run `python3 scripts/xdp.py publish-drafts --project <folder>` (dry run) and show the user the list.
2. Only if the user asks and agrees, create each file in `edition/articles/` as an X Article draft on the user's signed-in account, in file order, and save the draft ids to `edition/drafts.json`.

## Never

- Never post to X or publish a draft.
- Never post the launch post without the user's approval of the exact text.
- Never close a REVIEW.md item on the user's behalf.
