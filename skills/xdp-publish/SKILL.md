---
name: xdp-publish
description: Create X Article drafts from XDP-packaged chapters on the user's signed-in X account, only when the user asks. Never posts and never publishes.
license: MIT
---

# xdp-publish

Use this skill when the user asks to send their packaged book chapters to X as Article drafts.

## Check first

1. Run `python3 scripts/xdp.py check --project <folder>` and `python3 scripts/xdp.py publish-drafts --project <folder>`.
2. If `check` reports a key-like string, stop and report the location only.
3. If `check` reports open REVIEW.md items, stop and tell the user which ones are open. Let the user decide.
4. If `edition/articles/` is missing, run the xdp-package skill first.
5. Show the user the dry-run list and get their go-ahead before creating any draft.

## When the checks are clear and the user agrees

- Use the user's signed-in X account only.
- Create each file in `edition/articles/` as an X Article draft, in file order.
- Save the returned draft ids to `edition/drafts.json`.
- Report the draft ids to the user.

## Never

- Never post to X.
- Never publish a draft. Publishing is the user's own action.
- Never post the launch post. Any X post needs the user's separate approval of the exact text.
