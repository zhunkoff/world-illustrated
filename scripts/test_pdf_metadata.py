"""Test declared PDF identity and dates, including actual LuaLaTeX output."""

from dataclasses import replace
from datetime import date
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID, uuid5

from scripts import site


# The first pair is the published right-triangle identity from run 51781526991.
DOCUMENTS = {
    "en": UUID("c568bec8-0dcc-423e-8577-ee89df06fe3b"),
    "ru": UUID("8a8a9e48-8df7-40f5-8b84-38831688618e"),
}
PUBLICATION = date(2026, 12, 24)
UPDATE = date(2026, 12, 25)


class MaterialMetadataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "materials" / "example"
        self.source.mkdir(parents=True)
        (self.source / "guide.tex").write_text("", encoding="utf-8")
        self.metadata = f'''publication_date = 2026-12-24

[en]
pdf_document_id = "{DOCUMENTS['en']}"
title = "Example"
description = "An example guide"
alt = "Diagram"

[ru]
pdf_document_id = "{DOCUMENTS['ru']}"
title = "Пример"
description = "Пример справочника"
alt = "Схема"

[[sources]]
url = "https://example.com/"
en = "Example source"
ru = "Пример источника"
'''

    def read(self, metadata: str):
        (self.source / "guide.toml").write_text(metadata, encoding="utf-8")
        with patch.object(site, "ROOT", self.root):
            return site.read_guides()[0]

    def test_published_identity_is_preserved_across_rename(self):
        guide = self.read(self.metadata)
        self.assertEqual(guide.document_ids, DOCUMENTS)
        renamed = self.source.with_name("renamed")
        self.source.rename(renamed)
        self.source = renamed
        changed = self.read(self.metadata.replace('title = "Example"', 'title = "Changed title"'))
        for language, document in DOCUMENTS.items():
            self.assertEqual(site.document_id(guide, language), document)
            self.assertEqual(site.document_id(changed, language), document)

    def test_document_ids_are_required_valid_and_unique(self):
        for metadata, error in (
            (self.metadata.replace(f'pdf_document_id = "{DOCUMENTS["en"]}"\n', ""), "pdf_document_id"),
            (self.metadata.replace(str(DOCUMENTS["en"]), "invalid"), "pdf_document_id must be a UUID"),
            (self.metadata.replace(str(DOCUMENTS["ru"]), str(DOCUMENTS["en"])), "duplicate pdf_document_id"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.read(metadata)
        other = self.source.with_name("other")
        shutil.copytree(self.source, other)
        (other / "guide.toml").write_text(self.metadata, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate pdf_document_id"):
            self.read(self.metadata)

    def test_artwork_orientation_matches_guide_metadata(self):
        guide = self.read(self.metadata)
        svg = self.source / "preview.svg"
        portrait = ("595.276", "841.89")
        landscape = ("841.89", "595.276")
        for page_size, rotation, is_landscape in (
            (portrait, 0, False), (portrait, 180, False),
            (portrait, 90, True), (portrait, 270, True),
            (landscape, 0, True), (landscape, 180, True),
            (landscape, 90, False), (landscape, 270, False),
        ):
            width, height = landscape if is_landscape else portrait
            svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
                           '<path d="M0 0L1 1"/></svg>', encoding="utf-8")
            info = f"Pages: 1\nPage size: {page_size[0]} x {page_size[1]} pts (A4)\nPage rot: {rotation}\n"
            with (self.subTest(page_size=page_size, rotation=rotation),
                  patch.object(site, "command", return_value=info), patch.object(site, "check_pdf_metadata")):
                site.check_artwork(Path("example.pdf"), svg, replace(guide, landscape=is_landscape), "en")
                with self.assertRaisesRegex(ValueError, "orientation must match landscape"):
                    site.check_artwork(Path("example.pdf"), svg, replace(guide, landscape=not is_landscape), "en")

    def test_artwork_preview_ratio_matches_card(self):
        guide = self.read(self.metadata)
        svg = self.source / "preview.svg"
        with (patch.object(site, "command", return_value="Pages: 1\nPage size: 595.276 x 841.89 pts (A4)\nPage rot: 0\n"),
              patch.object(site, "check_pdf_metadata")):
            for width, height in (("595.276", "841.89"), ("595.276pt", "841.89pt"), ("210mm", "29.7cm")):
                with self.subTest(width=width, height=height):
                    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
                                   '<path d="M0 0L1 1"/></svg>', encoding="utf-8")
                    site.check_artwork(Path("example.pdf"), svg, guide, "en")
            for width, height, error in (
                ("841.89", "595.276", "SVG aspect ratio"),
                ("595.276px", "841.89pt", "SVG aspect ratio"),
                ("595.276", "0", "invalid SVG intrinsic dimensions"),
                ("1e999", "841.89", "invalid SVG intrinsic dimensions"),
                ("", "841.89", "invalid SVG intrinsic dimensions"),
            ):
                with self.subTest(width=width, height=height):
                    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
                                   '<path d="M0 0L1 1"/></svg>', encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        site.check_artwork(Path("example.pdf"), svg, guide, "en")

    def test_artwork_rejects_invalid_page_rotation(self):
        guide = self.read(self.metadata)
        for rotation in ("", "Page rot: 45\n"):
            info = "Pages: 1\nPage size: 595.276 x 841.89 pts (A4)\n" + rotation
            with (self.subTest(rotation=rotation), patch.object(site, "command", return_value=info),
                  self.assertRaisesRegex(ValueError, "page rotation in multiples of 90 degrees")):
                site.check_artwork(Path("example.pdf"), Path("example.svg"), guide, "en")

    def test_publication_date_is_required_and_dates_must_be_calendar_dates_and_ordered(self):
        metadata = self.metadata.removeprefix("publication_date = 2026-12-24\n")
        guide = self.read('publication_date = "2026-12-24"\nupdate_date = "2026-12-25"\n' + metadata)
        self.assertEqual(guide.publication_date, PUBLICATION)
        self.assertEqual(guide.update_date, UPDATE)
        for fields, error in (
            ("", "publication_date is required"),
            ('publication_date = "2026-02-30"\n', "publication_date"),
            ('publication_date = "2026-2-04"\n', "publication_date"),
            ('publication_date = true\n', "publication_date"),
            ('[extra]\npublication_date = 2026-12-24\n', "publication_date is required"),
            ('publication_date = 2026-12-24\nupdate_date = "2026-02-30"\n', "update_date"),
            ('publication_date = 2026-12-24T12:00:00Z\n', "publication_date"),
            ('publication_date = "20261224"\n', "publication_date"),
            ('publication_date = 2026-12-25\nupdate_date = 2026-12-24\n', "update_date must be on or after"),
        ):
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, error):
                self.read(fields + metadata)


class PdfMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.directory = cls.root / "materials" / "example"
        cls.directory.mkdir(parents=True)
        latex = cls.root / "latex"
        latex.mkdir()
        shutil.copyfile(site.ROOT / "latex" / "guide-pdf-metadata.tex", latex / "guide-pdf-metadata.tex")
        cache = cls.root / "cache"
        cache.mkdir()
        cls.env = os.environ | {
            "TEXMFVAR": str(cache), "TEXMFCACHE": str(cache),
            "SOURCE_DATE_EPOCH": site.SOURCE_DATE_EPOCH, "FORCE_SOURCE_DATE": "1", "TZ": "UTC",
        }
        cls.guide = site.Guide(cls.directory, {}, [], DOCUMENTS)
        cls.instance = uuid5(DOCUMENTS["en"], "fixture version")

    def compile(self, guide: site.Guide, name: str, extra: str = "", document: UUID | None = None):
        source = self.directory / "guide.tex"
        source.write_text(r"""\DocumentMetadata{lang=en}
\documentclass[a4paper]{article}
\usepackage[hidelinks]{hyperref}
\hypersetup{
  pdftitle={Example},
  pdfauthor={Sergey Zhunkov},
  pdfcopyright={Sergey Zhunkov. CC BY 4.0.},
  pdflicenseurl={https://creativecommons.org/licenses/by/4.0/}
}
""" + extra + r"""
\begin{document}
Example
\end{document}
""", encoding="utf-8")
        return site.compile_guide(guide, [], self.root / name, self.env,
                                  document or guide.document_ids["en"], self.instance)

    def validate(self, pdf: Path, guide: site.Guide):
        info = site.command(["pdfinfo", "-enc", "UTF-8", str(pdf)], env=os.environ | {"LC_ALL": "C"})
        site.check_pdf_metadata(pdf, info, guide, "en")

    def test_missing_and_explicit_dates_in_actual_pdfs(self):
        for name, publication, updated in (
            ("undated", None, None), ("published", PUBLICATION, None),
            ("updated", None, UPDATE), ("both-dates", PUBLICATION, UPDATE),
        ):
            with self.subTest(name=name):
                guide = replace(self.guide, publication_date=publication, update_date=updated)
                pdf = self.compile(guide, name)
                self.validate(pdf, guide)
                self.assertEqual(site.pdf_fields(pdf), ("en", site.pdf_date(publication), site.pdf_date(updated)))
                if publication or updated:
                    with self.assertRaisesRegex(ValueError, "PDF Info dates"):
                        self.validate(pdf, self.guide)
        # A date embedded through TeX without a material date declaration is
        # not allowed to leak into the published artifact.
        pdf = self.compile(self.guide, "undeclared", r"\hypersetup{pdfcreationdate={D:20261224},pdfdate={D:20261224}}")
        with self.assertRaisesRegex(ValueError, "PDF Info dates"):
            self.validate(pdf, self.guide)
        self.validate(pdf, replace(self.guide, publication_date=PUBLICATION))

    def test_rotated_a4_pdfs_have_matching_landscape_previews(self):
        guide = replace(self.guide, landscape=True, publication_date=PUBLICATION)
        for rotation in (90, 270):
            with self.subTest(rotation=rotation):
                extra = rf"\ExplSyntaxOn\pdfmanagement_add:nnn{{Page}}{{Rotate}}{{{rotation}}}\ExplSyntaxOff"
                pdf = self.compile(guide, f"rotated-{rotation}", extra)
                svg = pdf.with_suffix(".svg")
                site.command(["pdftocairo", "-svg", str(pdf), str(svg)])
                info = site.command(["pdfinfo", "-enc", "UTF-8", str(pdf)], env={**os.environ, "LC_ALL": "C"})
                self.assertRegex(info, rf"(?m)^Page rot:\s*{rotation}$")
                site.check_artwork(pdf, svg, guide, "en")
                with self.assertRaisesRegex(ValueError, "orientation must match landscape"):
                    site.check_artwork(pdf, svg, replace(guide, landscape=False), "en")

    def test_rejects_wrong_catalog_language_with_correct_xmp_language(self):
        pdf = self.compile(self.guide, "wrong-language",
                           r"\ExplSyntaxOn\pdfmanagement_add:nnn{Catalog}{Lang}{(ru)}\ExplSyntaxOff")
        self.assertEqual(site.pdf_fields(pdf)[0], "ru")
        with self.assertRaisesRegex(ValueError, "PDF Catalog language must be en"):
            self.validate(pdf, self.guide)

    def test_rejects_undeclared_xmp_dates_even_without_info_dates(self):
        for name, property_name in (("pdfdate", "dc:date"), ("pdfmetadate", "MetadataDate")):
            with self.subTest(name=name):
                pdf = self.compile(self.guide, name, rf"\hypersetup{{{name}={{D:20261225}}}}")
                self.assertEqual(site.pdf_fields(pdf), ("en", None, None))
                with self.assertRaisesRegex(ValueError, f"XMP {property_name}"):
                    self.validate(pdf, self.guide)

    def test_rejects_document_id_and_instance_trailer_mismatch(self):
        pdf = self.compile(self.guide, "wrong-document", document=DOCUMENTS["ru"])
        with self.assertRaisesRegex(ValueError, "document or instance ID"):
            self.validate(pdf, self.guide)
        wrong_instance = uuid5(DOCUMENTS["en"], "another version")
        pdf = self.compile(self.guide, "wrong-instance", rf"\hypersetup{{pdfinstanceid={{uuid:{wrong_instance}}}}}")
        with self.assertRaisesRegex(ValueError, "trailer IDs must match"):
            self.validate(pdf, self.guide)


if __name__ == "__main__":
    unittest.main()
