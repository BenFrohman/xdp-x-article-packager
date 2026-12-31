import contextlib
import glob
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import xdp  # noqa: E402

ALLOWED = {"unstyled", "header-one", "header-two", "unordered-list-item", "ordered-list-item", "blockquote"}
SAMPLE = os.path.join(ROOT, "examples", "sample-book")

BOOK = """Preface

A synthetic preface.

Chapter 1
The First Lantern

Once there was a road with no lamps.

- Carry a light
- Share the light

Chapter 2: The Second Lantern

The road grew longer.

Along the Road

> A lantern is only useful if someone can see it.

1. Walk
2. Look back

Chapter 3

The Last Lantern

Done.
"""


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = xdp.main(list(argv))
    return code, buf.getvalue()


class NoNetwork:
    def __enter__(self):
        self.orig = socket.socket
        self.orig_cc = socket.create_connection

        def boom(*a, **k):
            raise AssertionError("network call attempted")
        socket.socket = boom
        socket.create_connection = boom
        return self

    def __exit__(self, *exc):
        socket.socket = self.orig
        socket.create_connection = self.orig_cc


class Project(unittest.TestCase):
    text = BOOK
    meta = {"title": "The Lantern Road", "author": "Sample Author"}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.project = os.path.join(self.tmp, "book")
        os.makedirs(os.path.join(self.project, "manuscript"))
        self.ms = os.path.join(self.project, "manuscript", "book.txt")
        with open(self.ms, "w", encoding="utf-8") as f:
            f.write(self.text)
        if self.meta is not None:
            with open(os.path.join(self.project, "xdp.json"), "w", encoding="utf-8") as f:
                json.dump(self.meta, f)
        self.edition = os.path.join(self.project, "edition")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def articles(self):
        out = []
        for p in sorted(glob.glob(os.path.join(self.edition, "articles", "*.json"))):
            with open(p, encoding="utf-8") as f:
                out.append((os.path.basename(p), json.load(f)))
        return out


class TestPackage(Project):
    def test_splits_front_matter_and_chapters(self):
        with NoNetwork():
            code, out = run("package", "--project", self.project)
        self.assertEqual(code, 0, out)
        names = [n for n, _a in self.articles()]
        self.assertEqual(names, [
            "00-preface.json",
            "01-chapter-01-the-first-lantern.json",
            "02-chapter-02-the-second-lantern.json",
            "03-chapter-03-the-last-lantern.json",
        ])
        self.assertEqual(len(os.listdir(os.path.join(self.edition, "chapters"))), 4)
        self.assertIn("3 chapter(s)", out)
        self.assertIn("DRAFTS ONLY", out)

    def test_article_titles_and_block_types(self):
        run("package", "--project", self.project)
        arts = dict(self.articles())
        self.assertEqual(arts["01-chapter-01-the-first-lantern.json"]["title"],
                         "The Lantern Road \u2014 Chapter 1: The First Lantern")
        self.assertEqual(arts["02-chapter-02-the-second-lantern.json"]["title"],
                         "The Lantern Road \u2014 Chapter 2: The Second Lantern")
        types = set()
        for _n, art in arts.items():
            cs = art["content_state"]
            self.assertEqual(cs["entityMap"], {})
            self.assertGreater(len(cs["blocks"]), 0)
            for b in cs["blocks"]:
                self.assertIn(b["type"], ALLOWED)
                types.add(b["type"])
                for key in ("key", "text", "depth", "inlineStyleRanges", "entityRanges", "data"):
                    self.assertIn(key, b)
        self.assertEqual(types, ALLOWED)

    def test_inline_and_separate_chapter_titles_are_headings(self):
        run("package", "--project", self.project)
        arts = dict(self.articles())
        for name, title in (("02-chapter-02-the-second-lantern.json", "The Second Lantern"),
                            ("03-chapter-03-the-last-lantern.json", "The Last Lantern")):
            heads = [b["text"] for b in arts[name]["content_state"]["blocks"] if b["type"] == "header-one"]
            self.assertIn(title, heads)

    def test_launch_post_under_280_and_names_chapter_1(self):
        run("package", "--project", self.project)
        with open(os.path.join(self.edition, "launch-post.txt"), encoding="utf-8") as f:
            text = f.read().strip()
        self.assertLess(xdp.x_length(text), 280)
        self.assertIn("The Lantern Road", text)
        self.assertIn("Chapter 1", text)
        self.assertIn("Sample Author", text)

    def test_report_counts_and_drafts_only(self):
        run("package", "--project", self.project)
        with open(os.path.join(self.edition, "package-report.md"), encoding="utf-8") as f:
            rep = f.read()
        self.assertIn("DRAFTS ONLY", rep)
        self.assertIn("Chapters or parts: 3", rep)
        self.assertIn("Section files: 4", rep)
        self.assertIn("Clean.", rep)

    def test_rerun_replaces_stale_outputs(self):
        run("package", "--project", self.project)
        stale = os.path.join(self.edition, "articles", "99-stale.json")
        with open(stale, "w") as f:
            f.write("{}")
        run("package", "--project", self.project)
        self.assertFalse(os.path.exists(stale))
        self.assertEqual(len(self.articles()), 4)

    def test_custom_out_dir_and_title_flags(self):
        out_dir = os.path.join(self.tmp, "elsewhere")
        code, out = run("package", "--project", self.project, "--out", out_dir, "--title", "Other Title")
        self.assertEqual(code, 0, out)
        with open(os.path.join(out_dir, "articles", "01-chapter-01-the-first-lantern.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["title"].startswith("Other Title"))
        self.assertFalse(os.path.exists(self.edition))

    def test_shipped_sample_book(self):
        dst = os.path.join(self.tmp, "sample")
        shutil.copytree(SAMPLE, dst)
        with NoNetwork():
            code, out = run("package", "--project", dst)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(glob.glob(os.path.join(dst, "edition", "articles", "*.json"))), 5)
        code, out = run("check", "--project", dst)
        self.assertEqual(code, 0, out)


class TestNoMetadata(Project):
    meta = None

    def test_titles_without_book_title(self):
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 0, out)
        arts = dict(self.articles())
        self.assertEqual(arts["01-chapter-01-the-first-lantern.json"]["title"], "Chapter 1: The First Lantern")


class TestMarkdown(Project):
    text = "# The Glass Orchard\n\nIntro line.\n\n## Seeds\n\nText one.\n\n### A note\n\n- a\n- b\n\n## Roots\n\nText two.\n"
    meta = {"title": "The Glass Orchard"}

    def test_markdown_headings_split_sections(self):
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 0, out)
        arts = self.articles()
        self.assertEqual([a["title"] for _n, a in arts],
                         ["The Glass Orchard",
                          "The Glass Orchard \u2014 Chapter 1: Seeds",
                          "The Glass Orchard \u2014 Chapter 2: Roots"])
        blocks = [(b["type"], b["text"]) for b in arts[1][1]["content_state"]["blocks"]]
        self.assertIn(("header-two", "A note"), blocks)
        self.assertIn(("unordered-list-item", "a"), blocks)


class TestDocx(Project):
    def test_docx_manuscript(self):
        os.remove(self.ms)
        paras = ["Chapter 1", "Paper Boats", "We folded paper boats.", "Chapter 2", "The River", "The river carried them."]
        body = "".join("<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % t for t in paras)
        with zipfile.ZipFile(os.path.join(self.project, "manuscript", "book.docx"), "w") as z:
            z.writestr("word/document.xml",
                       '<?xml version="1.0"?><w:document xmlns:w="x"><w:body>' + body + "</w:body></w:document>")
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 0, out)
        self.assertEqual([n for n, _a in self.articles()],
                         ["00-chapter-01-paper-boats.json", "01-chapter-02-the-river.json"])


class TestWholeManuscript(Project):
    text = "Just a short essay.\n\nWith two paragraphs and no headings.\n"
    meta = {"title": "Short Essay"}

    def test_no_headings_is_one_article(self):
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 0, out)
        arts = self.articles()
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0][1]["title"], "Short Essay")


class TestErrors(Project):
    def test_missing_manuscript_folder(self):
        code, out = run("package", "--project", os.path.join(self.tmp, "nowhere"))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)

    def test_two_manuscripts_need_flag(self):
        with open(os.path.join(self.project, "manuscript", "other.md"), "w") as f:
            f.write("Chapter 1\nX\n")
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("--manuscript", out)
        code, out = run("package", "--project", self.project, "--manuscript", self.ms)
        self.assertEqual(code, 0, out)

    def test_empty_manuscript(self):
        with open(self.ms, "w") as f:
            f.write("\n\n")
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("empty", out)

    def test_bad_metadata_json(self):
        with open(os.path.join(self.project, "xdp.json"), "w") as f:
            f.write("{not json")
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", out)


class TestKeyScan(Project):
    def _append(self, value):
        with open(self.ms, "a", encoding="utf-8") as f:
            f.write("\n" + value + "\n")

    def test_hex_key_stops_package_and_withholds_value(self):
        fake = "ab" * 32  # synthetic 64-hex string, not a real key
        self._append(fake)
        code, out = run("package", "--project", self.project)
        self.assertEqual(code, 2)
        self.assertIn("64-hex private key", out)
        self.assertNotIn(fake, out)
        self.assertFalse(os.path.isdir(self.edition))

    def test_allow_key_like_packages_but_reports(self):
        self._append("cd" * 32)
        code, out = run("package", "--project", self.project, "--allow-key-like")
        self.assertEqual(code, 0, out)
        self.assertIn("finding(s)", out)
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("Key-like string", out)

    def test_address_and_wif_detected(self):
        addr = "1" + "A" * 30  # synthetic base58-shaped string
        wif = "K" + "B" * 50  # synthetic WIF-shaped string
        bech = "bc1" + "q" * 38
        for v, kind in ((addr, "base58 bitcoin address"), (wif, "WIF private key"), (bech, "bech32 bitcoin address")):
            self.assertIn(kind, [k for _l, k in xdp.scan_text(v)])

    def test_seed_phrase_detected(self):
        self.assertIn("possible seed phrase", [k for _l, k in xdp.scan_text(" ".join(["apple"] * 12))])
        self.assertIn("possible seed phrase",
                      [k for _l, k in xdp.scan_text("seed phrase: " + " ".join(["apple"] * 24))])

    def test_prose_about_seed_phrases_not_flagged(self):
        line = "A seed phrase is a list of words that restores a wallet, so keep it secret."
        self.assertEqual(xdp.scan_text(line), [])


class TestCheckAndDryRun(Project):
    def test_check_before_package_fails(self):
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("No Article drafts", out)

    def test_check_passes_after_package(self):
        run("package", "--project", self.project)
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 0, out)
        self.assertIn("All checks clear", out)

    def test_check_fails_on_tampered_block_type(self):
        run("package", "--project", self.project)
        p = os.path.join(self.edition, "articles", "00-preface.json")
        with open(p, encoding="utf-8") as f:
            art = json.load(f)
        art["content_state"]["blocks"][0]["type"] = "atomic"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(art, f)
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("disallowed block type", out)

    def test_review_list_open_item_fails_check_until_closed(self):
        run("package", "--project", self.project)
        review = os.path.join(self.project, "REVIEW.md")
        with open(review, "w") as f:
            f.write("# Review\n\n1. Add sources for the dates.\n2. [x] Caption the pictures.\n")
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("Review item 1 open", out)
        self.assertNotIn("Review item 2 open", out)
        code, out = run("publish-drafts", "--project", self.project)
        self.assertIn("Open REVIEW.md items: 1", out)
        with open(review, "w") as f:
            f.write("1. Add sources for the dates. [closed]\n2. [x] Caption the pictures.\n")
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 0, out)

    def test_invalid_release_file_fails_check(self):
        run("package", "--project", self.project)
        with open(os.path.join(self.edition, "RELEASE"), "w") as f:
            f.write("MAYBE\n")
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 1)
        with open(os.path.join(self.edition, "RELEASE"), "w") as f:
            f.write("YES 2026-12-31\n")
        code, out = run("check", "--project", self.project)
        self.assertEqual(code, 0, out)

    def test_publish_drafts_is_dry_run_without_network(self):
        run("package", "--project", self.project)
        with NoNetwork():
            code, out = run("publish-drafts", "--project", self.project)
        self.assertEqual(code, 0, out)
        self.assertIn("DRY RUN", out)
        self.assertEqual(out.count("WOULD CREATE ARTICLE DRAFT"), 4)
        self.assertIn("DRAFTS ONLY", out)
        self.assertFalse(os.path.exists(os.path.join(self.edition, "drafts.json")))

    def test_publish_drafts_before_package(self):
        code, out = run("publish-drafts", "--project", self.project)
        self.assertEqual(code, 1)
        self.assertIn("No Article drafts", out)

    def test_cli_has_no_network_imports(self):
        with open(os.path.join(ROOT, "scripts", "xdp.py"), encoding="utf-8") as f:
            src = f.read()
        for mod in ("socket", "urllib", "http.client", "requests"):
            self.assertNotIn("import " + mod, src)


if __name__ == "__main__":
    unittest.main()
