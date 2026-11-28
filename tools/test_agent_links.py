"""Small Git fixtures; no engine imports, network, or installed Python packages."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

from check_agent_links import check


class AgentLinks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def write(self, name, text="", tracked=True):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if tracked:
            subprocess.run(["git", "-C", str(self.root), "add", "-f", "--", name], check=True)
        return path

    def run_check(self, source="entry.md"):
        output = io.StringIO()
        code = check(self.root, (source,), output)
        return code, output.getvalue()

    def test_valid_relative_paths_directories_and_anchors(self):
        self.write("guide/entry.md", "# Local\n[self](#local) [page](../docs/page.md#hello-world)\n"
                   "[space](<../docs/a b.txt>) [encoded](../docs/a%20b.txt) [dir](../docs/) [root](..)\n")
        self.write("docs/page.md", "## Hello, world! ##\n")
        self.write("docs/a b.txt")
        code, output = self.run_check("guide/entry.md")
        self.assertEqual(code, 0, output)
        self.assertIn("6 checked, 0 skipped, 0 failed", output)

    def test_missing_target_then_fixed(self):
        self.write("entry.md", "# Entry\n[guide](missing.md)\n")
        code, output = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("FAIL entry.md:2: 'missing.md': missing or untracked target", output)
        self.write("missing.md", "# Guide\n")
        self.assertEqual(self.run_check()[0], 0)

    def test_linked_tracked_file_deletion_and_heading_change(self):
        self.write("entry.md", "[guide](guide.md#kept)\n")
        target = self.write("guide.md", "# Kept\n")
        target.unlink()
        self.assertIn("tracked target is missing", self.run_check()[1])
        self.write("guide.md", "# Renamed\n")
        code, output = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("'guide.md#kept': anchor not found", output)

    def test_examples_and_comments_do_not_create_links(self):
        self.write("entry.md", "```md\n[bad](a)\n```\n~~~~\n```\n[bad](b)\n~~~~\n"
                   "    [bad](c)\n\t[bad](d)\n`[bad](e)` and `` `[bad](f)` ``\n"
                   "<!--\n[bad](g)\n-->\n\\[literal](h)\n<!-- note --> [good](guide.md)\n")
        self.write("guide.md")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)
        self.assertIn("1 checked, 0 skipped, 0 failed", output)

    def test_skips_are_explicit_and_offline(self):
        self.write(".gitignore", "/work/\n")
        self.write("entry.md", "[scratch](work/missing.png) [web](https://example.invalid)\n"
                   "[mail](mailto:person@example.invalid) [cdn](//example.invalid/a)\n"
                   "[site](/somewhere) [image](image.png#view)\n")
        self.write("image.png")
        code, output = self.run_check()
        self.assertEqual(code, 0, output)
        self.assertIn("0 checked, 6 skipped, 0 failed", output)
        self.assertIn("SKIP entry.md:1: 'work/missing.png': ignored, untracked output", output)
        self.assertIn("no network check", output)
        self.assertIn("path exists; anchors supported only in Markdown", output)

    def test_comment_tokens_in_examples_do_not_hide_prose_links(self):
        self.write("entry.md", "```html\n<!-- example\n```\n[bad](missing.md)\n-->\n")
        self.assertIn("FAIL entry.md:4: 'missing.md'", self.run_check()[1])
        self.write("entry.md", "`<!--` [bad](missing.md) `-->`\n")
        self.assertEqual(self.run_check()[0], 1)
        self.write("entry.md", "    <!-- example\n[bad](missing.md)\n-->\n")
        self.assertIn("FAIL entry.md:2: 'missing.md'", self.run_check()[1])

    def test_existing_untracked_file_does_not_hide_broken_checkout(self):
        self.write("entry.md", "[guide](local.md)\n")
        self.write("local.md", tracked=False)
        self.assertEqual(self.run_check()[0], 1)

    def test_tracked_files_win_over_ignore_rules(self):
        self.write(".gitignore", "/outputs/\n")
        self.write("entry.md", "[fixture](outputs/retained.txt)\n")
        target = self.write("outputs/retained.txt")
        self.assertEqual(self.run_check()[0], 0)
        target.unlink()
        self.assertEqual(self.run_check()[0], 1)

    def test_plain_heading_duplicates_and_fenced_heading(self):
        self.write("entry.md", "[second](guide.md#repeat-1)\n")
        self.write("guide.md", "# Repeat\n```md\n# Fake\n```\n# Repeat\n")
        self.assertEqual(self.run_check()[0], 0)
        self.write("entry.md", "[fake](guide.md#fake)\n")
        self.assertEqual(self.run_check()[0], 1)
        self.write("entry.md", "[setext](guide.md#title)\n")
        self.write("guide.md", "Title\n=====\n")
        self.assertIn("plain ATX headings", self.run_check()[1])

    def test_outside_target_and_missing_scope_are_failures(self):
        self.assertIn("scoped document must exist and be tracked", self.run_check()[1])
        self.write("entry.md", "[outside](../outside.md)\n")
        code, output = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("target escapes repository", output)

    def test_default_output_uses_current_stdout(self):
        self.write("entry.md")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(check(self.root, ("entry.md",)), 0)
        self.assertIn("Agent links: PASS", output.getvalue())


if __name__ == "__main__":
    unittest.main()
