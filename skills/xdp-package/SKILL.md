---
name: xdp-package
description: Package any book manuscript (.txt, .md, or .docx) into chapters and local X Article draft JSON with the XDP CLI. No network calls. Drafts only.
license: MIT
---

# xdp-package

Use this skill when someone wants to turn a book into X Article drafts so it can be shared openly, chapter by chapter, for free.

## Steps

1. Put the manuscript in `manuscript/` inside a project folder. Optionally add `xdp.json` with `title`, `subtitle`, and `author`.
2. Run: `python3 scripts/xdp.py package --project <folder>`
3. If it exits 2, a key-like string was found. Stop and report the file and line only. Never print, guess, or repeat the value.
4. Check the output in `<folder>/edition/`:
   - `chapters/` and `articles/` have the same number of files, one per section, in reading order.
   - Each Article JSON has `title` and `content_state` with `blocks` and `entityMap`, using only unstyled, header-one, header-two, unordered-list-item, ordered-list-item, and blockquote.
   - `launch-post.txt` is under 280 characters.
   - `package-report.md` lists the counts and says DRAFTS ONLY.
5. Run `python3 scripts/xdp.py check --project <folder>` and report the result.
6. Report the section count, chapter count, and any open `REVIEW.md` items to the user.

## Limits

- No network calls.
- Do not post to X. Do not create or publish an X Article from this skill.
- Do not close a REVIEW.md item on the user's behalf.
