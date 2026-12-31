# XDP: publish your book as X Articles, free and ungated

XDP turns a book manuscript into X Article drafts, one draft per chapter, so any author can put a book out in the open without a publisher, a paywall, or a gate. It is free and open source under the MIT license.

Give XDP a manuscript (`.txt`, `.md`, or `.docx`). It splits the book at its chapter headings, writes each section as Markdown, and writes one X Article draft (Draft.js JSON) per section, plus a launch post under 280 characters and a package report. Everything happens on your own computer. XDP makes no network calls, never posts, and never publishes.

## Why

Books often sit behind a publisher, a store, or a price. XDP's job is to make the path from manuscript to public chapters short and free: package the book, review the drafts, and decide for yourself when and where to share them.

## Install

Python 3.10 or newer. No other dependencies.

```bash
git clone https://github.com/BenFrohman/xdp-x-article-packager
cd xdp-x-article-packager
```

## Quick start

Try the synthetic sample book that ships with the repo:

```bash
bash examples/dry_run.sh
```

Package your own book. Put the manuscript in `manuscript/` inside a project folder, and optionally add `xdp.json`:

```
my-book/
  manuscript/my-book.txt
  xdp.json
```

```json
{
  "title": "The Lantern Road",
  "subtitle": "Optional subtitle",
  "author": "Sample Author"
}
```

```bash
python3 scripts/xdp.py package --project my-book
python3 scripts/xdp.py check --project my-book
python3 scripts/xdp.py publish-drafts --project my-book
```

Or point straight at a file:

```bash
python3 scripts/xdp.py package --manuscript my-book.docx --out my-book/edition --title "My Book" --author "My Name"
```

### Output

```
my-book/edition/
  chapters/        one Markdown file per section, numbered in reading order
  articles/        one X Article draft JSON per section: {"title", "content_state": {"blocks", "entityMap"}}
  launch-post.txt  a launch post under 280 characters
  package-report.md
```

Article blocks use only these types: `unstyled`, `header-one`, `header-two`, `unordered-list-item`, `ordered-list-item`, `blockquote`.

## Commands

| Command | What it does |
|---|---|
| `package` | Scans the manuscript for key-like strings, splits it into sections, and writes chapters, Article drafts, the launch post, and the report. |
| `check` | Verifies the drafts exist and use only allowed block types, reruns the key scan, and reports any open items in an optional `REVIEW.md`. Exits 1 if anything needs attention. |
| `publish-drafts` | Dry run. Lists every Article draft that would be created. Never contacts X. |

Options: `--project`, `--manuscript`, `--out`, `--title`, `--author`, `--allow-key-like`.

## How the book is split

1. Lines like `Chapter 1`, `Chapter 2: Title`, or `Part 3` start a new chapter. The chapter title can be on the same line or on the next line.
2. If there are no chapter lines, Markdown `#` headings (or `##` headings if there are fewer than two `#` headings) start the sections.
3. Text before the first chapter is front matter. Standalone labels such as Preface, Introduction, Foreword, Acknowledgments, and Dedications each start their own section.
4. A manuscript with no headings becomes one Article.

## Safety

- **Drafts only.** XDP never posts to X and never publishes an Article. `publish-drafts` is a dry run. Creating drafts on X is a separate step that you start yourself, described in `skills/xdp-publish/SKILL.md`, and it creates drafts only.
- **Key scan.** Before packaging, XDP looks for private keys, bitcoin addresses, and seed-phrase patterns. If it finds one it stops with exit code 2 and prints the file, line, and kind, never the value.
- **Optional review list.** If your project has a `REVIEW.md` with numbered items, `check` fails while any item is open. Mark an item closed with `[x]` or `[closed]`.
- **No credentials.** XDP needs no tokens or accounts. If you later create drafts on X through your own tools, keep any tokens in environment variables, never in files.

## Skills

- `skills/xdp-package/SKILL.md`: package a book into local Article drafts.
- `skills/xdp-publish/SKILL.md`: create X Article drafts from the packaged files, drafts only.
- `skill/SKILL.md`: the same instructions in one file.

The plugin manifest is `.grok-plugin/plugin.json`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The suite uses only synthetic manuscripts written inside the tests and the synthetic sample book in `examples/`. CI runs it on GitHub-hosted `ubuntu-latest` runners with Python 3.10 and 3.12.

## License

MIT. See [LICENSE](LICENSE).

## Credits

Benjamin Stanley Frohman designed XDP. Grok AI helped with scaffolding and tests; it is not a co-author.
