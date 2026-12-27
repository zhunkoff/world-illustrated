"""Regression checks for the reproducibility comparisons."""

from pathlib import Path
from hashlib import sha256
import shutil
import tempfile
import unittest
from unittest.mock import call, patch

from scripts import check_reproducibility as repro, stylesheet
from scripts.check_reproducibility import check_css_changes, inventory, require_changes


class ReproducibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.before = self.root / "before"
        self.after = self.root / "after"
        self.old_css = stylesheet.versioned_path(sha256(b"old").hexdigest())
        self.new_css = stylesheet.versioned_path(sha256(b"new").hexdigest())
        for directory in (self.before, self.after):
            (directory / "assets").mkdir(parents=True)
            path, data = (self.old_css, b"old") if directory == self.before else (self.new_css, b"new")
            (directory / path).write_bytes(data)
            (directory / "index.html").write_text(f'<link rel="stylesheet" href="/{path}">')

    def test_inventory_and_hash_differences(self):
        before, after = inventory(self.before), inventory(self.after)
        check_css_changes(self.before, self.after, before, after)
        with self.assertRaisesRegex(ValueError, r"assets/site\."):
            require_changes(before, after, set(), "Unchanged build")
        with self.assertRaisesRegex(ValueError, "expected changes missing.*index.html"):
            require_changes(before, before, {"index.html"}, "Missing change")
        (self.after / "index.html").rename(self.after / "other.html")
        with self.assertRaisesRegex(ValueError, "different file inventories") as error:
            require_changes(before, inventory(self.after), set(), "Missing and added paths")
        self.assertIn("index.html", str(error.exception))
        self.assertIn("other.html", str(error.exception))

    def test_versioned_stylesheet_href_is_the_only_allowed_html_change(self):
        before, after = inventory(self.before), inventory(self.after)
        (self.after / "index.html").write_bytes((self.before / "index.html").read_bytes())
        with self.assertRaisesRegex(ValueError, "unexpected HTML difference in index.html"):
            check_css_changes(self.before, self.after, before, inventory(self.after))
        (self.after / "index.html").write_text(f'<link rel="stylesheet" href="/{self.new_css}">')
        with (self.after / "index.html").open("a") as html:
            html.write("Unexpected content")
        with self.assertRaisesRegex(ValueError, "unexpected HTML difference in index.html"):
            check_css_changes(self.before, self.after, before, inventory(self.after))

    def test_unversioned_stylesheet_reference_is_rejected(self):
        (self.before / "index.html").write_text('<link rel="stylesheet" href="/assets/site.css">')
        with self.assertRaisesRegex(ValueError, "expected one versioned stylesheet URL in index.html"):
            check_css_changes(self.before, self.after, inventory(self.before), inventory(self.after))

    def test_css_change_rejects_retaining_old_version_in_build(self):
        shutil.copyfile(self.before / self.old_css, self.after / self.old_css)
        with self.assertRaisesRegex(ValueError, "exactly one active content-addressed stylesheet"):
            check_css_changes(self.before, self.after, inventory(self.before), inventory(self.after))

    def test_material_edit_does_not_depend_on_the_original_drawing(self):
        source = self.root / "materials" / "new-guide" / "guide.tex"
        source.parent.mkdir(parents=True)
        original = r"\definecolor{custom}{HTML}{902D48}" + "\n"
        source.write_text(original, encoding="utf-8")
        repro.edit_material(self.root, "new-guide")
        modified = source.read_text(encoding="utf-8")
        self.assertIn(r"\AddToHook{shipout/foreground}", modified)
        self.assertTrue(modified.endswith(original))

    def test_preview_html_must_also_be_reproducible(self):
        (self.after / self.new_css).unlink()
        shutil.copyfile(self.before / self.old_css, self.after / self.old_css)
        (self.after / "index.html").write_text(f'<link rel="stylesheet" href="/preview/{self.old_css}">')
        repeated = self.root / "repeated"
        shutil.copytree(self.after, repeated)
        baseline = inventory(self.before)
        expected_calls = [call(self.root / "preview", "/preview"),
                          call(self.root / "preview-independent", "/preview")]
        with patch.object(repro, "clean_build", side_effect=[self.after, repeated]) as build:
            repro.check_preview(self.root, baseline)
            self.assertEqual(build.call_args_list, expected_calls)

        with (repeated / "index.html").open("a") as html:
            html.write("<!-- variable preview-only data -->")
        with patch.object(repro, "clean_build", side_effect=[self.after, repeated]):
            with self.assertRaisesRegex(ValueError, "Independent preview build") as error:
                repro.check_preview(self.root, baseline)
        self.assertIn("index.html", str(error.exception))


if __name__ == "__main__":
    unittest.main()
