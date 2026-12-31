#!/usr/bin/env python3
"""XDP: package any book manuscript into X Article drafts. Standard library only. No network.

Commands:
  package         split a manuscript into sections and write one Article draft JSON per section
  check           verify the packaged drafts (structure, block types, key scan, optional review list)
  publish-drafts  dry run: list the Article drafts that would be created; never contacts X

XDP never posts, never publishes, and never opens a network connection. Creating drafts on X
is a separate, explicit step described in skills/xdp-publish/SKILL.md.
"""
import argparse
import datetime
import json
import os
import re
import sys
import zipfile

ALLOWED_BLOCKS = {
    "unstyled",
    "header-one",
    "header-two",
    "unordered-list-item",
    "ordered-list-item",
    "blockquote",
}

MANUSCRIPT_EXT = (".txt", ".md", ".docx")

# ---------------------------------------------------------------- key scan

B58 = "1-9A-HJ-NP-Za-km-z"
PATTERNS = [
    ("WIF private key", re.compile(r"(?<![%s])[5KL][%s]{50,51}(?![%s])" % (B58, B58, B58))),
    ("extended private key", re.compile(r"\b[xt]prv[%s]{100,112}\b" % B58)),
    ("64-hex private key", re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")),
    ("bech32 bitcoin address", re.compile(r"(?<![0-9A-Za-z])bc1[02-9ac-hj-np-z]{11,71}(?![0-9A-Za-z])", re.I)),
    ("base58 bitcoin address", re.compile(r"(?<![%s])[13][%s]{25,34}(?![%s])" % (B58, B58, B58))),
]
SEED_LABEL = re.compile(r"\b(seed phrase|recovery phrase|mnemonic|secret phrase|wallet seed)\b", re.I)
WORD = re.compile(r"[a-z]+")


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def scan_text(text):
    """Return findings as (line, kind). Never returns the matched secret."""
    found = []
    for kind, pat in PATTERNS:
        for m in pat.finditer(text):
            found.append((_line_of(text, m.start()), kind))
    for i, line in enumerate(text.split("\n"), 1):
        words = WORD.findall(line.lower())
        residue = re.sub(r"[\s,;0-9.)\-]+", "", line.lower())
        only_words = bool(residue) and residue.isalpha() and len(words) in (12, 15, 18, 21, 24)
        if only_words and all(3 <= len(w) <= 8 for w in words):
            found.append((i, "possible seed phrase"))
            continue
        lab = SEED_LABEL.search(line)
        if lab:
            tail = line[lab.end():]
            if re.match(r"\s*[:=\-]\s*((?:[a-z]+[\s,;]+){11,23}[a-z]+)\s*$", tail, re.I):
                found.append((i, "possible seed phrase"))
    return sorted(set(found))


def read_manuscript(path):
    """Read .txt, .md, or .docx (through its document XML) as plain text."""
    if path.lower().endswith(".docx"):
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
        xml = re.sub(r"<w:br[^>]*/>", "\n", xml)
        paras = []
        for p in re.findall(r"<w:p[ >].*?</w:p>|<w:p/>", xml, re.S):
            texts = re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, re.S)
            line = "".join(texts)
            line = (line.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                        .replace("&quot;", '"').replace("&apos;", "'"))
            paras.append(line)
        return "\n\n".join(paras)
    with open(path, encoding="utf-8") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def find_manuscript(project):
    mdir = os.path.join(project, "manuscript")
    if not os.path.isdir(mdir):
        raise XdpError("no manuscript/ folder in %s (or pass --manuscript FILE)" % project)
    files = sorted(n for n in os.listdir(mdir) if n.lower().endswith(MANUSCRIPT_EXT) and not n.startswith("."))
    txt = [n for n in files if not n.lower().endswith(".docx")]
    pick = txt or files
    if not pick:
        raise XdpError("no .txt, .md, or .docx manuscript in %s" % mdir)
    if len(pick) > 1:
        raise XdpError("more than one manuscript in %s: %s (pass --manuscript FILE)" % (mdir, ", ".join(pick)))
    return os.path.join(mdir, pick[0])


class XdpError(Exception):
    pass

# ---------------------------------------------------------------- metadata and review list


def load_meta(project, title=None, author=None):
    meta = {}
    path = os.path.join(project, "xdp.json")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            try:
                meta = json.load(f)
            except ValueError as e:
                raise XdpError("xdp.json is not valid JSON: %s" % e)
        if not isinstance(meta, dict):
            raise XdpError("xdp.json must be a JSON object")
    if title:
        meta["title"] = title
    if author:
        meta["author"] = author
    return meta


def read_review_list(project):
    """Optional REVIEW.md: numbered items, closed by adding [closed] on the same line."""
    path = os.path.join(project, "REVIEW.md")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read()
    items = []
    for m in re.finditer(r"^\s*(?:[-*]\s+)?(\d+)[.)]\s+(.+)$", text, re.M):
        closed = bool(re.search(r"\[x\]|\[closed\]|status:\s*closed", m.group(0), re.I))
        items.append({"number": int(m.group(1)), "title": m.group(2).strip(),
                      "status": "closed" if closed else "open"})
    return items


def release_gate(out_dir):
    """Optional RELEASE file in the output folder: one line 'YES YYYY-MM-DD'."""
    path = os.path.join(out_dir, "RELEASE")
    if not os.path.isfile(path):
        return None, "no RELEASE file (optional)"
    with open(path, encoding="utf-8") as f:
        lines = [l.strip() for l in f.read().splitlines() if l.strip()]
    m = re.fullmatch(r"YES\s+(\d{4}-\d{2}-\d{2})", lines[0]) if len(lines) == 1 else None
    if not m:
        return False, "RELEASE must contain the single line YES plus a date (YYYY-MM-DD)"
    try:
        datetime.date.fromisoformat(m.group(1))
    except ValueError:
        return False, "RELEASE date is not a valid date"
    return True, "RELEASE contains YES plus %s" % m.group(1)

# ---------------------------------------------------------------- splitting

CHAPTER_RE = re.compile(
    r"^(?:#{1,3}\s*)?(?:chapter|part)\s+(\d+|[ivxlcdm]+)\b\s*[:.\-\u2013\u2014]?\s*(.*)$", re.I)
MD_HEADING_RE = re.compile(r"^(#{1,2})\s+(.+?)\s*#*\s*$")
FRONT_LABELS = {
    "disclaimer", "dedication", "dedications", "acknowledgments", "acknowledgements",
    "introduction", "foreword", "prologue", "preface", "contents", "table of contents",
    "about the author", "epigraph", "copyright",
}


def slugify(s):
    s = s.lower().replace("\u2019", "").replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60].strip("-") or "section"


def _plain(line):
    return re.sub(r"^#{1,6}\s*", "", line.strip()).strip()


def _front_sections(front):
    """Split front matter at standalone labels such as Preface or Introduction."""
    sections = []
    current = {"kind": "front", "title": "Front Matter", "lines": []}
    for l in front:
        label = _plain(l)
        if label and label.lower().rstrip(":") in FRONT_LABELS and len(label) <= 40:
            if any(x.strip() for x in current["lines"]):
                sections.append(current)
            kind = "preface" if label.lower().rstrip(":") == "preface" else "front"
            current = {"kind": kind, "title": label.rstrip(":"), "lines": [label]}
            continue
        current["lines"].append(l)
    if any(x.strip() for x in current["lines"]):
        sections.append(current)
    if sections and sections[0]["title"] == "Front Matter":
        # Give untitled opening matter the title of its first short line, if it has one.
        first = next((x.strip() for x in sections[0]["lines"] if x.strip()), "")
        if first and len(first) <= 60 and not first.endswith((".", "!", "?")):
            sections[0]["title"] = _plain(first)
    return sections


def split_sections(text):
    lines = text.split("\n")
    is_chapter = [bool(CHAPTER_RE.match(l.strip())) and not l.strip().endswith((".", ",", ";")) for l in lines]
    heads = [i for i, c in enumerate(is_chapter) if c]
    mode = "chapter"
    if not heads:
        h1 = [i for i, l in enumerate(lines) if re.match(r"^#\s+\S", l)]
        h2 = [i for i, l in enumerate(lines) if re.match(r"^##\s+\S", l)]
        heads = h1 if len(h1) >= 2 else h2
        mode = "markdown"
    if not heads:
        if not any(l.strip() for l in lines):
            raise XdpError("the manuscript is empty")
        return [{"kind": "whole", "title": None, "lines": list(lines)}]
    headset = set(heads)
    sections = _front_sections(lines[:heads[0]])
    current = None
    n = 0
    for i in range(heads[0], len(lines)):
        l = lines[i]
        s = l.strip()
        if i in headset:
            n += 1
            if mode == "chapter":
                m = CHAPTER_RE.match(s)
                label = _plain(s)
                inline = m.group(2).strip()
                if inline:
                    label = label[:len(label) - len(inline)].rstrip(" :.-\u2013\u2014")
                current = {"kind": "chapter", "number": n, "label": label,
                           "title": inline or None, "lines": [label] + ([inline] if inline else []),
                           "title_lines": []}
            else:
                md = MD_HEADING_RE.match(s)
                title = md.group(2) if md else _plain(s)
                current = {"kind": "chapter", "number": n, "label": None, "title": title,
                           "lines": [title], "title_lines": []}
            sections.append(current)
            continue
        if current["title"] is None:
            if s:
                current["title_lines"].append(_plain(s))
            elif current["title_lines"]:
                current["title"] = " ".join(current["title_lines"])
        current["lines"].append(l)
    for s in sections:
        if s["kind"] == "chapter" and s["title"] is None:
            s["title"] = " ".join(s["title_lines"]) or s["label"] or ("Chapter %d" % s["number"])
    return sections


def section_filename(i, s):
    if s["kind"] == "chapter":
        base = slugify(s["title"])
        if base.startswith("chapter"):
            return "%02d-%s.md" % (i, base)
        return "%02d-chapter-%02d-%s.md" % (i, s["number"], base)
    if s["kind"] == "whole":
        return "%02d-%s.md" % (i, slugify(s["title"] or "manuscript"))
    return "%02d-%s.md" % (i, slugify(s["title"]))


def section_body(s):
    return "\n".join(l.rstrip() for l in s["lines"]).strip("\n") + "\n"


def article_title(meta, s):
    book = meta.get("title")
    if s["kind"] == "chapter":
        label = s.get("label") or ("Chapter %d" % s["number"])
        part = label if s["title"].lower().startswith(label.lower()) else (
            label if slugify(s["title"]) == slugify(label) else "%s: %s" % (label, s["title"]))
    else:
        part = s["title"] or "Manuscript"
    if book and slugify(book) == slugify(part):
        return book
    return "%s \u2014 %s" % (book, part) if book else part

# ---------------------------------------------------------------- blocks

UNORDERED = re.compile(r"^[-*\u2022]\s+(.+)$")
ORDERED = re.compile(r"^(\d{1,3})[.)]\s+(.+)$")
QUOTE = re.compile(r"^>\s?(.*)$")


def _is_heading(line, prev_blank, next_blank):
    s = line.strip()
    if not s or len(s) > 80 or not (prev_blank and next_blank):
        return False
    if UNORDERED.match(s) or ORDERED.match(s) or QUOTE.match(s):
        return False
    if s.endswith(":"):
        return True
    if s[-1] in ".!?,;":
        return False
    return s[0].isupper() or s[0].isdigit()


def to_blocks(s):
    lines = section_body(s).split("\n")
    blocks = []
    titles = list(s.get("title_lines", [])) if s["kind"] == "chapter" else []
    seen_title = 0
    head_done = False
    para = []

    def flush():
        if para:
            blocks.append(("unstyled", " ".join(para)))
            para.clear()

    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            flush()
            continue
        prev_blank = i == 0 or not lines[i - 1].strip()
        next_blank = i == len(lines) - 1 or not lines[i + 1].strip()
        plain = _plain(line)
        if s["kind"] == "chapter" and not head_done and s.get("label") and plain == s["label"]:
            flush()
            blocks.append(("header-one", plain))
            head_done = True
            continue
        if s["kind"] == "chapter" and not titles and s.get("label") and s["title"] and seen_title == 0                 and plain == s["title"]:
            flush()
            blocks.append(("header-one", plain))
            seen_title = 1
            continue
        if s["kind"] == "chapter" and seen_title < len(titles) and plain == titles[seen_title]:
            flush()
            blocks.append(("header-one", plain))
            seen_title += 1
            continue
        if s["kind"] == "chapter" and not head_done and s.get("label") is None and plain == s["title"]:
            flush()
            blocks.append(("header-one", plain))
            head_done = True
            continue
        if s["kind"] in ("front", "preface", "whole") and i == next((k for k, x in enumerate(lines) if x.strip()), -1) \
                and len(plain) <= 60 and not plain.endswith((".", "!", "?")):
            flush()
            blocks.append(("header-one", plain))
            continue
        md = MD_HEADING_RE.match(line) or re.match(r"^(#{3,6})\s+(.+)$", line)
        if md:
            flush()
            blocks.append(("header-two" if len(md.group(1)) > 1 else "header-one", md.group(2).strip()))
            continue
        q = QUOTE.match(line)
        if q:
            flush()
            if q.group(1).strip():
                blocks.append(("blockquote", q.group(1).strip()))
            continue
        if line.startswith("\u201c") and line.endswith("\u201d") and len(line) < 200 and prev_blank and next_blank:
            flush()
            blocks.append(("blockquote", line))
            continue
        m = UNORDERED.match(line)
        if m:
            flush()
            blocks.append(("unordered-list-item", m.group(1).strip()))
            continue
        if ORDERED.match(line):
            flush()
            blocks.append(("ordered-list-item", line))
            continue
        if _is_heading(line, prev_blank, next_blank):
            flush()
            blocks.append(("header-two", plain))
            continue
        para.append(plain if line.startswith("#") else line)
    flush()
    return blocks


def draftjs(blocks):
    out = []
    for n, (typ, text) in enumerate(blocks):
        if typ not in ALLOWED_BLOCKS:
            raise XdpError("disallowed block type: %s" % typ)
        out.append({
            "key": format(n + 1, "x"),
            "text": text,
            "type": typ,
            "depth": 0,
            "inlineStyleRanges": [],
            "entityRanges": [],
            "data": {},
        })
    return {"blocks": out, "entityMap": {}}

# ---------------------------------------------------------------- launch post


def x_length(text):
    """X counts most characters as 1 and characters above U+10FF as 2."""
    return sum(2 if ord(c) > 0x10FF else 1 for c in text)


def launch_post(meta, sections):
    if meta.get("launch_post"):
        return str(meta["launch_post"]).strip()
    title = meta.get("title") or "My book"
    chapters = [s for s in sections if s["kind"] == "chapter"]
    lines = [title]
    if meta.get("subtitle"):
        lines.append(str(meta["subtitle"]))
    lines.append("")
    if chapters:
        first = chapters[0]
        label = first.get("label") or "Part 1"
        t = first["title"]
        lines.append("%s%s Free to read, chapter by chapter." % (label, "" if slugify(t) == slugify(label) else ": " + t + "."))
    else:
        lines.append("Free to read.")
    if meta.get("author"):
        lines += ["", str(meta["author"])]
    text = "\n".join(lines)
    while x_length(text) >= 280 and len(lines) > 1:
        lines.pop(1 if len(lines) > 2 else 0)
        text = "\n".join(lines)
    return text

# ---------------------------------------------------------------- output helpers


def scan_outputs(manuscript, out_dir):
    findings = []
    if manuscript and os.path.isfile(manuscript):
        try:
            text = read_manuscript(manuscript)
        except (zipfile.BadZipFile, KeyError, OSError):
            text = ""
        findings += [(os.path.basename(manuscript), l, k) for l, k in scan_text(text)]
    if os.path.isdir(out_dir):
        for dirpath, _d, files in os.walk(out_dir):
            for name in sorted(files):
                if not name.lower().endswith((".md", ".json", ".txt")):
                    continue
                p = os.path.join(dirpath, name)
                with open(p, encoding="utf-8", errors="replace") as f:
                    findings += [(os.path.relpath(p, out_dir), l, k) for l, k in scan_text(f.read())]
    return findings


def report_findings(findings):
    for rel, line, kind in findings:
        print("KEY-LIKE STRING: %s at %s line %d (value withheld)" % (kind, rel, line))


def resolve(args):
    project = os.path.abspath(args.project)
    manuscript = os.path.abspath(args.manuscript) if args.manuscript else None
    out_dir = os.path.abspath(args.out) if args.out else os.path.join(project, "edition")
    return project, manuscript, out_dir

# ---------------------------------------------------------------- commands


def cmd_package(args):
    project, manuscript, out_dir = resolve(args)
    if manuscript is None:
        manuscript = find_manuscript(project)
    if not os.path.isfile(manuscript):
        raise XdpError("manuscript not found: %s" % manuscript)
    try:
        text = read_manuscript(manuscript)
    except (zipfile.BadZipFile, KeyError):
        raise XdpError("could not read manuscript (bad .docx?): %s" % manuscript)
    findings = [(os.path.basename(manuscript), l, k) for l, k in scan_text(text)]
    if findings and not args.allow_key_like:
        report_findings(findings)
        print("STOP: key-like string found. Nothing packaged. Remove it, or pass --allow-key-like if it is not a secret.")
        return 2
    meta = load_meta(project, args.title, args.author)
    sections = split_sections(text)
    if sections[0]["kind"] == "whole":
        sections[0]["title"] = meta.get("title") or "Manuscript"
    cdir = os.path.join(out_dir, "chapters")
    adir = os.path.join(out_dir, "articles")
    os.makedirs(cdir, exist_ok=True)
    os.makedirs(adir, exist_ok=True)
    for d, ext in ((cdir, ".md"), (adir, ".json")):
        for name in os.listdir(d):
            if name.endswith(ext):
                os.remove(os.path.join(d, name))

    rows = []
    used = set()
    for i, s in enumerate(sections):
        fname = section_filename(i, s)
        if fname in used:
            fname = "%s-%d.md" % (fname[:-3], i)
        used.add(fname)
        body = section_body(s)
        with open(os.path.join(cdir, fname), "w", encoding="utf-8") as f:
            f.write(body)
        blocks = to_blocks(s)
        title = article_title(meta, s)
        art = {"title": title, "content_state": draftjs(blocks)}
        jname = fname[:-3] + ".json"
        with open(os.path.join(adir, jname), "w", encoding="utf-8") as f:
            json.dump(art, f, ensure_ascii=False, indent=2)
            f.write("\n")
        rows.append({"file": fname, "article": jname, "title": title, "kind": s["kind"],
                     "chars": len(body.strip()), "words": len(body.split()), "blocks": len(blocks)})

    launch = launch_post(meta, sections)
    if x_length(launch) >= 280:
        raise XdpError("launch post is not under 280 characters; shorten launch_post in xdp.json")
    with open(os.path.join(out_dir, "launch-post.txt"), "w", encoding="utf-8") as f:
        f.write(launch + "\n")

    out_findings = scan_outputs(manuscript, out_dir)
    review = read_review_list(project)
    chapters = [r for r in rows if r["kind"] == "chapter"]
    total_chars = sum(r["chars"] for r in rows)
    total_words = sum(r["words"] for r in rows)

    out = ["# XDP package report: %s" % (meta.get("title") or os.path.basename(manuscript)), "",
           "**DRAFTS ONLY**", "",
           "Packaged locally by xdp.py package. No network calls. No X Article draft was created on X. Nothing was posted or published.", "",
           "## Counts", "",
           "- Chapters or parts: %d" % len(chapters),
           "- Section files: %d" % len(rows),
           "- Article draft JSON files: %d" % len(rows),
           "- Total characters: %d" % total_chars,
           "- Total words: %d" % total_words, "",
           "| File | Article title | Characters | Words | Blocks |", "|---|---|---:|---:|---:|"]
    for r in rows:
        out.append("| %s | %s | %d | %d | %d |" % (r["file"], r["title"].replace("|", "/"), r["chars"], r["words"], r["blocks"]))
    out.append("| **Total** | | **%d** | **%d** | **%d** |" % (total_chars, total_words, sum(r["blocks"] for r in rows)))
    out += ["", "## Launch post", "", "launch-post.txt, %d characters (limit 280)." % x_length(launch), "",
            "## Key scan", ""]
    if out_findings:
        out.append("%d key-like string(s) found (values withheld):" % len(out_findings))
        out += ["- %s at %s line %d" % (k, rel, l) for rel, l, k in out_findings]
    else:
        out.append("Clean. No WIF private key, extended private key, 64-hex private key, bitcoin address, or seed-phrase pattern found.")
    out += ["", "## Review list", ""]
    if review is None:
        out.append("No REVIEW.md in the project. Nothing to track.")
    elif not review:
        out.append("REVIEW.md has no numbered items.")
    else:
        for b in review:
            out.append("%d. %s Status: **%s**." % (b["number"], b["title"], b["status"].upper()))
    out += ["", "## Status", "", "DRAFTS ONLY. Not posted. Not published.", ""]
    with open(os.path.join(out_dir, "package-report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))

    print("Packaged %d section file(s) (%d chapter(s)) and %d Article draft JSON file(s) into %s" % (
        len(rows), len(chapters), len(rows), out_dir))
    print("Total: %d characters, %d words." % (total_chars, total_words))
    print("Launch post: %d characters." % x_length(launch))
    print("Key scan: %s" % ("clean." if not out_findings else "%d finding(s), see package-report.md" % len(out_findings)))
    if review:
        print("Open review items: %s" % (", ".join(str(b["number"]) for b in review if b["status"] == "open") or "none"))
    print("DRAFTS ONLY")
    return 0


def _load_articles(adir):
    arts = []
    if os.path.isdir(adir):
        for name in sorted(os.listdir(adir)):
            if name.endswith(".json"):
                arts.append((name, os.path.join(adir, name)))
    return arts


def cmd_check(args):
    project, manuscript, out_dir = resolve(args)
    if manuscript is None:
        try:
            manuscript = find_manuscript(project)
        except XdpError:
            manuscript = None
    problems = []
    arts = _load_articles(os.path.join(out_dir, "articles"))
    if not arts:
        problems.append("No Article drafts in %s. Run: xdp.py package" % os.path.join(out_dir, "articles"))
    for name, path in arts:
        try:
            with open(path, encoding="utf-8") as f:
                art = json.load(f)
            blocks = art["content_state"]["blocks"]
            if not isinstance(art.get("title"), str) or not art["title"].strip():
                problems.append("%s: missing title" % name)
            if not blocks:
                problems.append("%s: no blocks" % name)
            for b in blocks:
                if b.get("type") not in ALLOWED_BLOCKS:
                    problems.append("%s: disallowed block type %r" % (name, b.get("type")))
        except (ValueError, KeyError, TypeError) as e:
            problems.append("%s: unreadable Article draft (%s)" % (name, e))
    findings = scan_outputs(manuscript, out_dir)
    for rel, line, kind in findings:
        problems.append("Key-like string: %s at %s line %d (value withheld)" % (kind, rel, line))
    review = read_review_list(project)
    if review:
        for b in review:
            if b["status"] == "open":
                problems.append("Review item %d open: %s" % (b["number"], b["title"]))
    gate_ok, gate_msg = release_gate(out_dir)
    if gate_ok is False:
        problems.append("Release file invalid: %s" % gate_msg)
    print("XDP check")
    print("Article drafts: %d" % len(arts))
    print("Key scan: %s" % ("clean, zero key-like strings" if not findings else "%d finding(s)" % len(findings)))
    print("Release file: %s" % gate_msg)
    if problems:
        print("NOT READY. %d issue(s):" % len(problems))
        for p in problems:
            print(" - " + p)
        return 1
    print("All checks clear. DRAFTS ONLY.")
    return 0


def cmd_publish_drafts(args):
    project, manuscript, out_dir = resolve(args)
    if manuscript is None:
        try:
            manuscript = find_manuscript(project)
        except XdpError:
            manuscript = None
    arts = _load_articles(os.path.join(out_dir, "articles"))
    if not arts:
        print("No Article drafts packaged yet. Run: python3 scripts/xdp.py package")
        return 1
    findings = scan_outputs(manuscript, out_dir)
    review = read_review_list(project) or []
    open_b = [b for b in review if b["status"] == "open"]
    print("DRY RUN: publish-drafts. No network calls. X is not contacted. Nothing is created, posted, or published.")
    print("")
    for name, path in arts:
        with open(path, encoding="utf-8") as f:
            art = json.load(f)
        blocks = art["content_state"]["blocks"]
        chars = sum(len(b["text"]) for b in blocks)
        print("WOULD CREATE ARTICLE DRAFT: %s" % art["title"])
        print("  file: %s | blocks: %d | chars: %d" % (name, len(blocks), chars))
    print("")
    print("%d Article draft(s) listed." % len(arts))
    if findings:
        report_findings(findings)
        print("BLOCKED: key-like string present.")
    if open_b:
        print("Open REVIEW.md items: %s" % ", ".join(str(b["number"]) for b in open_b))
    print("DRAFTS ONLY")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="xdp", description="XDP: package any book into X Article drafts (drafts only, no network)")
    ap.add_argument("command", choices=["package", "check", "publish-drafts"])
    ap.add_argument("--project", default=".", help="book project folder holding manuscript/, optional xdp.json and REVIEW.md (default: current folder)")
    ap.add_argument("--manuscript", help="manuscript file (.txt, .md, or .docx); default: the single manuscript in PROJECT/manuscript/")
    ap.add_argument("--out", help="output folder (default: PROJECT/edition)")
    ap.add_argument("--title", help="book title (overrides xdp.json)")
    ap.add_argument("--author", help="author name for the launch post (overrides xdp.json)")
    ap.add_argument("--allow-key-like", action="store_true", help="package even if the key scan finds something (only if you confirmed it is not a secret)")
    args = ap.parse_args(argv)
    try:
        if args.command == "package":
            return cmd_package(args)
        if args.command == "check":
            return cmd_check(args)
        return cmd_publish_drafts(args)
    except XdpError as e:
        print("ERROR: %s" % e)
        return 1
    except OSError as e:
        print("ERROR: %s" % e.strerror)
        return 1


if __name__ == "__main__":
    sys.exit(main())
