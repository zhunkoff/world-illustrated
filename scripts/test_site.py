"""Regression checks for generated pages, SEO metadata and crawl files."""

from base64 import b64encode
from dataclasses import replace
from datetime import date
from hashlib import sha256, sha384, sha512
import json
import os
from pathlib import Path
import re
import shutil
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
        self.section = site.published_sections([self.guide])[0][0]
        for language in site.LANGUAGES:
            for guide in (None, self.guide, self.section):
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
        return site.page("", language, "", guide, stylesheet="/" + stylesheet.versioned_path("a" * 64),
                         sections=[self.section])

    def validate_html(self, language, guide, html):
        path = self.page_path(language, guide)
        links = site.PageLinks(html, path)
        site.check_seo(self.output, path, links, language, guide, redirect=False)
        return links

    def checked_pages(self):
        pages = {}
        for language in site.LANGUAGES:
            for guide in (None, self.guide, self.section):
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
            "https://world-illustrated.com/en/sections/other/", "https://world-illustrated.com/ru/sections/other/",
        })
        site.check_crawl_files(self.output, pages)
        self.validate_html("ru", self.guide, site.page(
            "", "ru", "/preview", self.guide, stylesheet="/preview/" + stylesheet.versioned_path("a" * 64),
            sections=[self.section],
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
                with self.assertRaisesRegex(ValueError, "expected exactly the canonical catalog, section and guide URLs"):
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
        sections = [section for section, _ in site.published_sections(guides)]
        for language in site.LANGUAGES:
            for guide in (None, *guides):
                with self.subTest(language=language, guide=guide and guide.slug):
                    html = site.page("", language, "", guide, stylesheet="/assets/site.css", sections=sections)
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
                    preview = site.page("", language, "/preview", guide, stylesheet="/preview/assets/site.css", sections=sections)
                    self.assertNotIn("mc.yandex.ru", preview)

    def test_root_redirect_has_no_counter(self):
        for base in ("", "/preview"):
            html = site.page("", "en", base, stylesheet=f"{base}/assets/site.css", sections=[], redirect=f"{base}/en/")
            self.assertNotIn("mc.yandex.ru", html)
            self.assertNotIn("yandex-metrica", html)
            links = site.PageLinks(html, Path("index.html"))
            self.assertEqual(links.referrer_policies, ["no-referrer"])
            self.assertEqual(len(links.redirect_scripts), 1)
            self.assertEqual(links.refreshes, [f"0; url={base}/en/"])

    def test_section_analytics_use_stable_identifiers_and_localized_routes(self):
        guides = site.read_guides()
        guides.append(replace(guides[0], section=None, directory=Path("uncategorized-example")))
        groups = site.published_sections(guides)
        sections = [section for section, _ in groups]
        for section, members in groups:
            for language in site.LANGUAGES:
                html = site.section_page(section, members, language, "", stylesheet="/assets/site.css", sections=sections)
                links = site.PageLinks(html, Path("index.html"))
                self.assertEqual(len(links.metrica_scripts), 1)
                script = links.metrica_scripts[0][1]
                settings = json.loads(re.search(r'window\.ym\(116318392, "init", (.*)\);', script)[1])
                identifier = "uncategorized" if section.slug == "other" else section.slug
                self.assertEqual(settings["params"], {"section_page": {identifier: language}})
                self.assertIn(f'const route = "/{section.route(language)}";', script)
                preview = site.section_page(section, members, language, "/preview",
                                            stylesheet="/preview/assets/site.css", sections=sections)
                self.assertNotIn("mc.yandex.ru", preview)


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
        shutil.copytree(site.ROOT / "sections", self.root / "sections")

    @staticmethod
    def build_artwork(guide, language, work, destination, env):
        for extension in ("pdf", "svg"):
            (destination / guide.filename(language, extension)).touch()
        Image.new("RGB", (1, 1)).save(destination / guide.filename(language, "png"))

    @staticmethod
    def build_preview(guides, language, work, destination, env, *, section=None):
        Image.new("RGB", (1, 1)).save(destination / ("section.png" if section else "catalog.png"))

    @staticmethod
    def build_icon(section, work, destination, env):
        destination.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                               '<path d="M1 1L9 9"/></svg>', encoding="utf-8")

    def build_site(self, base, css):
        self.source.write_bytes(css)
        with (patch.object(site, "ROOT", self.root), patch.object(site, "BUILD", self.build),
              patch.object(site, "DIST", self.output), patch.object(site, "build_artwork", self.build_artwork),
              patch.object(site, "build_catalog_preview", self.build_preview),
              patch.object(site, "build_section_icon", self.build_icon),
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
        self.assertEqual(len(pages), 1 + len(site.published_routes(self.guides)))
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

    def test_navigation_validation_on_all_page_types(self):
        uncategorized = replace(self.guides[0], section=None)
        self.guides[0] = uncategorized
        categorized = next(guide for guide in self.guides if guide.section is not None)
        self.build_site("/preview", b"body { color: black; }")
        for language, home, other_name in (("en", "Home", "Other guides"),
                                          ("ru", "Главная", "Другие справочники")):
            prefix = f"/preview/{language}/"
            section = categorized.section
            section_href = prefix + f"sections/{section.slug}/"
            other_href = prefix + "sections/other/"
            cases = [
                (self.output / language / "index.html", [], []),
                (self.output / language / "sections/other/index.html", [(other_href, "page")],
                 [(home, prefix), (other_name, None)]),
                (self.output / uncategorized.route(language) / "index.html", [(other_href, "location")],
                 [(home, prefix), (other_name, other_href), (uncategorized.text[language]["title"], None)]),
                (self.output / language / f"sections/{section.slug}/index.html", [(section_href, "page")],
                 [(home, prefix), (section.names[language], None)]),
                (self.output / categorized.route(language) / "index.html", [(section_href, "location")],
                 [(home, prefix), (section.names[language], section_href), (categorized.text[language]["title"], None)]),
            ]
            for path, expected_active, expected_trail in cases:
                with self.subTest(path=path):
                    links = site.PageLinks(path.read_text(encoding="utf-8"), path)
                    menu = links.header.findall("div/nav/details/ul/li/a")
                    self.assertEqual(site.element_text(menu[-1]), other_name)
                    self.assertEqual(menu[-1].get("href"), other_href)
                    active = [(item.get("href"), item.get("aria-current")) for item in menu
                              if "aria-current" in item.attrib]
                    self.assertEqual(active, expected_active)
                    names = [site.element_text(item) for item in menu[:-1]]
                    self.assertEqual(names, sorted(names, key=lambda name: name.casefold().replace("ё", "е")))
                    crumbs = links.main.findall("nav[@class='breadcrumbs']/ol/li/*")
                    self.assertEqual([(site.element_text(crumb), crumb.get("href")) for crumb in crumbs], expected_trail)
                    if crumbs:
                        self.assertEqual(crumbs[-1].get("aria-current"), "page")

    def test_navigation_rejects_wrong_generator_section_and_breadcrumbs(self):
        guide = next(guide for guide in self.guides if guide.section is not None)
        sections = [section for section, _ in site.published_sections(self.guides)]
        wrong_section = next(section for section in sections if section.slug != guide.section.slug)
        path = self.output / guide.route("en") / "index.html"
        with patch.object(site, "current_section", return_value=wrong_section):
            html = site.guide_page(guide, "en", "", stylesheet="/assets/site.css", sections=sections)
            with self.assertRaisesRegex(ValueError, "active section"):
                site.check_navigation(path, site.PageLinks(html, path), "en", "", sections, guide)
        wrong_trail = [("Home", "en/"), (wrong_section.names["en"], wrong_section.route("en")),
                       (guide.text["en"]["title"], None)]
        with patch.object(site, "breadcrumb_trail", return_value=wrong_trail):
            html = site.guide_page(guide, "en", "", stylesheet="/assets/site.css", sections=sections)
            with self.assertRaisesRegex(ValueError, "invalid breadcrumb"):
                site.check_navigation(path, site.PageLinks(html, path), "en", "", sections, guide)

    def test_navigation_rejects_hidden_controls_and_invalid_markup_or_script(self):
        self.build_site("/preview", b"body { color: black; }")
        guide = next(guide for guide in self.guides if guide.section is not None)
        sections = [section for section, _ in site.published_sections(self.guides)]
        path = self.output / guide.route("en") / "index.html"
        html = path.read_text(encoding="utf-8")
        script = re.search(r'<script id="section-menu-behavior">.*?</script>', html, re.DOTALL)[0]
        for old, new, error in (
            ('class="section-menu"', 'class="section-menu" open', "section menu disclosure"),
            ('class="section-menu"', 'class="section-menu" hidden', "hidden or inert"),
            ('class="header-navigation"', 'class="header-navigation" inert', "hidden or inert"),
            ('<summary>', '<summary aria-hidden="true">', "hidden or inert"),
            ('<summary>', '<summary tabindex="-1">', "outside normal keyboard navigation"),
            ('<summary>', '<summary aria-expanded="false">', "section menu disclosure"),
            ('<summary>', '<summary role="presentation">', "section menu disclosure"),
            ('aria-current="location"', 'aria-current="location" tabindex="-1"', "outside normal keyboard navigation"),
            ('aria-current="location"', 'aria-current="location" hidden', "hidden or inert"),
            (f'>{site.escape(guide.section.names["en"])}</a>', '>Wrong section</a>', "section menu order"),
            ('class="brand"', 'class="brand" tabindex="-1"', "outside normal keyboard navigation"),
            ('class="language-switcher"', 'class="wrong"', "language switch"),
            ('aria-label="Breadcrumbs"', 'aria-label="Breadcrumbs" hidden', "hidden or inert"),
            ('<span aria-current="page">', '<span>', "current breadcrumb"),
            (script, "", "section menu script"),
            (script, script + script, "section menu script"),
            (script, script.replace('document.addEventListener("focusin", dismissOutside);', ''), "section menu script"),
        ):
            with self.subTest(error=error, new=new[:80]):
                modified = html.replace(old, new, 1)
                self.assertNotEqual(modified, html)
                with self.assertRaisesRegex(ValueError, error):
                    site.check_navigation(path, site.PageLinks(modified, path), "en", "/preview", sections, guide)
        # The full site check also rejects an inaccessible generated page.
        path.write_text(html.replace('class="section-menu"', 'class="section-menu" hidden', 1), encoding="utf-8")
        with patch.object(site, "check_artwork"), self.assertRaisesRegex(ValueError, "hidden or inert"):
            site.validate(self.output, self.guides, "/preview")

    def test_homepage_section_catalog(self):
        self.guides[0] = replace(self.guides[0], section=None)
        groups = site.published_sections(self.guides)
        for base in ("", "/preview"):
            self.build_site(base, b"body { color: black; }")
            for language in site.LANGUAGES:
                with self.subTest(base=base, language=language):
                    path = self.output / language / "index.html"
                    original = path.read_text(encoding="utf-8")
                    links = site.PageLinks(original, path)
                    cards = links.main.findall("ul[@class='section-catalog']/li/a")
                    expected = sorted(groups, key=lambda group: (
                        group[0].slug == "other", group[0].names[language].casefold().replace("ё", "е"),
                        group[0].slug,
                    ))
                    self.assertEqual([card.get("href") for card in cards],
                                     [f"{base}/{section.route(language)}" for section, _ in expected])
                    anchors = ["uncategorized" if section.slug == "other" else f"section-{section.slug}"
                               for section, _ in expected]
                    self.assertEqual([card.find("div/h2").get("id") for card in cards], anchors)
                    for card, anchor in zip(cards, anchors):
                        self.assertEqual([element for element in links.document.iter() if element.get("id") == anchor],
                                         [card.find("div/h2")])
                    self.assertEqual(cards[-1].find("div/h2").text,
                                     "Other guides" if language == "en" else "Другие справочники")
                    self.assertEqual([card.find("div/p").text for card in cards],
                                     [site.material_count(language, len(members)) for _, members in expected])
                    section_listing = links.main.find("ul[@class='section-catalog']")
                    self.assertEqual(section_listing.findall(".//a"), cards)
                    self.assertEqual({image.get("src") for image in section_listing.iter("img")},
                                     {f"{base}/{section.icon_route}" for section, _ in expected})

                    markup = re.findall(r'<li>\s*<a class="section-card".*?</li>', original, re.DOTALL)
                    first, second = markup[:2]
                    swapped = original.replace(first, "<!-- first card -->", 1).replace(second, first, 1)
                    swapped = swapped.replace("<!-- first card -->", second, 1)
                    for modified in (
                        original.replace(first, "", 1), original.replace(first, first + first, 1), swapped,
                        original.replace(first, first.replace('width="48"', 'width="24"'), 1),
                        original.replace(first, first.replace('class="section-card"',
                                                              'class="section-card" tabindex="-1"'), 1),
                        original.replace(first, first.replace(cards[0].find("div/p").text, "999"), 1),
                        original.replace(first, first.replace(cards[0].get("href"), cards[1].get("href")), 1),
                        original.replace(first, first.replace(f' id="{anchors[0]}"', ""), 1),
                        original.replace(first, first.replace(f'id="{anchors[0]}"', f'id="{anchors[1]}"'), 1),
                        original.replace('<div class="catalog-intro">', f'<div class="catalog-intro" id="{anchors[0]}">', 1),
                        original.replace('<div class="catalog-intro">', '<div class="catalog-intro" hidden>', 1),
                    ):
                        with self.subTest(modified=modified[:100]):
                            with self.assertRaises(ValueError):
                                site.check_catalog_content(path, site.PageLinks(modified, path), groups, language, base)

    def test_recently_published_cards_are_localized_and_validated(self):
        # Distinct dates, ties crossing the fourth-place cutoff, and update dates
        # that must have no effect on the publication order.
        publication = date(2026, 12, 24)
        slugs = ("zulu", "bravo", "echo", "alpha", "charlie", "newest")
        self.guides = [replace(guide, directory=Path(slug), publication_date=publication,
                               update_date=date(2027, 1, 1), related=None, landscape=False)
                       for guide, slug in zip(self.guides, slugs)]
        self.guides[-1] = replace(self.guides[-1], publication_date=date(2026, 12, 25), landscape=True)
        expected = [self.guides[i] for i in (5, 3, 1, 4)]
        groups = site.published_sections(self.guides)
        for base in ("", "/preview"):
            self.build_site(base, b"body { color: black; }")
            for language in site.LANGUAGES:
                with self.subTest(base=base, language=language):
                    path = self.output / language / "index.html"
                    original = path.read_text(encoding="utf-8")
                    links = site.PageLinks(original, path)
                    recent = links.main.find("section[@class='recently-published']")
                    self.assertEqual(list(links.main)[-1], recent)
                    self.assertEqual(recent.find("h2").text,
                                     "Recently published" if language == "en" else "Новые материалы")
                    cards = recent.findall("ul/li/a")
                    self.assertEqual([card.get("href") for card in cards],
                                     [f"{base}/{guide.route(language)}" for guide in expected])
                    self.assertEqual([card.find("div/h3").text for card in cards],
                                     [guide.text[language]["title"] for guide in expected])
                    self.assertEqual([card.find("div/p").text for card in cards],
                                     [guide.text[language]["description"] for guide in expected])
                    self.assertEqual([card.find("img").get("src") for card in cards],
                                     [f"{base}/{guide.route(language)}{guide.filename(language, 'svg')}"
                                      for guide in expected])
                    self.assertEqual([(card.find("img").get("width"), card.find("img").get("height"))
                                      for card in cards],
                                     [("297", "210"), ("210", "297"), ("210", "297"), ("210", "297")])
                    markup = re.findall(r'<li>\s*<a class="section-guide-card".*?</li>', original, re.DOTALL)
                    first, second = markup[:2]
                    swapped = original.replace(first, "<!-- first card -->", 1).replace(second, first, 1)
                    swapped = swapped.replace("<!-- first card -->", second, 1)
                    other = "ru" if language == "en" else "en"
                    for modified in (
                        original.replace(first, "", 1), original.replace(first, first + first, 1), swapped,
                        original.replace(first, first.replace(cards[0].get("href"),
                                                               f"{base}/{expected[0].route(other)}"), 1),
                        original.replace(first, first.replace(cards[0].find("img").get("src"),
                                                               cards[1].find("img").get("src")), 1),
                        original.replace(first, first.replace('<h3>', '<h3 hidden>'), 1),
                        original.replace('<section class="recently-published">',
                                         '<section class="recently-published" hidden>', 1),
                        original.replace(first, first.replace(' width="297"', ''), 1),
                        original.replace(first, first.replace(' height="210"', ''), 1),
                        original.replace(first, first.replace('width="297" height="210"',
                                                               'width="210" height="297"'), 1),
                        original.replace(second, second.replace('width="210" height="297"',
                                                                 'width="297" height="210"'), 1),
                        original.replace(second, second.replace('height="297"', 'height="0"'), 1),
                    ):
                        self.assertNotEqual(modified, original)
                        with self.assertRaises(ValueError):
                            site.check_catalog_content(path, site.PageLinks(modified, path), groups, language, base)

    def test_homepage_intro_visibility(self):
        groups = site.published_sections(self.guides)
        for base in ("", "/preview"):
            self.build_site(base, b"body { color: black; }")
            for language in site.LANGUAGES:
                path = self.output / language / "index.html"
                original = path.read_text(encoding="utf-8")
                for tag in ("h1", "p"):
                    for attribute in ("hidden", "inert", 'aria-hidden="true"'):
                        with self.subTest(base=base, language=language, tag=tag, attribute=attribute):
                            modified = original.replace(f"<{tag}>", f"<{tag} {attribute}>", 1)
                            self.assertNotEqual(modified, original)
                            with self.assertRaisesRegex(ValueError, "hidden or inert"):
                                site.check_catalog_content(path, site.PageLinks(modified, path), groups, language, base)
                modified = original.replace('<p>', '<p hidden>', 1)
                path.write_text(modified, encoding="utf-8")
                try:
                    with patch.object(site, "check_artwork"), self.assertRaisesRegex(ValueError, "hidden or inert"):
                        site.validate(self.output, self.guides, base)
                finally:
                    path.write_text(original, encoding="utf-8")

    def test_section_content_and_icon_validation(self):
        self.build_site("/preview", b"body { color: black; }")
        section, members = next((section, members) for section, members in site.published_sections(self.guides)
                                if any(guide.landscape for guide in members)
                                and any(not guide.landscape for guide in members))
        path = self.output / section.route("ru") / "index.html"
        original = path.read_text(encoding="utf-8")
        links = site.PageLinks(original, path)
        images = links.main.findall("ul[@class='section-guide-list']/li/a/img")
        for guide, image in zip(site.sorted_section_guides(members, "ru"), images):
            expected = ("297", "210") if guide.landscape else ("210", "297")
            self.assertEqual((image.get("width"), image.get("height")), expected)
        cards = re.findall(r"<li>\s*<a class=\"section-guide-card\".*?</li>", original, re.DOTALL)
        self.assertEqual(len(cards), len(members))
        self.assertEqual(len(images), len(members))
        landscape_card = next(card for card in cards if 'width="297" height="210"' in card)
        portrait_card = next(card for card in cards if 'width="210" height="297"' in card)
        placeholder = "<!-- first card -->"
        swapped = original.replace(cards[0], placeholder, 1).replace(cards[1], cards[0], 1)
        swapped = swapped.replace(placeholder, cards[1], 1)
        for html in (original.replace(site.material_count("ru", len(members)), "999 справочников"),
                     swapped,
                     original.replace(landscape_card, landscape_card.replace(' width="297"', ''), 1),
                     original.replace(portrait_card, portrait_card.replace(' height="297"', ''), 1),
                     original.replace(landscape_card, landscape_card.replace('width="297" height="210"',
                                                                             'width="210" height="297"'), 1),
                     original.replace(portrait_card, portrait_card.replace('width="210" height="297"',
                                                                           'width="297" height="210"'), 1)):
            self.assertNotEqual(html, original)
            with self.subTest(html=html[:100]):
                path.write_text(html, encoding="utf-8")
                with patch.object(site, "check_artwork"), self.assertRaisesRegex(ValueError, "invalid.*section"):
                    site.validate(self.output, self.guides, "/preview")
        path.write_text(original, encoding="utf-8")
        icon = self.output / section.icon_route
        icon.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 0 10"/>')
        with patch.object(site, "check_artwork"), self.assertRaisesRegex(ValueError, "section icon viewBox"):
            site.validate(self.output, self.guides, "/preview")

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


class SectionTests(unittest.TestCase):
    def test_recent_publication_selection_updates_automatically(self):
        guide = site.read_guides()[0]
        first = replace(guide, directory=Path("first"), publication_date=date(2026, 12, 24),
                        update_date=date(2026, 12, 30))
        second = replace(guide, directory=Path("second"), publication_date=date(2026, 12, 25))
        newest = replace(guide, directory=Path("newest"), publication_date=date(2026, 12, 26))
        self.assertEqual(site.recently_published_guides([first]), [first])
        self.assertEqual(site.recently_published_guides([first, second]), [second, first])
        self.assertEqual(site.recently_published_guides([first, second, newest]), [newest, second, first])
        self.assertEqual(site.recently_published_guides([]), [])


    def test_only_sections_with_members_have_routes(self):
        guides = site.read_guides()
        guide = next(guide for guide in guides if guide.section is not None)
        unassigned = replace(guide, directory=Path("example-uncategorized"), section=None)
        groups = {section.slug: members for section, members in site.published_sections([guide, unassigned])}
        self.assertIn("other", groups)
        self.assertEqual(groups["other"], [unassigned])
        routes = site.published_routes([guide])
        self.assertEqual(len(routes), 6)
        self.assertIn(f"en/sections/{guide.section.slug}/", routes)
        self.assertNotIn("en/sections/other/", routes)
        with self.assertRaisesRegex(ValueError, "reserved for section pages"):
            site.published_routes([replace(guide, directory=Path("sections"))])

    def test_localized_title_order_and_identifier_tie_break(self):
        guide = site.read_guides()[0]
        def translated(slug, en, ru):
            return replace(guide, directory=Path(slug), text={
                "en": guide.text["en"] | {"title": en},
                "ru": guide.text["ru"] | {"title": ru},
            })
        guides = [translated("z", "Alpha", "Я"), translated("a", "ALPHA", "Ёж"),
                  translated("b", "Beta", "Еда")]
        self.assertEqual([guide.slug for guide in site.sorted_section_guides(guides, "en")], ["a", "z", "b"])
        self.assertEqual([guide.slug for guide in site.sorted_section_guides(guides, "ru")], ["b", "a", "z"])

    def test_localized_counts(self):
        for count, expected in ((1, "1 справочник"), (2, "2 справочника"), (11, "11 справочников"),
                                (14, "14 справочников"), (21, "21 справочник"), (25, "25 справочников")):
            self.assertEqual(site.material_count("ru", count), expected)
        self.assertEqual(site.material_count("en", 1), "1 guide")
        self.assertEqual(site.material_count("en", 2), "2 guides")

    def test_section_metadata_requires_both_descriptions(self):
        with tempfile.TemporaryDirectory() as temporary:
            section = Path(temporary) / "example"
            section.mkdir()
            (section / "icon.tex").touch()
            metadata = section / "section.toml"
            metadata.write_text('[en]\nname = "Example"\ndescription = "Example guides"\n'
                                '[ru]\nname = "Пример"\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing or empty description"):
                site.read_section(metadata)

    def test_long_section_names_keep_samples_on_first_preview_page(self):
        guide = next(guide for guide in site.read_guides() if guide.section is not None)
        section = replace(guide.section, names={
            "en": "Language, literature, translation, publishing, journalism, intercultural communication, "
                  "libraries, education and the history of modern communication technologies",
            "ru": "История международных отношений, дипломатии, политических институтов, государственных систем, "
                  "общественных движений и культурных связей мировых цивилизаций",
        })
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            cache = work / "cache"
            cache.mkdir()
            env = os.environ | {"TEXMFVAR": str(cache), "TEXMFCACHE": str(cache),
                                "SOURCE_DATE_EPOCH": site.SOURCE_DATE_EPOCH, "FORCE_SOURCE_DATE": "1", "TZ": "UTC"}
            source = work / "sample.tex"
            source.write_text(r"\documentclass{article}\begin{document}\pagestyle{empty}"
                              r"SectionPreviewMarker\end{document}", encoding="utf-8")
            site.command(["lualatex", "-halt-on-error", "-interaction=nonstopmode", "-no-shell-escape", str(source)],
                         cwd=work, env=env)
            for language in site.LANGUAGES:
                with self.subTest(language=language):
                    guide_dir = work / "dist" / guide.route(language)
                    guide_dir.mkdir(parents=True)
                    shutil.copyfile(work / "sample.pdf", guide_dir / guide.filename(language, "pdf"))
                    destination = work / "dist" / section.route(language)
                    destination.mkdir(parents=True)
                    site.build_catalog_preview([guide], language, work, destination, env, section=section)
                    pdf = work / "section-preview" / section.slug / language / "preview.pdf"
                    info = site.command(["pdfinfo", str(pdf)], env=env | {"LC_ALL": "C"})
                    self.assertRegex(info, r"(?m)^Pages:\s*1\s*$")
                    text = site.command(["pdftotext", "-f", "1", "-l", "1", str(pdf), "-"], env=env)
                    self.assertIn("SectionPreviewMarker", text)
                    site.check_png(destination / "section.png")


if __name__ == "__main__":
    unittest.main()
