"""Regression checks for generated pages, SEO metadata and crawl files."""

from base64 import b64encode
from dataclasses import replace
from hashlib import sha256, sha384, sha512
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
import zlib

from PIL import Image

from scripts import site, stylesheet


class SeoValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.output = self.directory / "dist"
        self.guide = site.Guide(Path("example"), {
            "en": {"title": "An example & diagram", "description": "English description", "alt": "Diagram"},
            "ru": {"title": "Пример и схема", "description": "Русское описание", "alt": "Схема"},
        }, [], {
            "en": UUID("5eeddc63-830e-4e94-8370-554c309f1065"),
            "ru": UUID("156ecfeb-b859-418a-ae85-b7ba3c71395b"),
        })
        for language in site.LANGUAGES:
            for guide in (None, self.guide):
                path = self.page_path(language, guide)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(self.html(language, guide), encoding="utf-8")
                Image.new("RGB", (300, 200), "white").save(
                    self.output / site.preview_route(language, guide), format="PNG",
                )
        site.write_crawl_files(self.output, [self.guide])

    def page_path(self, language, guide):
        return self.output / site.page_route(language, guide) / "index.html"

    def html(self, language, guide):
        return site.page("", language, "", guide, stylesheet="/" + stylesheet.versioned_path("a" * 64))

    def validate_html(self, language, guide, html):
        path = self.page_path(language, guide)
        links = site.PageLinks(html, path)
        site.check_seo(self.output, path, links, language, guide, redirect=False)
        return links

    def checked_pages(self):
        pages = {}
        for language in site.LANGUAGES:
            for guide in (None, self.guide):
                path = self.page_path(language, guide)
                pages[site.public_url(site.page_route(language, guide))] = self.validate_html(
                    language, guide, path.read_text(encoding="utf-8"),
                )
        return pages

    def test_valid_localized_pages_and_crawl_files(self):
        pages = self.checked_pages()
        self.assertEqual(set(pages), {
            "https://world-illustrated.com/en/", "https://world-illustrated.com/ru/",
            "https://world-illustrated.com/en/example/", "https://world-illustrated.com/ru/example/",
        })
        site.check_crawl_files(self.output, pages)
        self.validate_html("ru", self.guide, site.page(
            "", "ru", "/preview", self.guide, stylesheet="/preview/" + stylesheet.versioned_path("a" * 64),
        ))

    def test_generator_regression_with_wrong_canonical(self):
        metadata = site.page_metadata("ru", self.guide)
        incorrect = metadata.alternates["en"]
        metadata = replace(metadata, canonical=incorrect, open_graph=metadata.open_graph | {"og:url": incorrect})
        with patch.object(site, "page_metadata", return_value=metadata):
            html = self.html("ru", self.guide)
            with self.assertRaisesRegex(ValueError, "expected canonical URL"):
                self.validate_html("ru", self.guide, html)

    def test_generator_regression_with_wrong_language_pair(self):
        metadata = site.page_metadata("ru", self.guide)
        metadata = replace(metadata, alternates={language: metadata.canonical for language in site.LANGUAGES})
        with patch.object(site, "page_metadata", return_value=metadata):
            html = self.html("ru", self.guide)
            with self.assertRaisesRegex(ValueError, "invalid alternate language URLs"):
                self.validate_html("ru", self.guide, html)

    def test_sitemap_matches_actual_canonical_urls(self):
        pages = self.checked_pages()
        sitemap = self.output / "sitemap.xml"
        original = sitemap.read_text(encoding="utf-8")
        for markup in (
            original.replace("https://world-illustrated.com/en/example/", "https://world-illustrated.com/", 1),
            original.replace("</urlset>", "<url><loc>https://world-illustrated.com/en/</loc></url></urlset>"),
        ):
            with self.subTest(sitemap=markup):
                sitemap.write_text(markup, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "expected exactly the canonical catalog and guide URLs"):
                    site.check_crawl_files(self.output, pages)

    def test_crawl_files_reject_non_reciprocal_parsed_links(self):
        pages = self.checked_pages()
        pages[site.public_url("ru/example/")].alternates.pop()
        with self.assertRaisesRegex(ValueError, "non-reciprocal alternate language URL"):
            site.check_crawl_files(self.output, pages)

    def test_crawl_files_reject_wrong_sitemap_directive(self):
        invalid = "User-agent: *\nDisallow:\n\nSitemap: https://example.com/sitemap.xml\n"
        with patch.object(site, "robots_txt", return_value=invalid):
            site.write_crawl_files(self.output, [self.guide])
            with self.assertRaisesRegex(ValueError, "invalid crawl directives or public sitemap URL"):
                site.check_crawl_files(self.output, self.checked_pages())

    def test_crawl_files_stay_inside_output(self):
        pages = self.checked_pages()
        for filename in ("sitemap.xml", "robots.txt"):
            path = self.output / filename
            external = self.directory / filename
            path.rename(external)
            try:
                path.symlink_to(external)
                with self.subTest(filename=filename, condition="external symlink"):
                    with self.assertRaisesRegex(ValueError, "crawl file must be a file inside"):
                        site.check_crawl_files(self.output, pages)
                path.unlink()
                with self.subTest(filename=filename, condition="missing file"):
                    with self.assertRaisesRegex(ValueError, "crawl file must be a file inside"):
                        site.check_crawl_files(self.output, pages)
            finally:
                path.unlink(missing_ok=True)
                external.rename(path)

    def test_indexing_directives_in_head_and_body(self):
        html = self.html("en", self.guide)
        for location in ("</head>", "</body>"):
            for crawler in ("robots", "GOOGLEBOT", "bingbot"):
                with self.subTest(location=location, crawler=crawler):
                    markup = html.replace(location, f'<meta name="{crawler}" content="follow, NOINDEX">{location}')
                    with self.assertRaisesRegex(ValueError, "must be indexable"):
                        self.validate_html("en", self.guide, markup)

    def test_expired_indexing_directives_in_head_and_body(self):
        html = self.html("en", self.guide)
        directives = (
            "unavailable_after: 2020-09-21",
            "follow, UNAVAILABLE_AFTER: 2020-09-21T12:00:00Z, index",
            "unavailable_after: Wed, 21 Oct 2015 07:28:00 GMT, follow",
            "unavailable_after: Wednesday, 21-Oct-15 07:28:00 GMT, max-snippet: 20",
        )
        for location in ("</head>", "</body>"):
            for content in directives:
                with self.subTest(location=location, content=content):
                    markup = html.replace(location, f'<meta name="robots" content="{content}">{location}')
                    with self.assertRaisesRegex(ValueError, "unavailable_after expired"):
                        self.validate_html("en", self.guide, markup)

    def test_future_indexing_expiration_is_indexable(self):
        html = self.html("en", self.guide)
        for content in ("unavailable_after: 2999-09-21", "unavailable_after: 21 Sep 2999 12:00:00 GMT, follow"):
            with self.subTest(content=content):
                markup = html.replace("</head>", f'<meta name="googlebot" content="{content}"></head>')
                self.validate_html("en", self.guide, markup)

    def test_invalid_indexing_expiration_is_rejected(self):
        html = self.html("en", self.guide)
        markup = html.replace("</head>", '<meta name="robots" content="unavailable_after: invalid"></head>')
        with self.assertRaisesRegex(ValueError, "invalid or unsupported unavailable_after date"):
            self.validate_html("en", self.guide, markup)

    def test_invalid_head_and_inert_seo_metadata(self):
        html = self.html("en", self.guide)
        canonical = '<link rel="canonical" href="https://world-illustrated.com/en/example/">'
        for invalid in ("<div></div>" + canonical, "<img src=\"/image.png\">" + canonical):
            with self.subTest(markup=invalid):
                with self.assertRaisesRegex(ValueError, "invalid HTML|expected canonical URL"):
                    self.validate_html("en", self.guide, html.replace(canonical, invalid))
        start = html.index(canonical)
        end = html.index('<link rel="stylesheet"', start)
        markup = html[:start] + "<template>" + html[start:end] + "</template>" + html[end:]
        with self.assertRaisesRegex(ValueError, "invalid HTML|expected canonical URL"):
            self.validate_html("en", self.guide, markup)

    def test_duplicate_seo_attribute_is_rejected(self):
        html = self.html("en", self.guide)
        markup = html.replace(
            'rel="canonical" href="https://world-illustrated.com/en/example/"',
            'rel="canonical" href="https://world-illustrated.com/ru/example/" '
            'href="https://world-illustrated.com/en/example/"',
        )
        with self.assertRaisesRegex(ValueError, "invalid HTML"):
            self.validate_html("en", self.guide, markup)

    def test_inert_robots_and_alternate_metadata_are_ignored(self):
        html = self.html("en", self.guide)
        markup = html.replace(
            "</body>",
            '<template><meta name="robots" content="noindex">'
            '<link rel="canonical" href="https://example.com/"></template>'
            '<noscript><meta name="robots" content="noindex"></noscript></body>',
        )
        links = self.validate_html("en", self.guide, markup)
        self.assertNotIn("https://example.com/", links.hrefs)

    def test_document_title_is_required_and_localized(self):
        html = self.html("en", self.guide)
        title = "<title>An example &amp; diagram · The World, Illustrated</title>"
        for replacement in ("", "<title>Другое название</title>", title + title):
            with self.subTest(replacement=replacement):
                with self.assertRaisesRegex(ValueError, "expected localized document title"):
                    self.validate_html("en", self.guide, html.replace(title, replacement))

    def test_localized_description_and_open_graph_url(self):
        html = self.html("en", self.guide)
        with self.assertRaisesRegex(ValueError, "invalid localized meta description"):
            self.validate_html("en", self.guide, html.replace('name="description"', 'name="other"'))
        with self.assertRaisesRegex(ValueError, "invalid localized Open Graph metadata"):
            self.validate_html("en", self.guide, html.replace('property="og:url"', 'property="og:other"'))

    def test_generator_regression_with_wrong_preview_url(self):
        metadata = site.page_metadata("en", self.guide)
        metadata = replace(metadata, open_graph=metadata.open_graph | {"og:image": "https://example.com/preview.png"})
        with patch.object(site, "page_metadata", return_value=metadata):
            html = self.html("en", self.guide)
            with self.assertRaisesRegex(ValueError, "invalid localized Open Graph metadata"):
                self.validate_html("en", self.guide, html)

    def test_open_graph_image_stays_inside_output(self):
        preview = self.output / site.preview_route("en", self.guide)
        external = self.directory / "external.png"
        preview.rename(external)
        preview.symlink_to(external)
        with self.assertRaisesRegex(ValueError, "Open Graph image must be a file inside"):
            self.validate_html("en", self.guide, self.html("en", self.guide))
        preview.unlink()
        with self.assertRaisesRegex(ValueError, "Open Graph image must be a file inside"):
            self.validate_html("en", self.guide, self.html("en", self.guide))

    def test_png_structure_and_pixel_data_are_validated(self):
        preview = self.output / site.preview_route("en", self.guide)
        original = preview.read_bytes()
        # Keep the genuine signature, IHDR and IEND. Provide no image data, or
        # an IDAT with a valid CRC but an invalid compressed pixel stream.
        invalid_data = b"not a zlib stream"
        idat = struct.pack(">I", len(invalid_data)) + b"IDAT" + invalid_data
        idat += struct.pack(">I", zlib.crc32(b"IDAT" + invalid_data))
        idat_size, = struct.unpack(">I", original[33:37])
        crc_offset = 33 + 8 + idat_size
        bad_crc = original[:crc_offset] + bytes([original[crc_offset] ^ 1]) + original[crc_offset + 1:]
        images = {
            "missing IDAT": original[:33] + original[-12:],
            "invalid compressed data": original[:33] + idat + original[-12:],
            "invalid CRC": bad_crc,
        }
        for name, image in images.items():
            with self.subTest(image=name):
                preview.write_bytes(image)
                with self.assertRaisesRegex(ValueError, "invalid PNG preview"):
                    self.validate_html("en", self.guide, self.html("en", self.guide))


class MetricaTests(unittest.TestCase):
    def test_localized_catalogs_and_guides_use_metadata(self):
        guides = site.read_guides()
        # Exercise the uncategorized fallback even if every published guide has a section.
        guides.append(replace(guides[0], section=None))
        for language in site.LANGUAGES:
            for guide in (None, *guides):
                with self.subTest(language=language, guide=guide and guide.slug):
                    html = site.page("", language, "", guide, stylesheet="/assets/site.css")
                    links = site.PageLinks(html, Path("index.html"))
                    self.assertEqual(len(links.metrica_scripts), 1)
                    attributes, script = links.metrica_scripts[0]
                    self.assertEqual(attributes, {"id": "yandex-metrica"})
                    settings = json.loads(re.search(r'window\.ym\(116318392, "init", (.*)\);', script)[1])
                    expected = {"catalog_page": language}
                    if guide:
                        section = guide.section.slug if guide.section else "uncategorized"
                        expected = {"material_page": {section: {guide.slug: language}}}
                    self.assertEqual(settings["params"], expected)
                    self.assertFalse(settings["webvisor"])
                    self.assertTrue(settings["trackLinks"])
                    self.assertIn('window.ym(116318392, "addFileExtension", "svg");', script)
                    self.assertIn(f'const route = "/{site.page_route(language, guide)}";', script)
                    self.assertNotIn('"hit"', script)
                    self.assertNotIn('"file"', script)
                    self.assertFalse(links.metrica_fallback)
                    preview = site.page("", language, "/preview", guide, stylesheet="/preview/assets/site.css")
                    self.assertNotIn("mc.yandex.ru", preview)

    def test_root_redirect_has_no_counter(self):
        for base in ("", "/preview"):
            html = site.page("", "en", base, stylesheet=f"{base}/assets/site.css", redirect=f"{base}/en/")
            self.assertNotIn("mc.yandex.ru", html)
            self.assertNotIn("yandex-metrica", html)
            links = site.PageLinks(html, Path("index.html"))
            self.assertEqual(links.referrer_policies, ["no-referrer"])
            self.assertEqual(len(links.redirect_scripts), 1)
            self.assertEqual(links.refreshes, [f"0; url={base}/en/"])


class StylesheetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "site").mkdir()
        self.source = self.root / "site" / "site.css"
        self.build = self.root / "build"
        self.build.mkdir()
        self.output = self.root / "dist"
        self.guides = site.read_guides()

    @staticmethod
    def build_artwork(guide, language, work, destination, env):
        for extension in ("pdf", "svg"):
            (destination / guide.filename(language, extension)).touch()
        Image.new("RGB", (1, 1)).save(destination / guide.filename(language, "png"))

    @staticmethod
    def build_preview(guides, language, work, destination, env):
        Image.new("RGB", (1, 1)).save(destination / "catalog.png")

    def build_site(self, base, css):
        self.source.write_bytes(css)
        with (patch.object(site, "ROOT", self.root), patch.object(site, "BUILD", self.build),
              patch.object(site, "DIST", self.output), patch.object(site, "build_artwork", self.build_artwork),
              patch.object(site, "build_catalog_preview", self.build_preview),
              patch.object(site, "check_artwork")):
            site.build(self.guides, base)
        css_path = stylesheet.versioned_path(sha256(css).hexdigest())
        self.assertEqual((self.output / css_path).read_bytes(), css)
        self.assertEqual(list((self.output / "assets").glob("*.css")), [self.output / css_path])
        expected = f"{base}/{css_path}"
        pages = {}
        for path in self.output.rglob("*.html"):
            links = site.PageLinks(path.read_text(encoding="utf-8"), path)
            self.assertEqual(links.stylesheets, [expected])
            pages[path.relative_to(self.output)] = links.stylesheets[0]
        self.assertEqual(len(pages), 1 + 2 * (1 + len(self.guides)))
        return pages

    def test_build_versions_all_pages_with_exact_css_bytes(self):
        original = b"body { color: black; }\r\n"
        changed = original + b"/* changed */\n"
        for base in ("", "/preview"):
            with self.subTest(base=base):
                first = self.build_site(base, original)
                self.assertEqual(first, self.build_site(base, original))
                second = self.build_site(base, changed)
                self.assertEqual(first.keys(), second.keys())
                for path in first:
                    self.assertNotEqual(first[path], second[path])

    def test_validation_rejects_missing_duplicate_or_unconditional_analytics(self):
        self.build_site("", b"body { color: black; }")
        path = self.output / "en/index.html"
        html = path.read_text(encoding="utf-8")
        tag = re.search(r'<script id="yandex-metrica">.*?</script>', html, re.DOTALL)[0]
        for replacement in (
            "", tag + tag, tag.replace('location.origin !==', 'location.origin ==='),
            tag.replace('"webvisor": false', '"webvisor": true'),
            tag + '<noscript><img src="https://mc.yandex.ru/watch/116318392" alt=""></noscript>',
        ):
            with self.subTest(replacement=replacement[:80]):
                path.write_text(html.replace(tag, replacement), encoding="utf-8")
                with patch.object(site, "check_artwork"):
                    with self.assertRaisesRegex(ValueError, "Yandex Metrica integration"):
                        site.validate(self.output, self.guides, "")
        path.write_text(html, encoding="utf-8")
        self.build_site("/preview", b"body { color: black; }")
        html = path.read_text(encoding="utf-8")
        path.write_text(html.replace("</head>", tag + "</head>"), encoding="utf-8")
        with patch.object(site, "check_artwork"):
            with self.assertRaisesRegex(ValueError, "Yandex Metrica integration"):
                site.validate(self.output, self.guides, "/preview")

    def test_validation_rejects_missing_redirect_attribution(self):
        for base in ("", "/preview"):
            self.build_site(base, b"body { color: black; }")
            path = self.output / "index.html"
            html = path.read_text(encoding="utf-8")
            tag = re.search(r'<script id="catalog-redirect">.*?</script>', html, re.DOTALL)[0]
            for broken in (
                html.replace(tag, ""),
                html.replace('content="no-referrer"', 'content="origin"'),
                html.replace('target.search = location.search;', ''),
            ):
                with self.subTest(base=base, html=broken[:400]):
                    path.write_text(broken, encoding="utf-8")
                    with patch.object(site, "check_artwork"):
                        with self.assertRaisesRegex(ValueError, "catalog redirect attribution"):
                            site.validate(self.output, self.guides, base)
            path.write_text(html, encoding="utf-8")

    def test_validation_requires_actual_versioned_stylesheet_link(self):
        css = b"body { color: black; }"
        for base in ("", "/preview"):
            self.build_site(base, css)
            css_path = stylesheet.versioned_path(sha256(css).hexdigest())
            expected = f"{base}/{css_path}"
            link = f'<link rel="stylesheet" href="{expected}">'
            # Cover the redirect, both catalogs and representative localized guides.
            routes = ["", *site.published_routes(self.guides[:1])]
            for route in routes:
                path = self.output / route / "index.html"
                html = path.read_text(encoding="utf-8")
                for replacement in (
                    "", link.replace(css_path, stylesheet.LEGACY_PATH),
                    link.replace(css_path, f"{stylesheet.LEGACY_PATH}?v={sha256(css).hexdigest()}"),
                    link.replace(sha256(css).hexdigest(), "0" * 64),
                    link.replace('rel="stylesheet"', 'rel="preload"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet\u00a0preload"'),
                    link.replace('rel="stylesheet"', 'rel="\u00a0stylesheet"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" disabled'),
                    link.replace('rel="stylesheet"', 'rel="alternate stylesheet" title="Other"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" media="not all"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" media="\u00a0all\u00a0"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" type="text/plain"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" type="text/css\u00a0"'),
                    link.replace('rel="stylesheet"', 'rel="stylesheet" onload="this.disabled=true"'),
                    link + link, f"<!-- {link} -->",
                ):
                    with self.subTest(base=base, route=route, replacement=replacement):
                        path.write_text(html.replace(link, replacement), encoding="utf-8")
                        with patch.object(site, "check_artwork"):
                            with self.assertRaisesRegex(ValueError, "expected exactly one unconditional stylesheet link"):
                                site.validate(self.output, self.guides, base)
                # HTML's ASCII whitespace is valid in these attributes.
                ascii_whitespace = link.replace('rel="stylesheet"',
                                                'rel=" \tstylesheet\n " media="\t all " type=" text/css\f"')
                path.write_text(html.replace(link, ascii_whitespace), encoding="utf-8")
                with patch.object(site, "check_artwork"):
                    site.validate(self.output, self.guides, base)
                path.write_text(html.replace("<head>", '<head>\n  <base href="https://example.invalid/">'),
                                encoding="utf-8")
                with patch.object(site, "check_artwork"):
                    with self.assertRaisesRegex(ValueError, "unexpected base href"):
                        site.validate(self.output, self.guides, base)
                path.write_text(html, encoding="utf-8")
            # The validator must use the emitted file even when the source differs.
            (self.output / css_path).write_bytes(css + b"\n")
            with self.assertRaisesRegex(ValueError, "stylesheet SHA-256 does not match its filename"):
                site.validate(self.output, self.guides, base)

    def test_validation_checks_stylesheet_integrity_when_supplied(self):
        css = b"body { color: black; }"
        valid = "sha256-" + b64encode(sha256(css).digest()).decode("ascii")
        invalid = "sha256-" + b64encode(sha256(b"unrelated CSS").digest()).decode("ascii")
        valid_sha384 = "sha384-" + b64encode(sha384(css).digest()).decode("ascii")
        valid_sha512 = "sha512-" + b64encode(sha512(css).digest()).decode("ascii")
        invalid_sha512 = "sha512-" + b64encode(sha512(b"unrelated CSS").digest()).decode("ascii")
        for base in ("", "/preview"):
            self.build_site(base, css)
            path = self.output / "en/index.html"
            html = path.read_text(encoding="utf-8")
            for value in (invalid, "", f"{valid} {invalid_sha512}"):
                with self.subTest(base=base, integrity=value):
                    path.write_text(html.replace('rel="stylesheet"', f'rel="stylesheet" integrity="{value}"'))
                    with patch.object(site, "check_artwork"):
                        with self.assertRaisesRegex(ValueError, "expected stylesheet integrity"):
                            site.validate(self.output, self.guides, base)
            for value in (valid, valid_sha384, f"{invalid} {valid}", f"{invalid} {valid_sha512}"):
                with self.subTest(base=base, integrity=value):
                    path.write_text(html.replace('rel="stylesheet"', f'rel="stylesheet" integrity="{value}"'))
                    with patch.object(site, "check_artwork"):
                        site.validate(self.output, self.guides, base)

    def test_validation_rejects_multiple_stylesheet_versions(self):
        self.build_site("", b"old CSS")
        other = b"other CSS"
        version = stylesheet.versioned_path(sha256(other).hexdigest())
        for name in (version, version.removesuffix(".css") + ".CSS", version.replace("site.", "Site.")):
            with self.subTest(name=name):
                extra = self.output / name
                extra.write_bytes(other)
                with self.assertRaisesRegex(ValueError, "exactly one active content-addressed stylesheet"):
                    site.validate(self.output, self.guides, "")
                extra.unlink()

    def test_validation_rejects_invalid_stylesheet_filename(self):
        css = b"body { color: black; }"
        self.build_site("", css)
        path = self.output / stylesheet.versioned_path(sha256(css).hexdigest())
        path.rename(self.output / "assets/site.short.css")
        with self.assertRaisesRegex(ValueError, "Invalid content-addressed stylesheet filename"):
            site.validate(self.output, self.guides, "")

    def test_validation_rejects_unexpected_html_pages(self):
        for base in ("", "/preview"):
            with self.subTest(base=base):
                self.build_site(base, b"body { color: black; }")
                extra = self.output / "en/orphan/index.html"
                extra.parent.mkdir()
                extra.write_text('<link rel="stylesheet" href="/assets/site.css">', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "unexpected HTML pages: en/orphan/index.html"):
                    site.validate(self.output, self.guides, base)


if __name__ == "__main__":
    unittest.main()
