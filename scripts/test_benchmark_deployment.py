"""Regression tests for the deployment benchmark's correctness and provenance."""

import argparse
import copy
from contextlib import closing
from dataclasses import replace
import errno
from functools import partial
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import py_compile
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import quote
import zipfile

from scripts import benchmark_deployment as benchmark, deploy_site as deploy, production_integrity as integrity, stylesheet
from scripts import run_deployment_benchmark as launcher


class BenchmarkTests(unittest.TestCase):
    commit = "1" * 40

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.site = self.root / "site"
        self.site.mkdir()
        css = b"body {}"
        self.css = stylesheet.versioned_path(deploy.digest(css))
        for path in deploy.FIXED_FILES - {stylesheet.LEGACY_PATH} | {self.css}:
            benchmark.replace_file(self.site / path, css if path == self.css else path.encode())
        self.slugs = [benchmark.GUIDE, benchmark.LARGE_GUIDE, "right-triangle"] + [f"guide-{i:02}" for i in range(12)]
        for slug in self.slugs:
            for language in benchmark.LANGUAGES:
                prefix = self.site / language / slug
                for filename in ("index.html", *(f"{slug}.{language}.{ext}" for ext in ("pdf", "png", "svg"))):
                    data = f"{language}/{slug}/{filename}".encode()
                    if filename.endswith(".png"):
                        data += b"\x00\x00\x00\x00IEND\xaeB`\x82"
                    if filename.endswith(".html"):
                        data += f' <link href="/{self.css}">'.encode()
                    benchmark.replace_file(prefix / filename, data)
        for language in benchmark.LANGUAGES:
            cards = "\n".join(f'<li class="guide-card"><a href="/{language}/{slug}/">{slug}</a></li>' for slug in self.slugs)
            benchmark.replace_file(self.site / language / "index.html", f'<link href="/{self.css}">{cards}'.encode())
        benchmark.replace_file(self.site / "index.html", f'<link href="/{self.css}">'.encode())
        benchmark.replace_file(self.site / "sitemap.xml", b"<urlset>\n</urlset>\n")
        self.inventory = benchmark.checksum_inventory(self.site)
        self.manifest = deploy.release_manifest(self.inventory, self.commit)

    def seed(self):
        root = self.root / "published"
        benchmark.clone_tree(self.site, root)
        (root / deploy.MANIFEST).write_bytes(self.manifest)
        (root / ".htaccess").write_bytes(b"benchmark host config")
        return root, benchmark.LocalRecords(self.commit, self.manifest)

    def test_published_inventory_rejects_missing_unchanged_file(self):
        root, records = self.seed()
        (root / "robots.txt").unlink()
        with self.assertRaisesRegex(ValueError, "missing=.*robots.txt"):
            benchmark.verify_release(root, self.inventory, self.inventory, self.commit, records)

    def test_published_inventory_rejects_extra_file(self):
        root, records = self.seed()
        (root / "assets/extra.txt").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "unexpected=.*assets/extra.txt"):
            benchmark.verify_release(root, self.inventory, self.inventory, self.commit, records)

    def test_unchanged_corruption_does_not_mutate_fixture_and_fails_verification(self):
        root, records = self.seed()
        (root / "robots.txt").write_bytes(b"broken")
        self.assertEqual(benchmark.checksum_inventory(self.site), self.inventory)
        with self.assertRaisesRegex(ValueError, "Published checksum differs: robots.txt"):
            benchmark.verify_release(root, self.inventory, self.inventory, self.commit, records)

    def test_css_retirement_registry_and_content_are_checked(self):
        root, records = self.seed()
        new_css = b"body { color: red }"
        path = stylesheet.versioned_path(deploy.digest(new_css))
        benchmark.replace_file(root / path, new_css)
        inventory = dict(self.inventory)
        del inventory[self.css]
        inventory[path] = deploy.digest(new_css)
        manifest = deploy.release_manifest(inventory, self.commit)
        (root / deploy.MANIFEST).write_bytes(manifest)
        records = benchmark.LocalRecords(self.commit, manifest)
        with self.assertRaisesRegex(ValueError, "Retired stylesheet registry"):
            benchmark.verify_release(root, inventory, self.inventory, self.commit, records)
        (root / deploy.CSS_RETENTION).write_bytes(deploy.json_bytes({self.css: "2026-01-01T00:00:00+00:00"}))
        benchmark.verify_release(root, inventory, self.inventory, self.commit, records)
        (root / self.css).write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "Published checksum differs"):
            benchmark.verify_release(root, inventory, self.inventory, self.commit, records)

    def artifact_args(self):
        archive = self.root / "site.zip"
        with zipfile.ZipFile(archive, "w") as output:
            for path, file in deploy.regular_files(self.site):
                output.write(file, path)
        metadata = self.root / "artifact.json"
        metadata.write_bytes(deploy.json_bytes({"id": 12, "name": f"site-{self.commit}",
            "digest": f"sha256:{benchmark.checksum(archive)}", "archive_download_url":
            "https://api.github.com/repos/zhunkoff/world-illustrated/actions/artifacts/12/zip",
            "workflow_run": {"id": 34, "head_sha": self.commit, "repository_id": benchmark.REPOSITORY_ID,
                             "head_repository_id": benchmark.REPOSITORY_ID, "head_branch": "main"}}))
        run = self.root / "run.json"
        run.write_bytes(deploy.json_bytes({"id": 34, "head_sha": self.commit, "status": "completed", "conclusion": "success",
            "repository": {"id": benchmark.REPOSITORY_ID, "full_name": benchmark.REPOSITORY_NAME},
            "head_repository": {"id": benchmark.REPOSITORY_ID}, "head_branch": "main",
            "workflow_id": benchmark.BUILD_WORKFLOW_ID, "path": ".github/workflows/build.yml"}))
        return argparse.Namespace(artifact=archive, artifact_metadata=metadata, run_metadata=run, commit=self.commit)

    def test_verified_source_rejects_wrong_commit_and_zip(self):
        args = self.artifact_args()
        args.commit = "0" * 40
        with self.assertRaisesRegex(ValueError, "source commit and repository"):
            benchmark.verified_source(args, self.root / "extracted")
        args.commit = self.commit
        with args.artifact.open("ab") as file:
            file.write(b"tampered")
        with self.assertRaisesRegex(ValueError, "trusted GitHub artifact digest"):
            benchmark.verified_source(args, self.root / "extracted")

    def test_verified_source_extracts_authenticated_complete_inventory(self):
        args = self.artifact_args()
        inventory, slugs, provenance = benchmark.verified_source(args, self.root / "extracted")
        self.assertEqual(inventory, self.inventory)
        self.assertEqual(slugs, sorted(self.slugs))
        self.assertEqual(provenance["source_manifest_sha256"], deploy.digest(self.manifest))

    def test_failed_rerun_invalidates_previous_complete_result(self):
        output = self.root / "results.json"
        output.write_bytes(deploy.json_bytes({"complete": True, "samples": ["old"]}))
        args = self.artifact_args()
        argv = ["benchmark", "--artifact", str(args.artifact), "--artifact-metadata", str(args.artifact_metadata),
                "--run-metadata", str(args.run_metadata), "--commit", args.commit,
                "--output", str(output), "--repeats", "1", "--sizes", "15"]
        with patch.object(sys, "argv", argv), patch.object(benchmark, "require_isolated", side_effect=ValueError("startup failure")):
            with self.assertRaisesRegex(ValueError, "startup failure"):
                benchmark.main()
        result = json.loads(output.read_bytes())
        self.assertFalse(result["complete"])
        self.assertEqual(result["samples"], [])
        self.assertIn("startup failure", result["error"])

    def test_collection_rejects_unscaled_fixture_and_missing_language_file(self):
        with self.assertRaisesRegex(ValueError, "expected 1000 materials, found 15"):
            benchmark.verify_scaled_collection(self.site, self.site, self.inventory, self.inventory, self.slugs, 1000)
        incomplete = dict(self.inventory)
        incomplete.pop(f"ru/{benchmark.GUIDE}/index.html")
        with self.assertRaisesRegex(ValueError, "Incomplete bilingual collection"):
            benchmark.verify_collection(incomplete, set(self.slugs))
        unrelated = {**self.inventory, "assets/extra.txt": deploy.digest(b"extra")}
        with self.assertRaisesRegex(ValueError, "Unexpected scaled fixture delta"):
            benchmark.verify_scaled_collection(self.site, self.site, self.inventory, unrelated, self.slugs, 15)

    def test_scenario_rejects_noop_guide_update_and_wrong_file_delta(self):
        with self.assertRaisesRegex(ValueError, "Unexpected guide-update fixture delta"):
            benchmark.verify_scenario(self.site, self.site, self.inventory, self.inventory,
                                      "guide-update", set(self.slugs))
        after = dict(self.inventory)
        after["sitemap.xml"] = deploy.digest(b"wrong changed output")
        with self.assertRaisesRegex(ValueError, "Unexpected single-file fixture delta"):
            benchmark.verify_scenario(self.site, self.site, self.inventory, after, "single-file", set(self.slugs))
        target = self.root / "single"
        benchmark.clone_tree(self.site, target)
        (target / "robots.txt").write_bytes((self.site / "robots.txt").read_bytes() + b"\n# benchmark\n")
        after = benchmark.checksum_inventory(target)
        self.assertEqual(benchmark.verify_scenario(self.site, target, self.inventory, after,
                                                  "single-file", set(self.slugs)),
                         {"added": [], "removed": [], "changed": ["robots.txt"]})

    def test_scaled_collection_checks_clone_payload_catalog_and_sitemap(self):
        target = self.root / "scaled"
        benchmark.clone_tree(self.site, target)
        templates = sorted(self.slugs)
        benchmark.add_guides(target, [("benchmark-0000", templates[0]), ("benchmark-0001", templates[1])])
        def verify():
            benchmark.verify_scaled_collection(self.site, target, self.inventory,
                                               benchmark.checksum_inventory(target), templates, 17)
        verify()
        for name, message in (("en/benchmark-0000/benchmark-0000.en.pdf", "payload"),
                              ("ru/index.html", "catalog"), ("sitemap.xml", "sitemap")):
            path = target / name
            data = path.read_bytes()
            for corrupted in (b"tiny", bytes([data[0] ^ 1]) + data[1:]):
                path.write_bytes(corrupted)
                with self.assertRaisesRegex(ValueError, f"Unexpected fixture {message}"):
                    verify()
            path.write_bytes(data)
        verify()

    def test_guide_update_rejects_shrink_and_same_size_payload_corruption(self):
        target = self.root / "updated"
        benchmark.clone_tree(self.site, target)
        benchmark.update_guide(target, benchmark.GUIDE)
        def verify():
            return benchmark.verify_scenario(self.site, target, self.inventory,
                                             benchmark.checksum_inventory(target), "guide-update", set(self.slugs))
        self.assertEqual(len(verify()["changed"]), 8)
        for path in benchmark.guide_paths(target, benchmark.GUIDE):
            data = path.read_bytes()
            for corrupted in (b"tiny", bytes([data[0] ^ 1]) + data[1:]):
                path.write_bytes(corrupted)
                with self.assertRaisesRegex(ValueError, "Unexpected fixture payload"):
                    verify()
            path.write_bytes(data)
        png = target / f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.png"
        data = bytearray(png.read_bytes())
        data[-13] ^= 1  # CRC of the inserted chunk
        png.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "Unexpected fixture payload"):
            verify()

    def test_add_and_delete_verify_the_same_representative_payload(self):
        target = self.root / "added"
        benchmark.clone_tree(self.site, target)
        benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
        def verify():
            after = benchmark.checksum_inventory(target)
            return (benchmark.verify_scenario(self.site, target, self.inventory, after, "guide-add", set(self.slugs)),
                    benchmark.verify_scenario(target, self.site, after, self.inventory, "guide-delete", set(self.slugs)))
        added, deleted = verify()
        self.assertEqual(added["added"], deleted["removed"])
        (target / f"ru/{benchmark.ADDED_GUIDE}/{benchmark.ADDED_GUIDE}.ru.svg").write_bytes(b"tiny")
        for scenario, before_site, after_site, before, after in (
                ("guide-add", self.site, target, self.inventory, benchmark.checksum_inventory(target)),
                ("guide-delete", target, self.site, benchmark.checksum_inventory(target), self.inventory)):
            with self.assertRaisesRegex(ValueError, "Unexpected fixture payload"):
                benchmark.verify_scenario(before_site, after_site, before, after, scenario, set(self.slugs))

    def add_section_catalogs(self):
        physics = {benchmark.GUIDE, "guide-00"}
        groups = {"physics-measurement": physics, "other": set(self.slugs) - physics}
        for language in benchmark.LANGUAGES:
            for section, slugs in groups.items():
                cards = []
                title = "Shared &amp; guide" if language == "en" else "Общий &amp; пример"
                for slug in sorted(slugs):
                    cards.append(f"""      <li>
        <a class="section-guide-card" href="/{language}/{slug}/">
          <img src="/{language}/{slug}/{slug}.{language}.svg" alt="" loading="lazy">
          <div>
            <h2>{title}</h2>
            <p>Description</p>
          </div>
        </a>
      </li>""")
                listing = "\n".join(cards)
                html = (f'<link href="/{self.css}">\n'
                        f'<p class="section-count">{benchmark.material_count(language, len(slugs))}</p>\n'
                        f'    <ul class="section-guide-list">\n{listing}\n    </ul>\n')
                benchmark.replace_file(self.site / language / "sections" / section / "index.html", html.encode())
        self.inventory = benchmark.checksum_inventory(self.site)

    def test_guide_add_and_delete_include_localized_section_catalogs(self):
        self.add_section_catalogs()
        target = self.root / "added"
        benchmark.clone_tree(self.site, target)
        benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
        after = benchmark.checksum_inventory(target)
        affected = {f"{language}/sections/physics-measurement/index.html" for language in benchmark.LANGUAGES}
        expected = benchmark.CATALOG_DELTA | affected
        added = benchmark.verify_scenario(self.site, target, self.inventory, after, "guide-add", set(self.slugs))
        deleted = benchmark.verify_scenario(target, self.site, after, self.inventory, "guide-delete", set(self.slugs))
        self.assertEqual(set(added["changed"]), expected)
        self.assertEqual(deleted["changed"], added["changed"])
        for language in benchmark.LANGUAGES:
            relative = f"{language}/sections/physics-measurement/index.html"
            listing = benchmark.read_section_listing(target / relative, language)
            self.assertEqual([card.slug for card in listing.cards],
                             [benchmark.ADDED_GUIDE, "guide-00", benchmark.GUIDE])
            self.assertEqual(len({card.title for card in listing.cards}), 1)
            untouched = f"{language}/sections/other/index.html"
            self.assertEqual(after[untouched], self.inventory[untouched])
        # A fixture generated by the previous implementation left the section unchanged.
        path = "en/sections/physics-measurement/index.html"
        (target / path).write_bytes((self.site / path).read_bytes())
        with self.assertRaisesRegex(ValueError, "Unexpected fixture section catalog"):
            benchmark.verify_scenario(self.site, target, self.inventory, benchmark.checksum_inventory(target),
                                      "guide-add", set(self.slugs))

    def add_section_homepages(self):
        self.add_section_catalogs()
        for language in benchmark.LANGUAGES:
            cards = []
            for slug, path in benchmark.section_catalogs(self.site)[language].items():
                count = len(benchmark.read_section_listing(path, language).cards)
                anchor = "uncategorized" if slug == "other" else f"section-{slug}"
                cards.append(f"""      <li>
        <a class="section-card" href="/{language}/sections/{slug}/">
          <img src="/assets/section-icons/{slug}.svg" width="48" height="48" alt="">
          <div>
            <h2 id="{anchor}">{slug}</h2>
            <p class="section-card-count">{benchmark.material_count(language, count)}</p>
          </div>
        </a>
      </li>""")
            listing = "\n".join(cards)
            benchmark.replace_file(self.site / language / "index.html",
                                   (f'<ul class="section-catalog">\n{listing}\n</ul>').encode())
        self.inventory = benchmark.checksum_inventory(self.site)

    def test_section_homepage_counts_in_added_and_scaled_collections(self):
        self.add_section_homepages()
        target = self.root / "added"
        benchmark.clone_tree(self.site, target)
        benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
        after = benchmark.checksum_inventory(target)
        for language in benchmark.LANGUAGES:
            path = target / language / "index.html"
            html = path.read_text()
            self.assertIn(f'<p class="section-card-count">{benchmark.material_count(language, 3)}</p>', html)
            self.assertIn(f'<p class="section-card-count">{benchmark.material_count(language, 13)}</p>', html)
        added = benchmark.verify_scenario(self.site, target, self.inventory, after, "guide-add", set(self.slugs))
        deleted = benchmark.verify_scenario(target, self.site, after, self.inventory, "guide-delete", set(self.slugs))
        self.assertEqual(added["changed"], deleted["changed"])
        path = target / "ru/index.html"
        original = path.read_bytes()
        path.write_bytes(original.replace(b'3 ', b'99 ', 1))
        with self.assertRaisesRegex(ValueError, "Unexpected fixture homepage catalog"):
            benchmark.verify_scenario(self.site, target, self.inventory, benchmark.checksum_inventory(target),
                                      "guide-add", set(self.slugs))
        scaled = self.root / "scaled"
        benchmark.clone_tree(self.site, scaled)
        templates = sorted(self.slugs)
        benchmark.add_guides(scaled, [("benchmark-0000", templates[0]), ("benchmark-0001", templates[1])])
        benchmark.verify_scaled_collection(self.site, scaled, self.inventory,
                                          benchmark.checksum_inventory(scaled), templates, 17)

    def test_homepage_verifier_rejects_generator_errors_independently(self):
        self.add_section_homepages()
        calculate = benchmark.catalog_section_counts
        replace_counts = benchmark.replace_catalog_section_counts

        def overcount(counts):
            return {slug: (before, after + (after > before)) for slug, (before, after) in counts.items()}

        def incorrect_calculation(root, language, additions):
            return overcount(calculate(root, language, additions))

        def incorrect_replacement(html, language, counts):
            return replace_counts(html, language, overcount(counts))

        def incorrect_markup(html, language, counts):
            return replace_counts(html, language, counts).replace(b">physics-measurement</h2>",
                                                                  b">wrong section name</h2>")

        faults = (
            ("catalog_section_counts", incorrect_calculation, b'<p class="section-card-count">4 guides</p>'),
            ("replace_catalog_section_counts", incorrect_replacement, b'<p class="section-card-count">4 guides</p>'),
            ("replace_catalog_section_counts", incorrect_markup, b">wrong section name</h2>"),
        )
        for index, (helper, fault, wrong_markup) in enumerate(faults):
            with self.subTest(fault=fault.__name__):
                target = self.root / f"fault-{index}"
                benchmark.clone_tree(self.site, target)
                with patch.object(benchmark, helper, side_effect=fault):
                    benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
                    self.assertIn(wrong_markup, (target / "en/index.html").read_bytes())
                    after = benchmark.checksum_inventory(target)
                    with self.assertRaisesRegex(ValueError, "Unexpected fixture homepage catalog"):
                        benchmark.verify_scenario(self.site, target, self.inventory, after, "guide-add", set(self.slugs))

    def add_recent_homepages(self):
        self.add_section_homepages()
        self.recent_slugs = sorted(self.slugs)[:4]
        for language in benchmark.LANGUAGES:
            for path in benchmark.section_catalogs(self.site)[language].values():
                path.write_bytes(path.read_bytes().replace(b' alt="" loading="lazy"',
                                                           b' width="210" height="297" alt="" loading="lazy"'))
            cards = {card.slug: card.markup for path in benchmark.section_catalogs(self.site)[language].values()
                     for card in benchmark.read_section_listing(path, language).cards}
            listing = b"\n".join(cards[slug].replace(b"<h2>", b"<h3>").replace(b"</h2>", b"</h3>")
                                 for slug in self.recent_slugs)
            heading = "Recently published" if language == "en" else "Новые материалы"
            path = self.site / language / "index.html"
            path.write_bytes(path.read_bytes() + b'\n    <section class="recently-published">\n'
                             + f'      <h2>{heading}</h2>\n'.encode() + b'      <ul class="section-guide-list">\n'
                             + listing + b'\n      </ul>\n    </section>')
        self.inventory = benchmark.checksum_inventory(self.site)

    def recent_fixture_slugs(self, site, language):
        html = (site / language / "index.html").read_bytes()
        block = html.split(b'<section class="recently-published">', 1)[1].split(b"</section>", 1)[0]
        return [slug.decode() for slug in re.findall(rb'href="/' + language.encode() + rb'/([^/]+)/"', block)]

    def test_recent_homepage_add_delete_and_preserved_updates(self):
        self.add_recent_homepages()
        target = self.root / "added"
        benchmark.clone_tree(self.site, target)
        benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
        after = benchmark.checksum_inventory(target)
        added = benchmark.verify_scenario(self.site, target, self.inventory, after, "guide-add", set(self.slugs))
        deleted = benchmark.verify_scenario(target, self.site, after, self.inventory, "guide-delete", set(self.slugs))
        self.assertEqual(added["changed"], deleted["changed"])
        for language in benchmark.LANGUAGES:
            self.assertEqual(self.recent_fixture_slugs(target, language), [benchmark.ADDED_GUIDE, *self.recent_slugs[:3]])
            template = benchmark.section_cards_by_slug(self.site, language)[benchmark.GUIDE].markup
            preview = f'/{language}/{benchmark.ADDED_GUIDE}/{benchmark.ADDED_GUIDE}.{language}.svg'.encode()
            html = (target / language / "index.html").read_bytes()
            self.assertIn(preview + b'" width="210" height="297"', html)
            self.assertIn(template.split(b"<p>")[1].split(b"</p>")[0], html)
        updated = self.root / "updated"
        benchmark.clone_tree(self.site, updated)
        benchmark.update_guide(updated, benchmark.GUIDE)
        benchmark.verify_scenario(self.site, updated, self.inventory, benchmark.checksum_inventory(updated),
                                  "guide-update", set(self.slugs))
        for language in benchmark.LANGUAGES:
            self.assertEqual(self.recent_fixture_slugs(updated, language), self.recent_slugs)

    def test_recent_homepage_scaled_collection_orders_same_day_additions_and_limits_cards(self):
        self.add_recent_homepages()
        target = self.root / "scaled"
        benchmark.clone_tree(self.site, target)
        templates = sorted(self.slugs)
        additions = [(f"benchmark-{index:04d}", templates[index]) for index in range(5)]
        benchmark.add_guides(target, list(reversed(additions)))
        benchmark.verify_added_guides(self.site, target, list(reversed(additions)))
        expected = [slug for slug, _ in additions[:4]]
        for language in benchmark.LANGUAGES:
            self.assertEqual(self.recent_fixture_slugs(target, language), expected)
        scaled = self.root / "scaled-ordered"
        benchmark.clone_tree(self.site, scaled)
        benchmark.add_guides(scaled, additions)
        benchmark.verify_scaled_collection(self.site, scaled, self.inventory, benchmark.checksum_inventory(scaled),
                                          templates, 20)

    def test_recent_homepage_verifier_rejects_stale_order_and_localized_preview_independently(self):
        self.add_recent_homepages()
        replace_recent = benchmark.replace_recent_cards

        def incorrect_preview(site, html, language, additions):
            updated = replace_recent(site, html, language, additions)
            return updated.replace(f'/{language}/{benchmark.ADDED_GUIDE}/{benchmark.ADDED_GUIDE}.{language}.svg'.encode(),
                                   b'/en/wrong/wrong.en.svg')

        def wrong_order(site, html, language, additions):
            updated = replace_recent(site, html, language, additions)
            start = updated.index(b'<section class="recently-published">')
            cards = list(re.finditer(rb'      <li>.*?</li>', updated[start:], re.DOTALL))
            first, second = cards[:2]
            return (updated[:start + first.start()] + second[0] + updated[start + first.end():start + second.start()]
                    + first[0] + updated[start + second.end():])

        faults = (lambda site, html, language, additions: html, incorrect_preview, wrong_order)
        for index, fault in enumerate(faults):
            with self.subTest(fault=index):
                target = self.root / f"recent-fault-{index}"
                benchmark.clone_tree(self.site, target)
                with patch.object(benchmark, "replace_recent_cards", side_effect=fault):
                    benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
                    with self.assertRaisesRegex(ValueError, "Unexpected fixture homepage catalog"):
                        benchmark.verify_scenario(self.site, target, self.inventory, benchmark.checksum_inventory(target),
                                                  "guide-add", set(self.slugs))

    def test_recent_homepage_verifier_rejects_different_source_language_order(self):
        self.add_recent_homepages()
        path = self.site / "ru/index.html"
        html = path.read_bytes()
        start = html.index(b'<section class="recently-published">')
        first, second = list(re.finditer(rb'      <li>.*?</li>', html[start:], re.DOTALL))[:2]
        path.write_bytes(html[:start + first.start()] + second[0] + html[start + first.end():start + second.start()]
                         + first[0] + html[start + second.end():])
        target = self.root / "added"
        benchmark.clone_tree(self.site, target)
        benchmark.add_guides(target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])
        with self.assertRaisesRegex(ValueError, "Unexpected bilingual fixture recently published order"):
            benchmark.verify_added_guides(self.site, target, [(benchmark.ADDED_GUIDE, benchmark.GUIDE)])

    def test_scaled_section_verifier_rejects_generator_errors_outside_recent_cards(self):
        self.add_recent_homepages()
        templates = sorted(self.slugs)
        additions = [(f"benchmark-{index:04d}", templates[index]) for index in range(5)]
        clone = benchmark.clone_section_card

        def incorrect_card(card, slug, language):
            generated = clone(card, slug, language)
            if slug == "benchmark-0004" and language == "ru":
                generated = replace(generated, markup=generated.markup.replace(b"<p>Description</p>", b"<p>Wrong description</p>"))
            return generated

        target = self.root / "scaled-fault"
        benchmark.clone_tree(self.site, target)
        with patch.object(benchmark, "clone_section_card", side_effect=incorrect_card):
            benchmark.add_guides(target, additions)
            self.assertNotIn("benchmark-0004", self.recent_fixture_slugs(target, "ru"))
            self.assertIn(b"Wrong description", benchmark.section_cards_by_slug(target, "ru")["benchmark-0004"].markup)
            with self.assertRaisesRegex(ValueError, "Unexpected fixture section catalog"):
                benchmark.verify_scaled_collection(self.site, target, self.inventory, benchmark.checksum_inventory(target),
                                                  templates, 20)

    def test_scaled_collection_checks_section_counts_and_card_order(self):
        self.add_section_catalogs()
        target = self.root / "scaled"
        benchmark.clone_tree(self.site, target)
        templates = sorted(self.slugs)
        additions = [("benchmark-0000", templates[0]), ("benchmark-0001", templates[1])]
        benchmark.add_guides(target, additions)

        def verify():
            benchmark.verify_scaled_collection(self.site, target, self.inventory,
                                               benchmark.checksum_inventory(target), templates, 17)

        verify()
        for language in benchmark.LANGUAGES:
            for section in ("physics-measurement", "other"):
                path = target / language / "sections" / section / "index.html"
                self.assertNotEqual(path.read_bytes(), (self.site / path.relative_to(target)).read_bytes())
        path = target / "ru/sections/physics-measurement/index.html"
        original = path.read_bytes()
        listing = benchmark.read_section_listing(path, "ru")
        count = benchmark.material_count("ru", len(listing.cards)).encode()
        path.write_bytes(original.replace(count, b"999", 1))
        with self.assertRaisesRegex(ValueError, "Unexpected fixture section material count"):
            verify()
        first, second = listing.cards[:2]
        changed = original.replace(first.markup, b"<!-- card -->", 1).replace(second.markup, first.markup, 1)
        path.write_bytes(changed.replace(b"<!-- card -->", second.markup, 1))
        with self.assertRaisesRegex(ValueError, "Unexpected fixture section card order"):
            verify()
        path.write_bytes(original)
        verify()

    def test_single_file_and_css_require_exact_payload(self):
        target = self.root / "single"
        benchmark.clone_tree(self.site, target)
        (target / "robots.txt").write_bytes(b"tiny")
        with self.assertRaisesRegex(ValueError, "Unexpected single-file fixture payload"):
            benchmark.verify_scenario(self.site, target, self.inventory,
                                      benchmark.checksum_inventory(target), "single-file", set(self.slugs))
        target = self.root / "css"
        benchmark.clone_tree(self.site, target)
        benchmark.change_css(target)
        after = benchmark.checksum_inventory(target)
        benchmark.verify_scenario(self.site, target, self.inventory, after, "css", set(self.slugs))
        current = stylesheet.active_path(after)
        replacement = b"tiny"
        wrong = stylesheet.versioned_path(deploy.digest(replacement))
        (target / current).unlink()
        (target / wrong).write_bytes(replacement)
        for path in target.rglob("*.html"):
            path.write_bytes(path.read_bytes().replace(current.encode(), wrong.encode()))
        with self.assertRaisesRegex(ValueError, "Unexpected CSS fixture payload"):
            benchmark.verify_scenario(self.site, target, self.inventory,
                                      benchmark.checksum_inventory(target), "css", set(self.slugs))

    def test_nested_single_file_fixture_changes_only_expected_content(self):
        with closing(benchmark.scenarios(self.site, self.root, 15, ["single-nested-file"])) as cases:
            name, base, target, size = next(cases)
            self.assertEqual((name, size), ("single-nested-file", 15))
            path = target / benchmark.NESTED_FILE
            data = path.read_bytes()
            self.assertEqual(len(data) - (base / benchmark.NESTED_FILE).stat().st_size, 496)
            def verify():
                return benchmark.verify_scenario(base, target, self.inventory, benchmark.checksum_inventory(target),
                                                 name, set(self.slugs))
            self.assertEqual(verify(), {"added": [], "changed": [benchmark.NESTED_FILE], "removed": []})
            path.write_bytes(data[:-1] + b"!")
            with self.assertRaisesRegex(ValueError, "Unexpected nested single-file fixture payload"):
                verify()
            path.write_bytes(data)
            (target / "robots.txt").write_bytes(b"unexpected change")
            with self.assertRaisesRegex(ValueError, "Unexpected single-nested-file fixture delta"):
                verify()

    def test_matrix_rejects_inapplicable_case_missing_and_duplicate_sample(self):
        with self.assertRaisesRegex(ValueError, "require --sizes 15"):
            benchmark.benchmark_plan([1000], ["repeat", "css"], 1)
        with self.assertRaisesRegex(ValueError, "no applicable scenario"):
            benchmark.benchmark_plan([15, 1000], ["css"], 1)
        plan = benchmark.benchmark_plan([15, 100], ["repeat", "css", "guide-delete"], 2)
        self.assertEqual(len(plan), 8)
        samples = [{"materials": size, "scenario": name, "repeat": rep, "verified": True} for size, name, rep in plan]
        benchmark.verify_matrix(samples, plan)
        for invalid in (samples[:-1], samples + [samples[0]], [{**samples[0], "verified": False}] + samples[1:]):
            with self.assertRaisesRegex(ValueError, "Incomplete benchmark matrix"):
                benchmark.verify_matrix(invalid, plan)

    def netem_queue(self):
        return {"kind": "netem", "handle": "1:", "root": True, "drops": 0,
                "options": {"limit": 10000, "delay": {"delay": 0.003, "jitter": 0, "correlation": 0},
                            "rate": {"rate": 6250000, "packetoverhead": 0, "cellsize": 0, "celloverhead": 0},
                            "ecn": False, "gap": 0, "seed": 42}}

    def netem_profile(self, queue):
        return {"name": "wan-6ms", "one_way_delay_ms": 3, "rate_mbit_s": 50, "qdisc_before": [queue]}

    def test_network_profile_rejects_preexisting_shaping_and_drift(self):
        queue = self.netem_queue()
        with patch.object(benchmark, "qdisc_stats", return_value=[queue]):
            with self.assertRaisesRegex(ValueError, "unshaped interface"):
                benchmark.network_profile("loopback")
        profile = self.netem_profile(queue)
        benchmark.verify_qdisc("wan-6ms", profile, [queue])
        with self.assertRaisesRegex(ValueError, "profile changed"):
            benchmark.verify_qdisc("wan-6ms", profile, [{**queue, "handle": "2:"}])
        with self.assertRaisesRegex(ValueError, "Packet loss"):
            benchmark.verify_qdisc("wan-6ms", profile, [{**queue, "drops": 1}])
        with self.assertRaisesRegex(ValueError, "netem parameters"):
            benchmark.verify_qdisc("wan-6ms", profile, [{**queue, "options": {**queue["options"], "rate": {"rate": 1}}}])

    def test_initial_netem_queue_rejects_extra_impairments_and_wrong_limit(self):
        queue = self.netem_queue()
        for extra in ({"duplicate": {"duplicate": 0.05, "correlation": 0}}, {"limit": 1},
                      {"loss": {"random": 0.01}}, {"reorder": {"reorder": 0.02}},
                      {"corrupt": {"corrupt": 0.01}}, {"ecn": True}, {"gap": 3},
                      {"rate": {**queue["options"]["rate"], "packetoverhead": 20}}):
            invalid = {**queue, "options": {**queue["options"], **extra}}
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "netem parameters"):
                benchmark.verify_qdisc("wan-6ms", self.netem_profile(invalid), [invalid])

    def test_worker_rejects_requested_wan_running_loopback(self):
        args = benchmark.parse_args(["--artifact", "site.zip", "--artifact-metadata", "artifact.json",
                                     "--run-metadata", "run.json", "--commit", self.commit, "--output", str(self.root / "results.json"),
                                     "--profile", "wan-6ms", "--sizes", "15", "--scenarios", "repeat"])
        queue = {"kind": "noqueue", "root": True, "options": {}, "handle": "0:", "drops": 0}
        wrong = {"name": "loopback", "one_way_delay_ms": 0, "rate_mbit_s": None, "qdisc_before": [queue]}
        report = benchmark.initial_report(args)
        with patch.object(benchmark, "require_isolated"), patch.object(benchmark, "environment", return_value={}), \
                patch.object(benchmark, "network_profile", return_value=wrong), patch.object(benchmark, "run_benchmark") as run:
            with self.assertRaisesRegex(ValueError, "Actual network profile differs"):
                benchmark.run_worker(args, report, self.root / "log")
            run.assert_not_called()
        self.assertFalse(json.loads(args.output.read_bytes())["complete"])

    def test_worker_hashes_the_same_complete_source_inventory_as_launcher(self):
        build_image = (launcher.REPOSITORY / "build-env/image.lock").read_text().strip()
        with patch.dict(sys.modules, {"paramiko": SimpleNamespace(__version__="test")}), \
                patch.dict(os.environ, {"BENCHMARK_BUILD_ENV_IMAGE": build_image}), \
                patch.object(benchmark, "source_only_python", return_value=True), \
                patch.object(benchmark.subprocess, "run", return_value=SimpleNamespace(stdout="", stderr="OpenSSH test")):
            environment = benchmark.environment()
        self.assertIn("github_api_transport.py", environment["code_sha256"])
        self.assertIn("section_catalog.py", environment["code_sha256"])
        self.assertEqual(environment["code_sha256"], launcher.code_identity())

    def host_sample(self, scenario, size, archives, omitted_check=None):
        with tempfile.TemporaryDirectory(dir=self.root) as temporary:
            directory = Path(temporary)
            before_site = directory / "base"
            benchmark.clone_tree(self.site, before_site)
            templates = sorted(self.slugs)
            if size > 15:
                benchmark.add_guides(before_site, [(f"benchmark-{index:04d}", templates[index % len(templates)])
                                                  for index in range(size - 15)])
            with closing(benchmark.scenarios(before_site, directory, size, [scenario])) as scenarios:
                _, before_site, after_site, count = next(scenarios)
                before = benchmark.checksum_inventory(before_site)
                after = benchmark.checksum_inventory(after_site)
                groups = deploy.classify_paths(before, after)
                delta = {name: groups[name] for name in ("added", "changed", "removed")}
                before_fixture = benchmark.verified_fixture_size(before_site, before)
                after_fixture = benchmark.verified_fixture_size(after_site, after)
                expected, lengths, backup_files = benchmark.expected_release_sample(before_site, after_site, before, after, before_fixture, after_fixture,
                                                                     self.commit, scenario, count, 1, delta)
                updates = {path: (after_site / path).read_bytes() for path in delta["added"] + delta["changed"]}
                previous_manifest = deploy.release_manifest(before, self.commit)
                manifest = deploy.release_manifest(after, expected["target_commit"])
                before_read = [(deploy.MANIFEST, previous_manifest, "control")] + [
                    (path, (before_site / path).read_bytes(), "content") for path, states in expected["affected_checksums"].items()
                    if states["before"] is not None]
                final_read = [(deploy.MANIFEST, manifest, "control"), (self.css, (self.site / self.css).read_bytes(), "content"),
                              *((path, data, "content") for path, data in updates.items())]
                paths = before.keys() | after.keys()
                plan = {"schema": deploy.RETAINED_CSS_SCHEMA, "commit": expected["target_commit"], "run_id": "100", "run_attempt": "1",
                        "before": {path: before.get(path) for path in paths} | {deploy.MANIFEST: deploy.digest(previous_manifest)},
                        "after": {path: after.get(path) for path in paths} | {deploy.MANIFEST: deploy.digest(manifest)}}
                plan["directories"] = {path: (before_site / path).is_dir() for path in deploy.parent_directories(deploy.affected_paths(plan))}
                marker = deploy.transaction_marker(plan)
                backup = directory / "recovery"
                for path in delta["changed"] + delta["removed"]:
                    benchmark.replace_file(backup / "files" / path, (before_site / path).read_bytes())
                benchmark.replace_file(backup / "files" / deploy.MANIFEST, previous_manifest)
                benchmark.replace_file(backup / "manifest-after.json", manifest)
                benchmark.replace_file(backup / "plan.json", deploy.json_bytes(plan))
                _, handoff = benchmark.archive_handoff(backup)
                archive = archives / benchmark.recovery_archive_name(count, scenario, 1)
                backup.with_suffix(".zip").rename(archive)
                benchmark.verify_recovery_archive(archive, handoff, backup_files)
        prepared = self.upload_step("prepare", self.lock_uploads())
        published = self.upload_step("publish", self.lock_uploads() + self.release_uploads(manifest, marker, updates.values()))
        for step in (prepared, published):
            step["files"] = {name: len(paths) for name, paths in groups.items()}
        prepared_release = [] if omitted_check == "prepare_lock_ownership" else self.lock_uploads()
        prepared_reads = {"preparation": [event for event in before_read if event[0] != self.css],
                          "lock_release": prepared_release}
        self.add_downloads(prepared, prepared["observed_uploads"] + [event for events in prepared_reads.values() for event in events])
        published["verification_pass"] = 3
        pre_apply = before_read if omitted_check != "pre_apply" else []
        first = final_read if omitted_check != "first_post_apply" else []
        after_marker = [(deploy.PENDING, marker, "control")]
        live_paths = {path for _, path in benchmark.expected_live_mutations(expected["affected_checksums"], "publish", False)}
        if omitted_check != "reused_css_recheck":
            after_marker.extend(read for read in before_read if read[0] == self.css)
        if omitted_check != "live_recheck":
            after_marker.extend(read for read in before_read if read[0] in live_paths)
        published_release = [] if omitted_check == "publish_lock_ownership" else self.lock_uploads()
        marker_release = [] if omitted_check == "final_marker_recheck" else [(deploy.PENDING, marker, "control")]
        published_reads = {
            "preparation": [] if omitted_check == "pre_staging_files" else before_read,
            "pre_apply": pre_apply,
            "pre_record": [] if omitted_check == "pre_record_manifest" else [(deploy.MANIFEST, previous_manifest, "control")],
            "after_marker": after_marker,
            "activation_manifest": [] if omitted_check == "activation_manifest" else [(deploy.MANIFEST, previous_manifest, "control")],
            "finish_gate": [] if omitted_check == "finish_entry_gate" else [(deploy.PENDING, marker, "control")],
            "marker_release": marker_release,
            "cleanup_lock": [] if omitted_check == "cleanup_lock" else self.lock_uploads(),
            "cleanup_manifest": [] if omitted_check == "cleanup_manifest" else [(deploy.MANIFEST, manifest, "control")],
            "lock_release": published_release,
        }
        self.add_downloads(published, published["observed_uploads"] + [event for events in published_reads.values() for event in events],
                           earlier=first, final=final_read)
        published["missing_paths"] = [{"path": path, "verification_pass": number}
                                      for number in ((3,) if omitted_check in {"first_post_apply", "first_post_apply_absence"} else (1, 3))
                                      for path in delta["removed"] if stylesheet.path_digest(path) is None]
        benchmark.verify_uploads(prepared, before, before)
        benchmark.verify_uploads(published, before, after, manifest=manifest, marker=marker)
        benchmark.verify_downloads(prepared, before, after, [previous_manifest])
        benchmark.verify_downloads(published, before, after, [previous_manifest, manifest], marker=marker)
        published["phase_seconds"]["verification"] = 0.1
        publication = benchmark.combine([prepared, published])
        publication["script_seconds"] = publication["active_seconds"]
        publication["active_seconds"] += 0.1
        sample = {**expected, "materials": count, "scenario": scenario, "repeat": 1, "verified": True,
                  "steps": [prepared, published], "local_artifact_handoff": {**handoff, "seconds": 0.1}, "publication": publication,
                  "verified_release": {"checked_public_files": len(after), "retained_stylesheets": [],
                                       "manifest_sha256": deploy.digest(manifest)}}
        expected_http = benchmark.expected_http_checks(sample["affected_checksums"], sample["canonical_checksums"],
                                                       "after", sample["manifest_after_sha256"], "publish", False)
        self.add_http(published, expected_http, lengths=lengths)
        for step, reads in ((prepared, prepared_reads), (published, published_reads)):
            step["operation_timings"] = self.timing_evidence(step)
            phase_reads = {name: [{"path": path, "scope": scope, "bytes": len(data), "sha256": deploy.digest(data),
                                   "verification_pass": 0} for path, data, scope in events] for name, events in reads.items()}
            self.host_protocol_evidence(step, expected["affected_checksums"], plan["directories"], phase_reads, omitted_check)
        publication.update(benchmark.combine([prepared, published]))
        publication["script_seconds"] = publication["active_seconds"]
        publication["active_seconds"] += 0.1
        return sample

    def scale_step_timings(self, step, factor):
        def intervals(value):
            if isinstance(value, dict):
                for item in value.values():
                    intervals(item)
            elif isinstance(value, list):
                if len(value) == 3 and type(value[2]) is bool:
                    value[0] *= factor
                    value[1] *= factor
                else:
                    for item in value:
                        intervals(item)

        def durations(value):
            for key, entry in value.items():
                if isinstance(entry, dict):
                    durations(entry)
                elif key not in ("count", "exceptions"):
                    value[key] = entry * factor

        step["active_seconds"] *= factor
        for field in ("phase_seconds", "observed_client_seconds_by_phase", "observed_ssh_seconds", "operation_timings"):
            durations(step[field])
        for span in step["phase_intervals"]:
            span[1] *= factor
            span[2] *= factor
        for field in ("operation_intervals", "observed_client_intervals_by_phase", "observed_ssh_intervals",
                      "observed_sftp_channels", "instrumented_sftp_channels"):
            intervals(step[field])
        for event in step["sftp_verification_evidence"]:
            intervals(event["interval"])
        for channel in step["wire_calls"]:
            for call in channel:
                intervals(call["interval"])
                for packet in call["packets"]:
                    packet["started"] *= factor
                    packet["completed"] *= factor
        for response in step["http_responses"]:
            response["observed_started_seconds"] *= factor
            response["observed_completed_seconds"] *= factor

    def sample_windows(self, sample, start):
        unmeasured_gap = 0.01
        previous = start + unmeasured_gap
        steps = sample["steps"]
        for measurement, duration_key in ((steps[0], "active_seconds"), (sample["local_artifact_handoff"], "seconds"),
                                          *((step, "active_seconds") for step in steps[1:])):
            end = previous + measurement[duration_key]
            measurement["measurement_window"] = [previous, end]
            previous = end + unmeasured_gap
        sample["measurement_window"] = [start, previous]

    def host_report(self, scenario="repeat", sizes=(15,), *, profile="loopback", omitted_check=None):
        args = benchmark.parse_args(["--artifact", "site.zip", "--artifact-metadata", "artifact.json",
                                     "--run-metadata", "run.json", "--commit", self.commit, "--output", str(self.root / "results.json"),
                                     "--profile", profile, "--sizes", *map(str, sizes), "--scenarios", scenario, "--repeats", "1"])
        artifact = self.artifact_args()
        args.artifact, args.artifact_metadata, args.run_metadata = artifact.artifact, artifact.artifact_metadata, artifact.run_metadata
        with tempfile.TemporaryDirectory(dir=self.root) as temporary:
            _, _, provenance = benchmark.verified_source(args, Path(temporary))
        shaped = profile != "loopback"
        queue = self.netem_queue() if shaped else {"kind": "noqueue", "root": True, "options": {}, "handle": "0:", "drops": 0}
        def counters(index):
            return [{**queue, "bytes": index * 3 * 1024 * 1024 if shaped else 0, "packets": index * 200 if shaped else 0}]

        def calibration(start, index):
            intervals = [[start + 0.1 + j * 0.01, start + 0.109 + j * 0.01] for j in range(20)]
            upload, download = [start + 0.4, start + 0.9], [start + 1, start + 1.5]
            return {"samples": 20, "readings_seconds": [0.009] * 20, "median_seconds": 0.009,
                    "min_seconds": 0.009, "max_seconds": 0.009, "probe_bytes": benchmark.CALIBRATION_BYTES,
                    "wire_uploaded_bytes": benchmark.CALIBRATION_BYTES, "wire_downloaded_bytes": benchmark.CALIBRATION_BYTES,
                    "probe_sha256": deploy.digest(bytes(benchmark.CALIBRATION_BYTES)), "upload_seconds": 0.5,
                    "download_seconds": 0.5, "measurement_window": [start, start + 2], "reading_intervals": intervals,
                    "upload_interval": upload, "download_interval": download,
                    "qdisc_before": counters(index), "qdisc_after": counters(index + 1)}

        report = benchmark.initial_report(args)
        archives = launcher.recovery_archive_directory(args.output, report["benchmark_run_id"])
        archives.mkdir()
        samples = [self.host_sample(scenario, size, archives, omitted_check) for size in sizes]
        next_start = 4
        for index, sample in enumerate(samples):
            if shaped:
                for step in sample["steps"]:
                    # The 100-material manifest needs additional sequential
                    # packets in the synthetic call. Keep every packet above
                    # the configured RTT and serialization floor.
                    factor = max(10, *(max(0.006, packet["bytes"] * 8 / 50_000_000) /
                                       (packet["completed"] - packet["started"])
                                       for channel in step["wire_calls"] for call in channel for packet in call["packets"]))
                    self.scale_step_timings(step, factor)
                sample["publication"].update(benchmark.combine(sample["steps"]))
                sample["publication"]["script_seconds"] = sample["publication"]["active_seconds"]
                sample["publication"]["active_seconds"] += sample["local_artifact_handoff"]["seconds"]
            self.sample_windows(sample, next_start)
            next_start = sample["measurement_window"][1] + 1
            sample.update(network_qdisc_before=counters(index + 1), network_qdisc_after=counters(index + 2))
        last_start = next_start
        delay, rate = benchmark.NETWORK_PROFILES[profile]
        profile = {"name": profile, "one_way_delay_ms": delay, "rate_mbit_s": rate or None,
                   "qdisc_before": counters(0), "qdisc_after": counters(len(samples) + 2),
                   "measurement_window": [0, last_start + 3]}
        identity = launcher.code_identity()
        recipe = benchmark.checksum(launcher.REPOSITORY / "scripts/benchmark.Dockerfile")
        image = (launcher.REPOSITORY / "build-env/image.lock").read_text().strip()
        report = {**report, "worker_complete": True, "source_commit": self.commit,
                  "source_fixture": benchmark.verified_fixture_size(self.site, self.inventory),
                  "source_guide_bytes": {slug: sum(path.stat().st_size for path in benchmark.guide_paths(self.site, slug)) for slug in self.slugs},
                  "launcher_sha256": identity["run_deployment_benchmark.py"],
                  "environment": {"code_sha256": identity, "dockerfile_sha256": recipe, "build_image": image, "source_only_python": True,
                                  "sftp_lstat_latency": calibration(1, 0), "sftp_lstat_latency_after": calibration(last_start, len(samples) + 1)},
                  "expected_matrix": [list(case) for case in benchmark.benchmark_plan(args.sizes, args.scenarios, args.repeats)],
                  "samples": samples, "network_profile": profile,
                  "scalability": benchmark.verify_scalability(samples), "source": provenance}
        return report, args, identity, recipe, image

    def test_host_rejects_nested_fixture_hash_different_from_source(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        report["samples"][0]["affected_checksums"][benchmark.NESTED_FILE]["before"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "affected_checksums differs from authenticated fixture"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_incorrect_source_provenance(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for field in ("artifact_id", "run_id", "artifact_metadata_sha256", "run_metadata_sha256", "source_manifest_sha256"):
            with self.subTest(field=field):
                wrong = copy.deepcopy(report)
                wrong["source"][field] = 0 if field.endswith("_id") else "0" * 64
                with self.assertRaisesRegex(ValueError, "Worker source provenance differs"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_consistently_forged_release_identity_and_public_gate(self):
        def substitute(value, replacements):
            if isinstance(value, str):
                return replacements.get(value, value)
            if isinstance(value, dict):
                return {replacements.get(key, key): substitute(item, replacements) for key, item in value.items()}
            if isinstance(value, list):
                return [substitute(item, replacements) for item in value]
            return value

        for scenario, sizes in (("repeat", (15, 100)), ("single-file", (15,)), ("single-nested-file", (15,))):
            report, args, identity, recipe, image = self.host_report(scenario, sizes)
            launcher.verify_result(report, args, identity, recipe, image)
            sample = report["samples"][-1]
            for field, digest in (("target_commit", "0" * 40), ("manifest_before_sha256", "0" * 64),
                                  ("manifest_after_sha256", "1" * 64), ("transaction_marker_sha256", "2" * 64)):
                with self.subTest(scenario=scenario, size=sample["materials"], field=field):
                    wrong = copy.deepcopy(report)
                    wrong["samples"][-1] = substitute(sample, {sample[field]: digest})
                    with self.assertRaisesRegex(ValueError, f"Worker {field} differs from authenticated fixture"):
                        launcher.verify_result(wrong, args, identity, recipe, image)
            wrong = copy.deepcopy(report)
            hash_value = sample["canonical_checksums"]["index.html"]["before"]
            wrong["samples"][-1] = substitute(sample, {hash_value: "3" * 64})
            with self.assertRaisesRegex(ValueError, "Worker canonical_checksums differs from authenticated fixture"):
                launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_forged_fixture_sizes_and_backup_inventory(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file", (15, 100))
        launcher.verify_result(report, args, identity, recipe, image)
        for field in ("source_fixture", "source_guide_bytes"):
            wrong = copy.deepcopy(report)
            wrong[field] = {}
            with self.assertRaisesRegex(ValueError, "Worker source fixture inventory differs"):
                launcher.verify_result(wrong, args, identity, recipe, image)
        for field, value in (("manifest_after_bytes", 1), ("public_bytes_before", 1), ("fixture_after", {}), ("backup", {})):
            wrong = copy.deepcopy(report)
            wrong["samples"][-1][field] = value
            with self.assertRaisesRegex(ValueError, f"Worker {field} differs from authenticated fixture"):
                launcher.verify_result(wrong, args, identity, recipe, image)

    def change_download_length(self, sample, step, event, new_length=0):
        delta = new_length - event["bytes"]
        event["bytes"] = new_length
        key = (event["path"], event["scope"], event["verification_pass"])
        wire = next(item for item in step["wire_downloads"] if (item["path"], item["scope"], item["verification_pass"]) == key)
        wire["bytes"] += delta
        if event["verification_pass"]:
            native = next(item for item in step["sftp_verification_evidence"]
                          if item["operation"] == "read" and item["path"] == event["path"]
                          and item["verification_pass"] == event["verification_pass"] and item["sha256"] == event["sha256"])
            native["bytes"] = new_length
        step["wire_read_bytes"] += delta
        field = f"{event['scope']}_downloaded"
        step["sftp_bytes"][field] += delta
        sample["publication"]["sftp_bytes"][field] += delta

    def test_host_rejects_consistent_zero_length_claims_for_verified_payloads(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        for path in ("", deploy.MANIFEST, benchmark.NESTED_FILE):
            with self.subTest(http_path=path):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                response = next(item for item in step["http_responses"] if item["path"] == path)
                response.update(bytes=0, reported_bytes=0, content_length=0)
                next(item for item in step["http_requests"] if item["target"] == response["target"])["content_length"] = 0
                with self.assertRaisesRegex(ValueError, "Measured payload length differs from verified bytes"):
                    launcher.verify_result(wrong, args, identity, recipe, image)
        for path in (deploy.MANIFEST, benchmark.NESTED_FILE):
            with self.subTest(sftp_path=path):
                wrong = copy.deepcopy(report)
                sample = wrong["samples"][0]
                step = sample["steps"][1]
                event = next(item for item in step["verified_downloads"] if item["path"] == path
                             and item["verification_pass"] == step["verification_pass"])
                self.change_download_length(sample, step, event)
                wrong["scalability"] = benchmark.verify_scalability(wrong["samples"])
                with self.assertRaisesRegex(ValueError, "Measured payload length differs from verified bytes"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_consistently_forged_staged_control_lengths_and_dynamic_payload(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        for role in ("manifest", "lock", "pending"):
            with self.subTest(role=role):
                wrong = copy.deepcopy(report)
                sample = wrong["samples"][0]
                step = sample["steps"][1]
                event = next(item for item in step["verified_uploads"] if item["role"] == role)
                length = event["bytes"]
                self.assertGreater(length, 0)
                event["bytes"] = 0
                step["wire_write_bytes"] -= length
                step["sftp_bytes"]["control_uploaded"] -= length
                sample["publication"]["sftp_bytes"]["control_uploaded"] -= length
                read_back = next(item for item in step["verified_downloads"] if item["path"] == event["path"])
                self.change_download_length(sample, step, read_back)
                with self.assertRaisesRegex(ValueError, "Measured payload length differs from verified bytes"):
                    launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        step["dynamic_control_payloads"]["lock"] = deploy.json_bytes({"id": "2" * 32, "run_id": None, "run_attempt": None}).decode()
        with self.assertRaisesRegex(ValueError, "Dynamic control payload differs from SFTP upload"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_per_file_content_lengths_even_when_total_upload_is_unchanged(self):
        report, args, identity, recipe, image = self.host_report("guide-add")
        launcher.verify_result(report, args, identity, recipe, image)
        sample = report["samples"][0]
        step = sample["steps"][1]
        content = [item for item in step["verified_uploads"] if item["role"] == "content"]
        first, second = min(content, key=lambda item: item["bytes"]), max(content, key=lambda item: item["bytes"])
        self.assertNotEqual(first["bytes"], second["bytes"])
        first["bytes"], second["bytes"] = second["bytes"], first["bytes"]
        for item in (first, second):
            read_back = next(event for event in step["verified_downloads"] if event["path"] == item["path"])
            self.change_download_length(sample, step, read_back, item["bytes"])
        self.assertEqual(step["sftp_bytes"]["content_uploaded"], sample["expected_content_uploaded"])
        with self.assertRaisesRegex(ValueError, "Measured payload length differs from verified bytes"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_consistently_compressed_command_timings_on_shaped_profile(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        sample = wrong["samples"][0]
        for step in sample["steps"]:
            self.scale_step_timings(step, 0.1)
        sample["publication"].update(benchmark.combine(sample["steps"]))
        sample["publication"]["script_seconds"] = sample["publication"]["active_seconds"]
        sample["publication"]["active_seconds"] += sample["local_artifact_handoff"]["seconds"]
        with self.assertRaisesRegex(ValueError, "Measured duration differs from the absolute command or handoff interval"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        # Also forge the absolute command and handoff windows. The calibrated
        # queue still makes the resulting 1 ms native metadata calls impossible.
        self.sample_windows(sample, sample["measurement_window"][0])
        with self.assertRaisesRegex(ValueError, "Measured synchronous SFTP .* contradicts the configured round-trip latency"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_inconsistent_handoff_or_overlapping_absolute_commands(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        sample = wrong["samples"][0]
        sample["local_artifact_handoff"]["seconds"] /= 2
        sample["publication"]["active_seconds"] = sample["publication"]["script_seconds"] + sample["local_artifact_handoff"]["seconds"]
        with self.assertRaisesRegex(ValueError, "Measured duration differs from the absolute command or handoff interval"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        prepare, publish = wrong["samples"][0]["steps"]
        start = prepare["measurement_window"][0]
        publish["measurement_window"] = [start, start + publish["active_seconds"]]
        with self.assertRaisesRegex(ValueError, "Deployment command or artifact handoff is outside its chronological sample window"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_selective_compression_of_a_nonempty_sftp_read(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        sample = report["samples"][0]
        step = sample["steps"][1]
        manifest = next(event["path"] for event in step["verified_uploads"] if event["role"] == "manifest")
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "read" and item["path"] == manifest)
        phase = call["phase"]
        outer = next(event for event in step["operation_intervals"][phase]["sftp"]["read"]
                     if event[0] <= call["interval"][0] and call["interval"][1] <= event[1])
        left, right = outer[:2]
        duration = right - left
        saving = duration - 1e-6

        def shorten(moment):
            if moment <= left:
                return moment
            if moment <= right:
                return left + (moment - left) * 1e-6 / duration
            return moment - saving

        def intervals(value):
            if isinstance(value, dict):
                for item in value.values():
                    intervals(item)
            elif isinstance(value, list):
                if len(value) == 3 and type(value[2]) is bool:
                    value[0], value[1] = shorten(value[0]), shorten(value[1])
                else:
                    for item in value:
                        intervals(item)

        for field in ("operation_intervals", "observed_client_intervals_by_phase", "observed_ssh_intervals",
                      "observed_sftp_channels", "instrumented_sftp_channels"):
            intervals(step[field])
        for span in step["phase_intervals"]:
            span[1], span[2] = shorten(span[1]), shorten(span[2])
        for item in step["sftp_verification_evidence"]:
            intervals(item["interval"])
        for channel in step["wire_calls"]:
            for item in channel:
                intervals(item["interval"])
                for packet in item["packets"]:
                    packet["started"], packet["completed"] = shorten(packet["started"]), shorten(packet["completed"])
        for response in step["http_responses"]:
            for key in ("observed_started_seconds", "observed_completed_seconds"):
                response[key] = shorten(response[key])
        step["active_seconds"] -= saving
        step["phase_seconds"][phase] -= saving
        metrics = deploy.DeploymentMetrics()
        for phase, subsystems in step["operation_intervals"].items():
            for subsystem, operations in subsystems.items():
                for name, events in operations.items():
                    for start, end, failed in events:
                        metrics.record_timing(phase, subsystem, name, start, end, failed)
        step["operation_timings"] = metrics.operation_timings()
        for phase, operations in step["observed_client_intervals_by_phase"].items():
            for name, events in operations.items():
                step["observed_client_seconds_by_phase"][phase][name] = math.fsum(end - start for start, end, _ in events)
        for name, events in step["observed_ssh_intervals"].items():
            step["observed_ssh_seconds"][name] = math.fsum(end - start for start, end, _ in events)
        self.recombine_publication(sample)
        self.sample_windows(sample, sample["measurement_window"][0])
        with self.assertRaisesRegex(ValueError, "Measured SFTP protocol read contradicts the configured latency or transfer rate"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_http_body_faster_than_the_configured_rate(self):
        path = f"en/{benchmark.LARGE_GUIDE}/{benchmark.LARGE_GUIDE}.en.pdf"
        file = self.site / path
        file.write_bytes(file.read_bytes() + b"x" * (128 * 1024))
        self.inventory = benchmark.checksum_inventory(self.site)
        self.manifest = deploy.release_manifest(self.inventory, self.commit)
        report, args, identity, recipe, image = self.host_report("guide-update-large", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        response = next(item for item in report["samples"][0]["steps"][1]["http_responses"] if item["path"] == path)
        # Preserve the measured outer interval and a plausible round trip.
        # A complete 128 KiB body still cannot cross the shaped link in 6 ms.
        response["observed_completed_seconds"] = response["observed_started_seconds"] + 0.006
        with self.assertRaisesRegex(ValueError, "Measured public HTTP response contradicts the configured transfer rate"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_overlapping_http_bodies_exceeding_the_shared_rate(self):
        prefix = f"en/{benchmark.LARGE_GUIDE}/{benchmark.LARGE_GUIDE}.en"
        paths = {f"{prefix}.pdf", f"{prefix}.png"}
        for path in paths:
            file = self.site / path
            data = file.read_bytes()
            if file.suffix == ".png":
                # Preserve the synthetic fixture's IEND marker for annotation.
                data = data[:-12] + b"x" * (128 * 1024) + data[-12:]
            else:
                data += b"x" * (128 * 1024)
            file.write_bytes(data)
        self.inventory = benchmark.checksum_inventory(self.site)
        self.manifest = deploy.release_manifest(self.inventory, self.commit)
        report, args, identity, recipe, image = self.host_report("guide-update-large", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        responses = sorted(step["http_responses"], key=lambda response: response["observed_started_seconds"])
        selected = [index for index, response in enumerate(responses) if response["path"] in paths]
        block = responses[min(selected):max(selected) + 1]
        self.assertLessEqual(len(block), integrity.PUBLIC_WORKERS)
        # Both 128 KiB bodies can individually cross the link in 25 ms,
        # but their combined payload cannot cross one shared 50 Mbit/s queue.
        left = block[0]["observed_started_seconds"]
        right = left + 0.025
        for response in block:
            event = next(event for event in step["operation_intervals"]["verification"]["https"]["GET"]
                         if event[0] <= response["observed_started_seconds"] and response["observed_completed_seconds"] <= event[1])
            event[:2] = [left, right]
            response["observed_started_seconds"], response["observed_completed_seconds"] = left, right
        metrics = deploy.DeploymentMetrics()
        for phase, subsystems in step["operation_intervals"].items():
            for subsystem, operations in subsystems.items():
                for name, events in operations.items():
                    for start, end, failed in events:
                        metrics.record_timing(phase, subsystem, name, start, end, failed)
        step["operation_timings"] = metrics.operation_timings()
        with self.assertRaisesRegex(ValueError, "Concurrent SFTP/HTTP transfers contradict the configured shared transfer rate"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_shared_rate_checks_overloaded_subwindows_of_a_long_overlap(self):
        # A long enclosing request makes the whole component plausible; only
        # examining the two shorter transfers exposes the overloaded window.
        benchmark.verify_shared_transfer_rate([(0, 10, 1), (2, 2.4, 150), (2, 2.4, 150)], 0.008)
        with self.assertRaisesRegex(ValueError, "configured shared transfer rate"):
            benchmark.verify_shared_transfer_rate([(0, 10, 1), (2, 2.2, 150), (2, 2.2, 150)], 0.008)

    def test_host_requires_exact_no_such_file_status_and_path_for_absence(self):
        report, args, identity, recipe, image = self.host_report("guide-delete")
        launcher.verify_result(report, args, identity, recipe, image)
        for defect, message in (("permission", "failure cannot establish absence"),
                                ("different_absent_path", "NO_SUCH_FILE paths differ"),
                                ("packet_path", "metadata paths differ from the native call")):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                missing = [event for event in step["sftp_verification_evidence"] if event["operation"] == "lstat"]
                first, second = missing[:2]
                call = next(item for item in step["wire_calls"][first["channel"]] if item["interval"] == first["interval"])
                self.assertEqual(call["packets"][0]["status"], benchmark.SFTP_NO_SUCH_FILE)
                if defect == "permission":
                    call["errno"] = errno.EACCES
                    call["packets"][0]["status"] = 3
                elif defect == "different_absent_path":
                    call["metadata_paths"] = [second["path"]]
                    call["packets"][0]["metadata_paths"] = [second["path"]]
                else:
                    call["packets"][0]["metadata_paths"] = [second["path"]]
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_failed_or_relocated_atomic_overwrite_probe(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "posix_rename")
        phase, name, native = call["phase"], call["operation"], call["interval"][:]
        call["interval"][2] = True
        call["errno"] = errno.EACCES
        call["packets"][0]["status"] = 3
        for events in (step["observed_client_intervals_by_phase"][phase][name], step["observed_sftp_channels"][0][phase][name]):
            events[events.index(native)][2] = True
        outer = next(event[:] for event in step["operation_intervals"][phase]["sftp"][name] if event[0] <= native[0] and native[1] <= event[1])
        for events in (step["operation_intervals"][phase]["sftp"][name], step["instrumented_sftp_channels"][0][phase][name]):
            events[events.index(outer)][2] = True
        metrics = deploy.DeploymentMetrics()
        for phase, subsystems in step["operation_intervals"].items():
            for subsystem, operations in subsystems.items():
                for name, events in operations.items():
                    for start, end, failed in events:
                        metrics.record_timing(phase, subsystem, name, start, end, failed)
        step["operation_timings"] = metrics.operation_timings()
        with self.assertRaisesRegex(ValueError, "failure cannot establish absence or a successful mutation"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "posix_rename")
        manifest = next(event["path"] for event in step["verified_uploads"] if event["role"] == "manifest")
        call["metadata_paths"][1] = manifest
        call["packets"][0]["metadata_paths"][1] = manifest
        with self.assertRaisesRegex(ValueError, "atomic overwrite probe differs from its verified private staging paths"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_reconciles_canonical_metadata_identity_and_real_directory_type(self):
        report, args, identity, recipe, image = self.host_report(profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        for operation, field, value, message in (("normalize", "canonical_path", "$home", "REALPATH differs from the validated directory identity"),
                                                  ("lstat", "attributes_mode", stat.S_IFLNK | 0o777, "LSTAT type differs")):
            wrong = copy.deepcopy(report)
            step = wrong["samples"][0]["steps"][0]
            call = next(item for item in step["wire_calls"][0] if item["operation"] == operation)
            call[field] = value
            call["packets"][0][field] = value
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, message):
                launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_reordered_probe_and_manifest_publication(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for destination, message in ((deploy.MANIFEST, "ordered verified release delta"),
                                     (benchmark.NESTED_FILE, "precedes the verified atomic overwrite probe")):
            with self.subTest(destination=destination):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                probe = next(call for call in step["wire_calls"][0] if call["operation"] == "posix_rename"
                             and call["metadata_paths"][0].endswith("/probe"))
                live = next(call for call in step["wire_calls"][0] if call["operation"] == "posix_rename"
                            and call["metadata_paths"][1] == destination)
                probe_paths, live_paths = probe["metadata_paths"], live["metadata_paths"]
                for call, paths in ((probe, live_paths), (live, probe_paths)):
                    call["metadata_paths"] = paths
                    call["packets"][0]["metadata_paths"] = paths
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_section_published_before_its_new_guide(self):
        self.add_section_catalogs()
        self.inventory = benchmark.checksum_inventory(self.site)
        self.manifest = deploy.release_manifest(self.inventory, self.commit)
        report, args, identity, recipe, image = self.host_report("guide-add")
        launcher.verify_result(report, args, identity, recipe, image)
        calls = report["samples"][0]["steps"][1]["wire_calls"][0]
        guide = next(call for call in calls if call["operation"] == "posix_rename"
                     and call["metadata_paths"][1] == f"en/{benchmark.ADDED_GUIDE}/index.html")
        section = next(call for call in calls if call["operation"] == "posix_rename"
                       and call["metadata_paths"][1] == "en/sections/physics-measurement/index.html")
        self.assertLess(guide["interval"][0], section["interval"][0])
        guide_paths, section_paths = guide["metadata_paths"], section["metadata_paths"]
        for call, paths in ((guide, section_paths), (section, guide_paths)):
            call["metadata_paths"] = paths
            call["packets"][0]["metadata_paths"] = paths
        with self.assertRaisesRegex(ValueError, "ordered verified release delta"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_removal_of_active_css_or_consumed_staging_file(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for defect, message in (("active_css", "ordered verified release delta"),
                                ("consumed_staging_file", "removals differ from verified cleanup")):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                calls = step["wire_calls"][0]
                if defect == "active_css":
                    victim = next(call for call in calls if call["operation"] == "remove" and call["metadata_paths"] == [deploy.PENDING])
                    path = self.css
                else:
                    victim = next(call for call in calls if call["operation"] == "remove" and call["metadata_paths"][0].endswith("/replacement"))
                    path = next(call["metadata_paths"][0] for call in calls if call["operation"] == "posix_rename"
                                and call["metadata_paths"][1] == benchmark.NESTED_FILE)
                victim["metadata_paths"] = [path]
                victim["packets"][0]["metadata_paths"] = [path]
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_requires_exact_fresh_parent_guards_before_and_after_read(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        parent = benchmark.metadata_parent(benchmark.NESTED_FILE)
        for position in ("before_open", "after_close", "all_nested_guards"):
            with self.subTest(position=position):
                wrong = copy.deepcopy(report)
                calls = wrong["samples"][0]["steps"][1]["wire_calls"][0]
                if position == "all_nested_guards":
                    selected = [call for call in calls if call["operation"] in {"normalize", "lstat"}
                                and call.get("metadata_paths") == [parent]]
                else:
                    operation = "open" if position == "before_open" else "close"
                    index = next(index for index, call in enumerate(calls)
                                 if call["operation"] == operation and call["path"] == benchmark.NESTED_FILE)
                    selected = calls[index - 2:index] if position == "before_open" else calls[index + 1:index + 3]
                self.assertTrue(selected)
                for call in selected:
                    self.assertEqual(call["metadata_paths"], [parent])
                    call["metadata_paths"] = ["$root"]
                    call["packets"][0]["metadata_paths"] = ["$root"]
                    if call["operation"] == "normalize":
                        call["canonical_path"] = "$root"
                        call["packets"][0]["canonical_path"] = "$root"
                with self.assertRaisesRegex(ValueError, "Missing fresh SFTP directory guard"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_target_manifest_checksum_before_its_rename(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file", profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        for coherent in (False, True):
            with self.subTest(coherent=coherent):
                wrong = copy.deepcopy(report)
                sample = wrong["samples"][0]
                step = sample["steps"][1]
                before, after = sample["manifest_before_sha256"], sample["manifest_after_sha256"]
                self.assertEqual(sample["manifest_before_bytes"], sample["manifest_after_bytes"])
                events = [event for event in step["verified_downloads"] if event["path"] == deploy.MANIFEST
                          and event["verification_pass"] == 0 and event["sha256"] == before]
                self.assertTrue(events)
                for event in events:
                    event["sha256"] = after
                message = "SFTP protocol transfers differ from verified file evidence"
                if coherent:
                    calls = [call for channel in step["wire_calls"] for call in channel if call["operation"] == "read"
                             and call["path"] == deploy.MANIFEST and call["verification_pass"] == 0 and call["sha256"] == before]
                    self.assertEqual(len(events), len(calls))
                    for call in calls:
                        call["sha256"] = after
                    message = "SFTP read checksum contradicts chronological file state"
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_successful_staged_read_after_missing_file_stat(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        sample = report["samples"][0]
        step = sample["steps"][1]
        path = next(event["path"] for event in step["verified_uploads"] if event["role"] == "manifest")
        calls = step["wire_calls"][0]
        modes = iter(step["observed_sftp_open_modes"][0])
        for index, call in enumerate(calls):
            if call["operation"] == "open" and next(modes) == "rb" and call["path"] == path:
                break
        else:
            self.fail("No staged manifest read-back")
        stat_call = calls[index - 3]
        self.assertEqual(stat_call["operation"], "lstat")
        self.assertEqual(stat_call["metadata_paths"], [path])
        phase = stat_call["phase"]
        start, end, failed = stat_call["interval"]
        self.assertFalse(failed)
        self.assertEqual(stat_call["verification_pass"], 0)
        for events in (step["observed_client_intervals_by_phase"][phase]["lstat"], step["observed_sftp_channels"][0][phase]["lstat"],
                       step["operation_intervals"][phase]["sftp"]["lstat"], step["instrumented_sftp_channels"][0][phase]["lstat"]):
            interval = next(event for event in events if event[0] <= start and end <= event[1])
            interval[2] = True
        stat_call["interval"][2] = True
        stat_call.pop("attributes_mode")
        stat_call["errno"] = errno.ENOENT
        packet = stat_call["packets"][0]
        packet.pop("attributes_mode")
        packet.update(response="status", status=benchmark.SFTP_NO_SUCH_FILE)
        metrics = deploy.DeploymentMetrics()
        for phase, subsystems in step["operation_intervals"].items():
            for subsystem, operations in subsystems.items():
                for name, events in operations.items():
                    for start, end, failed in events:
                        metrics.record_timing(phase, subsystem, name, start, end, failed)
        step["operation_timings"] = metrics.operation_timings()
        self.recombine_publication(sample)
        with self.assertRaisesRegex(ValueError, "Missing successful SFTP file check before reading"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_file_stat_inconsistent_with_rename_even_outside_verification(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        path = next(event["path"] for event in step["verified_uploads"] if event["role"] == "manifest")
        calls = step["wire_calls"][0]
        rename_index = next(index for index, call in enumerate(calls) if call["operation"] == "posix_rename"
                            and call["metadata_paths"][0] == path)
        # A standalone, successful metadata lookup of the consumed private
        # source is inconsistent with the independently verified rename.
        file_stat = {"operation": "lstat", "path": None, "metadata_paths": [path], "interval": [0, 0, False]}
        end = calls[rename_index]["interval"][1]
        file_stat["interval"] = [end + 1e-8, end + 2e-8, False]
        calls.append(file_stat)
        with self.assertRaisesRegex(ValueError, "SFTP LSTAT status contradicts chronological path state"):
            benchmark.verify_sftp_file_state(report["samples"][0], {"assets": True, "ru": True, "ru/right-triangle": True})

    def test_expected_live_mutations_handle_interruption_and_stylesheet_retention(self):
        affected = {path: {"before": "0" * 64, "after": "1" * 64} for path in benchmark.guide_files(benchmark.GUIDE)}
        interrupted = f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.pdf"
        self.assertEqual(benchmark.expected_live_mutations(affected, "publish", True), [("posix_rename", interrupted)])
        self.assertEqual(benchmark.expected_live_mutations(affected, "restore", False), [("posix_rename", interrupted)])
        active = f"assets/site.{('1' * 64)}.css"
        old = f"assets/site.{('0' * 64)}.css"
        affected = {old: {"before": "0" * 64, "after": None}, active: {"before": None, "after": "1" * 64},
                    "en/index.html": {"before": "2" * 64, "after": "3" * 64}}
        self.assertEqual(benchmark.expected_live_mutations(affected, "publish", False),
                         [("rename", active), ("posix_rename", "en/index.html"), ("posix_rename", deploy.MANIFEST)])

    def recombine_publication(self, sample):
        combined = benchmark.combine(sample["steps"][:2])
        combined["script_seconds"] = combined["active_seconds"]
        combined["active_seconds"] += sample["local_artifact_handoff"]["seconds"]
        sample["publication"] = combined

    def test_host_reconciles_every_sftp_protocol_request_with_native_calls(self):
        report, args, identity, recipe, image = self.host_report(profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        for sample in wrong["samples"]:
            for step in sample["steps"]:
                step["wire_requests"] = {}
            self.recombine_publication(sample)
        wrong["scalability"] = benchmark.verify_scalability(wrong["samples"])
        with self.assertRaisesRegex(ValueError, "SFTP protocol request counts differ"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        # A coherently removed packet and all matching counter updates still
        # cannot account for an independently observed lstat call.
        wrong = copy.deepcopy(report)
        sample = wrong["samples"][0]
        step = sample["steps"][0]
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "lstat")
        removed = call["packets"].pop()["id"]
        for item in step["wire_calls"][0]:
            for packet in item["packets"]:
                if packet["id"] > removed:
                    packet["id"] -= 1
        step["wire_requests"]["metadata:lstat"] -= 1
        self.recombine_publication(sample)
        wrong["scalability"] = benchmark.verify_scalability(wrong["samples"])
        with self.assertRaisesRegex(ValueError, "SFTP protocol packet count differs from the native call"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_collapsed_read_packets_and_inconsistent_file_handle_paths(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        sample = wrong["samples"][0]
        step = sample["steps"][1]
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "read" and item["path"] == deploy.MANIFEST)
        first, second = call["packets"][:2]
        self.assertEqual((first["response"], second["response"]), ("data", "data"))
        first["bytes"] += second["bytes"]
        first["completed"] = second["completed"]
        removed = call["packets"].pop(1)["id"]
        for item in step["wire_calls"][0]:
            for packet in item["packets"]:
                if packet["id"] > removed:
                    packet["id"] -= 1
        step["wire_requests"]["control:read"] -= 1
        self.recombine_publication(sample)
        wrong["scalability"] = benchmark.verify_scalability(wrong["samples"])
        with self.assertRaisesRegex(ValueError, "SFTP read packet sizes differ from the transferred file"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        call = next(item for item in step["wire_calls"][0] if item["operation"] == "read" and item["path"] == deploy.MANIFEST)
        call["packets"][0]["path"] = benchmark.NESTED_FILE
        with self.assertRaisesRegex(ValueError, "SFTP protocol packet uses a different file path or handle"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_relocated_staging_and_lock_paths_with_matching_evidence(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for role, destination, message in (("content", "robots.txt", "Unexpected staging upload path"),
                                           ("lock", "../outside-document-root.json", "Unexpected operation lock upload path")):
            with self.subTest(role=role):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                original = next(event["path"] for event in step["verified_uploads"] if event["role"] == role)

                def relocate(value):
                    if isinstance(value, dict):
                        return {destination if key == original else key: relocate(item) for key, item in value.items()}
                    if isinstance(value, list):
                        return [relocate(item) for item in value]
                    return destination if value == original else value

                wrong["samples"][0]["steps"][1] = relocate(step)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_requires_empty_atomic_probes_even_with_consistent_payload_and_wire_totals(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        for role in ("probe", "replacement"):
            with self.subTest(role=role):
                wrong = copy.deepcopy(report)
                sample = wrong["samples"][0]
                step = sample["steps"][1]
                event = next(item for item in step["verified_uploads"] if item["role"] == role)
                manifest = next(item for item in step["verified_uploads"] if item["role"] == "manifest")
                length, digest = manifest["bytes"], manifest["sha256"]
                event.update(bytes=length, sha256=digest)
                step["expected_control_sha256"][role] = digest
                step["expected_downloads"][event["path"]]["sha256"] = [digest]
                read_back = next(item for item in step["verified_downloads"] if item["path"] == event["path"])
                read_back["sha256"] = digest
                self.change_download_length(sample, step, read_back, length)
                step["wire_write_bytes"] += length
                step["sftp_bytes"]["control_uploaded"] += length
                def download(path, digest=None):
                    return next(item for item in step["verified_downloads"] if item["path"] == path
                                and not item["verification_pass"] and (digest is None or item["sha256"] == digest))

                old_manifest = download(deploy.MANIFEST, sample["manifest_before_sha256"])
                new_manifest = download(deploy.MANIFEST, sample["manifest_after_sha256"])
                css = download(sample["active_stylesheets"][0])
                lock, marker = download(deploy.OPERATION_LOCK), download(deploy.PENDING)
                phases = {"preparation": [old_manifest, css], "pre_apply": [old_manifest, css],
                          "pre_record": [old_manifest], "after_marker": [marker, css, old_manifest],
                          "activation_manifest": [old_manifest],
                          "finish_gate": [marker], "marker_release": [marker], "cleanup_lock": [lock],
                          "cleanup_manifest": [new_manifest], "lock_release": [lock]}
                self.host_protocol_evidence(step, sample["affected_checksums"], {}, phases)
                self.recombine_publication(sample)
                with self.assertRaisesRegex(ValueError, "Atomic overwrite probes must have the empty payload checksum"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_authenticates_retained_recovery_archive_identity_and_members(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for field, value in (("archive_bytes", 0), ("archive_sha256", "invalid")):
            wrong = copy.deepcopy(report)
            wrong["samples"][0]["local_artifact_handoff"][field] = value
            with self.assertRaisesRegex(ValueError, "Recovery handoff archive identity differs"):
                launcher.verify_result(wrong, args, identity, recipe, image)
        sample = report["samples"][0]
        archives = launcher.recovery_archive_directory(args.output, report["benchmark_run_id"])
        archive = archives / benchmark.recovery_archive_name(sample["materials"], sample["scenario"], sample["repeat"])
        with zipfile.ZipFile(archive) as original:
            members = [(info, original.read(info)) for info in original.infolist()]
        with zipfile.ZipFile(archive, "w") as replacement:
            for info, data in members:
                if info.filename == "plan.json":
                    data = b"!" + data[1:]
                replacement.writestr(info, data)
        sample["local_artifact_handoff"].update(archive_bytes=archive.stat().st_size, archive_sha256=benchmark.checksum(archive))
        with self.assertRaisesRegex(ValueError, "Recovery handoff archive member differs from authenticated fixture: plan.json"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_valid_bracketing_calibration(self):
        report, args, identity, recipe, image = self.host_report(profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        for field, value, message in (("samples", 0, "calibration observations"),
                                      ("readings_seconds", [float("nan")] * 20, "calibration observations"),
                                      ("median_seconds", 100, "calibration statistics"),
                                      ("upload_seconds", -1, "calibration payload or transfer timings"),
                                      ("probe_bytes", 0, "calibration payload or transfer timings"),
                                      ("wire_downloaded_bytes", 1, "calibration payload or transfer timings"),
                                      ("probe_sha256", "0" * 64, "calibration payload or transfer timings")):
            with self.subTest(field=field):
                wrong = copy.deepcopy(report)
                wrong["environment"]["sftp_lstat_latency_after"][field] = value
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)
        for key in ("sftp_lstat_latency", "sftp_lstat_latency_after"):
            wrong = copy.deepcopy(report)
            del wrong["environment"][key]
            with self.assertRaisesRegex(ValueError, "Missing SFTP network calibration"):
                launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_replayed_calibration_and_discontinuous_queue_counters(self):
        report, args, identity, recipe, image = self.host_report(sizes=(15, 100), profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        wrong["environment"]["sftp_lstat_latency_after"] = copy.deepcopy(wrong["environment"]["sftp_lstat_latency"])
        with self.assertRaisesRegex(ValueError, "measurement windows are not chronological"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        # A later sample cannot reuse stale counters from the earlier calibration.
        wrong["samples"][1]["network_qdisc_before"] = copy.deepcopy(wrong["environment"]["sftp_lstat_latency"]["qdisc_before"])
        with self.assertRaisesRegex(ValueError, "Network queue counters decreased"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        calibration = wrong["environment"]["sftp_lstat_latency_after"]
        calibration["qdisc_after"] = copy.deepcopy(calibration["qdisc_before"])
        with self.assertRaisesRegex(ValueError, "queue counters did not account for both probe transfers"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        self.sample_windows(wrong["samples"][1], wrong["samples"][0]["measurement_window"][0])
        with self.assertRaisesRegex(ValueError, "measurement windows are not chronological"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        sample = wrong["samples"][1]
        sample["network_qdisc_after"] = copy.deepcopy(sample["network_qdisc_before"])
        with self.assertRaisesRegex(ValueError, "Sample network queue counters did not account for measured payload transfers"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_physically_impossible_calibration_even_with_consistent_intervals(self):
        report, args, identity, recipe, image = self.host_report(profile="wan-6ms")
        launcher.verify_result(report, args, identity, recipe, image)
        for probe in ("metadata", "upload", "download"):
            with self.subTest(probe=probe):
                wrong = copy.deepcopy(report)
                calibration = wrong["environment"]["sftp_lstat_latency_after"]
                if probe == "metadata":
                    for interval in calibration["reading_intervals"]:
                        interval[1] = interval[0] + 1e-9
                    calibration.update(readings_seconds=[1e-9] * 20, min_seconds=1e-9, median_seconds=1e-9, max_seconds=1e-9)
                else:
                    interval = calibration[f"{probe}_interval"]
                    interval[1] = interval[0] + 1e-9
                    calibration[f"{probe}_seconds"] = 1e-9
                with self.assertRaisesRegex(ValueError, "contradicts the configured latency or transfer rate"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_finalization_before_final_sftp_verification(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        final = max((span for span in step["phase_intervals"] if span[0] == "verification"), key=lambda span: span[1])
        finalization = next(span for span in step["phase_intervals"] if span[0] == "finalization")
        final_start, final_end = final[1:]
        shifts = {"verification": finalization[2] - final[2], "finalization": final[1] - finalization[1]}
        for span in (final, finalization):
            span[1] += shifts[span[0]]
            span[2] += shifts[span[0]]
        # Shift all representations of both SFTP phases together, preserving
        # durations, per-channel attribution and every checksum observation.
        for phase, seconds in shifts.items():
            for operations in (step["operation_intervals"][phase]["sftp"], step["observed_client_intervals_by_phase"][phase],
                               step["observed_sftp_channels"][0][phase], step["instrumented_sftp_channels"][0][phase]):
                for events in operations.values():
                    for interval in events:
                        if phase == "verification" and not (final_start <= interval[0] and interval[1] <= final_end):
                            continue
                        interval[0] += seconds
                        interval[1] += seconds
        for item in step["sftp_verification_evidence"]:
            if item["verification_pass"] == step["verification_pass"]:
                item["interval"][0] += shifts["verification"]
                item["interval"][1] += shifts["verification"]
        with self.assertRaisesRegex(ValueError, "Finalization must follow the final SFTP verification pass"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_final_sftp_evidence_before_public_https(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        # Exchange the complete HTTP and final SFTP windows, including both
        # native and measured timestamps, while preserving all durations.
        _, http, final = [span for span in step["phase_intervals"] if span[0] == "verification"]
        http_start, http_end = http[1:]
        final_start, final_end = final[1:]
        http_shift = final_end - (http_end - http_start) - http_start
        final_shift = http_start - final_start
        http[1] += http_shift
        http[2] += http_shift
        final[1] += final_shift
        final[2] += final_shift

        def shift(events, seconds):
            for event in events:
                event[0] += seconds
                event[1] += seconds

        shift(step["operation_intervals"]["verification"]["https"]["GET"], http_shift)
        for response in step["http_responses"]:
            response["observed_started_seconds"] += http_shift
            response["observed_completed_seconds"] += http_shift
        for operations in (step["operation_intervals"]["verification"]["sftp"],
                           step["observed_client_intervals_by_phase"]["verification"],
                           step["observed_sftp_channels"][0]["verification"],
                           step["instrumented_sftp_channels"][0]["verification"]):
            for events in operations.values():
                shift([event for event in events if final_start <= event[0] and event[1] <= final_end], final_shift)
        # Preserve the separate marker check in the gap between the exchanged
        # verification windows. Its original timestamps would overlap HTTPS.
        gate_shift = final[2] - http_end
        for operations in (step["operation_intervals"]["other"]["sftp"],
                           step["observed_client_intervals_by_phase"]["other"],
                           step["observed_sftp_channels"][0]["other"],
                           step["instrumented_sftp_channels"][0]["other"]):
            for events in operations.values():
                shift([event for event in events if http_end <= event[0] and event[1] <= final_start], gate_shift)
        for item in step["sftp_verification_evidence"]:
            if item["verification_pass"] == step["verification_pass"]:
                shift([item["interval"]], final_shift)
        with self.assertRaisesRegex(ValueError, "outside its chronological pass|Public HTTPS checks must finish"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_final_checksum_without_native_verification_evidence(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        for defect in ("missing", "wrong_checksum", "wrong_pass"):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                evidence = wrong["samples"][0]["steps"][1]["sftp_verification_evidence"]
                if defect == "missing":
                    evidence.pop()
                elif defect == "wrong_checksum":
                    evidence[0]["sha256"] = "0" * 64
                else:
                    evidence[-1]["verification_pass"] = 1
                with self.assertRaisesRegex(ValueError, "native calls|timestamped native evidence|outside its chronological pass"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_missing_apply_boundary_checks_in_consistent_reports(self):
        cases = (
            ("single-nested-file", "pre_apply", "Missing post-staging pre-mutation SFTP checksum or absence verification"),
            ("single-nested-file", "pre_apply_directories", "Missing post-staging pre-mutation SFTP directory verification"),
            ("single-nested-file", "first_post_apply", "Missing first post-apply SFTP checksum or absence verification"),
            ("guide-add", "pre_apply_absence", "Missing post-staging pre-mutation SFTP (checksum or absence|directory) verification"),
            ("guide-delete", "first_post_apply_absence", "Missing first post-apply SFTP checksum or absence verification"),
        )
        for scenario, omitted, message in cases:
            with self.subTest(scenario=scenario, omitted=omitted):
                # Construct all counters, protocol packets, checksums and
                # timings from the shortened trace rather than deleting one
                # record from an otherwise unchanged report.
                report, args, identity, recipe, image = self.host_report(scenario, omitted_check=omitted)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_missing_live_rechecks_in_consistent_reports(self):
        cases = (
            ("single-nested-file", "live_recheck", "Missing fresh live pre-mutation SFTP checksum or absence verification"),
            ("guide-add", "live_absence", "Missing fresh live pre-mutation SFTP checksum or absence verification"),
            ("guide-delete", "live_recheck", "Missing fresh live pre-mutation SFTP checksum or absence verification"),
            ("single-nested-file", "reused_css_recheck", "Missing reused active stylesheet SFTP checksum or absence verification"),
        )
        for scenario, omitted, message in cases:
            with self.subTest(scenario=scenario, omitted=omitted):
                # The shortened reports contain consistent packet evidence,
                # transfer counters and timings, but omit a mandatory check.
                report, args, identity, recipe, image = self.host_report(scenario, omitted_check=omitted)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_fresh_lock_ownership_before_removal(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for omission in ("prepare_lock_ownership", "publish_lock_ownership"):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, "Missing fresh SFTP operation-lock ownership verification"):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_parent_recheck_after_nested_file_absence(self):
        for scenario in ("guide-add", "guide-delete"):
            with self.subTest(scenario=scenario):
                report, args, identity, recipe, image = self.host_report(scenario)
                launcher.verify_result(report, args, identity, recipe, image)
                report, args, identity, recipe, image = self.host_report(scenario, omitted_check="nested_absence_guard")
                with self.assertRaisesRegex(ValueError, "Missing fresh SFTP parent guard after nested file absence"):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_final_directory_inventory_after_file_checks(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for omission in ("final_directories", "early_final_directories"):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, "Missing final post-apply SFTP directory verification"):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_initial_canonical_lookup_for_existing_nested_directory(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check="initial_canonical_lookup")
        with self.assertRaisesRegex(ValueError, "Missing initial SFTP canonical directory lookup before reading"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_fresh_file_checks_for_mutations(self):
        for scenario, omission, message in (
            ("single-nested-file", "rename_source_check", "Missing fresh SFTP source or target file check before rename"),
            ("single-nested-file", "rename_target_check", "Missing fresh SFTP source or target file check before rename"),
            ("guide-delete", "remove_file_check", "Missing fresh SFTP file check before removal"),
        ):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report(scenario, omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_fresh_pending_marker_before_removal(self):
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check="final_marker_recheck")
        with self.assertRaisesRegex(ValueError, "Missing fresh SFTP pending marker checksum verification before removal"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_private_staging_and_staged_file_permissions(self):
        for omission, message in (("staging_directory_permissions", "Unexpected SFTP private staging directory permissions"),
                                  ("staged_file_permissions", "Unexpected SFTP staged file permissions")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_independent_pre_staging_file_and_directory_checks(self):
        for omission, message in (("pre_staging_files", "Missing pre-staging SFTP checksum or absence verification"),
                                  ("pre_staging_directories", "Missing pre-staging SFTP directory verification")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

        # A preparation interval cannot authorize staging after its private
        # directory was already created, even if it contains all file checks.
        report, args, identity, recipe, image = self.host_report("single-nested-file")
        launcher.verify_result(report, args, identity, recipe, image)
        sample = report["samples"][0]
        step = sample["steps"][1]
        _, start, end = next(span for span in step["phase_intervals"] if span[0] == "preparation_backup")
        creation = next(call for call in step["wire_calls"][0] if call["operation"] == "mkdir")
        creation["interval"] = [start, end, False]
        with self.assertRaisesRegex(ValueError, "SFTP staging starts before pre-staging verification finishes"):
            benchmark.verify_pre_staging_checks(step, sample, {}, set(sample["affected_checksums"]))

    def test_host_requires_distinct_transaction_checks_around_record_authorization(self):
        for omission, message in (("pre_record_manifest", "Missing pre-record manifest"),
                                  ("pre_record_pending", "Missing post-record transaction gate"),
                                  ("pre_record_gate", "Missing pre-record manifest"),
                                  ("post_record_gate", "Missing post-record transaction gate")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_transaction_entry_and_final_verification_gates(self):
        for omission, message in (("prepare_entry_gate", "Missing transaction entry"),
                                  ("publish_entry_gate", "Missing transaction entry"),
                                  ("finish_entry_gate", "Missing transaction gate before final SFTP verification")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_cleanup_authorization_before_lock_removal(self):
        for omission, message in (("cleanup_lock", "Missing cleanup lock ownership"),
                                  ("cleanup_pending", "Missing cleanup pending marker absence"),
                                  ("cleanup_manifest", "Missing cleanup active manifest"),
                                  ("cleanup_registry", "Missing cleanup stylesheet registry")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_early_stylesheet_registry_checks(self):
        for omission in ("prepare_registry", "publish_registry"):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, "Missing pre-staging stylesheet registry"):
                    launcher.verify_result(report, args, identity, recipe, image)

    def test_host_requires_stylesheet_activation_before_live_mutations(self):
        for omission, message in (("activation_registry", "Missing stylesheet activation registry"),
                                  ("activation_manifest", "Missing stylesheet activation manifest")):
            with self.subTest(omission=omission):
                report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check=omission)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(report, args, identity, recipe, image)

        # A repeat publication has two manifest reads at this boundary, one
        # for activation and one for the independent live mutation check.
        report, args, identity, recipe, image = self.host_report("repeat", omitted_check="activation_manifest")
        with self.assertRaisesRegex(ValueError, "Missing (reused active stylesheet|fresh live pre-mutation)"):
            launcher.verify_result(report, args, identity, recipe, image)

    def boundary_trace(self, observations, *, phase, offset=0):
        calls = []

        def append(operation, path, *, mode=None, failed=False, checksum=None):
            start = offset + len(calls) + 1
            data = {"operation": operation, "interval": [start, start + 0.5, failed], "phase": phase, "verification_pass": 0}
            if operation in {"open", "read", "close"}:
                data["path"] = path
            else:
                data.update(path=None, metadata_paths=[path])
            if mode is not None:
                data["attributes_mode"] = mode
            if checksum is not None:
                data["sha256"] = checksum
            calls.append(data)

        def guard(path):
            append("lstat", path, mode=stat.S_IFDIR)
            append("normalize", path)

        for kind, path, checksum in observations:
            parent = benchmark.metadata_parent(path)
            if kind == "read":
                if parent != "$root":
                    append("normalize", parent)
                    guard(parent)
                guard(parent)
                append("lstat", path, mode=stat.S_IFREG)
                guard(parent)
                append("open", path)
                append("read", path, checksum=checksum)
                append("close", path)
                guard(parent)
                append("lstat", path, mode=stat.S_IFREG)
            elif kind == "absence":
                guard(parent)
                append("lstat", path, failed=True)
            elif kind == "directory":
                append("normalize", path)
                guard(path)
            elif kind == "remove":
                guard(parent)
                append("lstat", path, mode=stat.S_IFREG)
                guard(parent)
                append(kind, path)
            else:
                append(kind, path)
        return calls

    def test_retirement_requires_fresh_registry_and_retired_stylesheet_checks(self):
        marker = deploy.digest(b"marker")
        css_digest = stylesheet.path_digest(self.css)
        sample = {"affected_checksums": {self.css: {"before": css_digest, "after": None}}}
        registry = ("absence", deploy.CSS_RETENTION, None)
        retired = ("read", self.css, css_digest)
        staging = ("mkdir", ".world-illustrated-stage-" + "1" * 32, None)

        def verify(observations):
            calls = self.boundary_trace([*observations, ("read", deploy.PENDING, marker), ("remove", deploy.PENDING, None)], phase="finalization")
            step = {"command": "publish", "wire_calls": [calls], "phase_intervals": [["finalization", 0, len(calls) + 1]]}
            benchmark.verify_retention_transition(step, sample, calls, calls[-1], {self.css})

        verify([registry, retired, staging])
        for observations, message in (([retired, staging, registry], "Missing stylesheet retirement registry"),
                                      ([registry, staging, retired], "Missing stylesheet retirement checksum"),
                                      ([registry, ("read", self.css, deploy.digest(b"wrong")), staging], "Missing stylesheet retirement checksum"),
                                      ([registry, staging], "Missing stylesheet retirement checksum")):
            with self.subTest(observations=observations), self.assertRaisesRegex(ValueError, message):
                verify(observations)
        report, args, identity, recipe, image = self.host_report("single-nested-file", omitted_check="retirement_registry")
        with self.assertRaisesRegex(ValueError, "Missing stylesheet retirement registry"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_recovery_requires_independent_authorization_observations(self):
        marker, manifest = deploy.digest(b"marker"), deploy.digest(self.manifest)
        sample = {"transaction_marker_sha256": marker, "manifest_before_sha256": manifest}
        marker_read, manifest_read = ("read", deploy.PENDING, marker), ("read", deploy.MANIFEST, manifest)
        spans = [(0, 40), (40, 100)]

        def verify(authorization):
            calls = self.boundary_trace(authorization, phase="preparation_backup")
            calls.extend(self.boundary_trace([marker_read, manifest_read], phase="preparation_backup", offset=40))
            benchmark.verify_recovery_authorization({"wire_calls": [calls]}, sample, spans)

        verify([marker_read, manifest_read])
        for observations, message in (([manifest_read], "Missing recovery authorization marker"),
                                      ([marker_read], "Missing recovery authorization manifest"),
                                      ([manifest_read, marker_read], "Missing recovery authorization manifest"),
                                      ([marker_read, ("read", deploy.MANIFEST, deploy.digest(b"wrong"))], "Missing recovery authorization manifest")):
            with self.subTest(observations=observations), self.assertRaisesRegex(ValueError, message):
                verify(observations)
        with self.assertRaisesRegex(ValueError, "Missing independent SFTP recovery authorization boundary"):
            benchmark.verify_recovery_authorization({"wire_calls": [[]]}, sample, [spans[-1]])

    def test_restore_requires_directory_inventory_before_public_verification(self):
        present, absent = "ru/right-triangle", "en/right-triangle"
        directories = {present: True, absent: False}
        expected = [("directory", present, None), ("absence", absent, None)]
        cleanup = ("rmdir", ".world-illustrated-stage-" + "1" * 32, None)

        def verify(observations):
            calls = self.boundary_trace(observations, phase="staging_publish")
            calls.extend(self.boundary_trace(expected, phase="verification", offset=40))
            benchmark.verify_restored_directory_checks({"wire_calls": [calls]}, directories, {present}, 0, 40)

        verify([cleanup, *expected])
        for observations in ([cleanup], [*expected, cleanup], [cleanup, expected[0]], [cleanup, expected[1]]):
            with self.subTest(observations=observations), self.assertRaisesRegex(ValueError, "Missing restored before public SFTP directory verification"):
                verify(observations)

    def test_retention_registry_requires_distinct_checks_around_rename(self):
        stage = ".world-illustrated-stage-" + "1" * 32
        source = f"{stage}/retention"
        target = deploy.CSS_RETENTION
        digest = deploy.digest(b"registry")

        def verify(omission=None):
            calls = []

            def operation(name, path=None, *, metadata=None, mode=None, failed=False, checksum=None):
                offset = len(calls) + 1
                call = {"operation": name, "path": path, "interval": [offset, offset + 0.5, failed],
                        "phase": "finalization", "verification_pass": 0}
                if metadata is not None:
                    call["metadata_paths"] = metadata
                if mode is not None:
                    call["attributes_mode"] = mode
                if checksum is not None:
                    call["sha256"] = checksum
                calls.append(call)

            def guard(parent):
                operation("lstat", metadata=[parent], mode=stat.S_IFDIR)
                operation("normalize", metadata=[parent])

            def leaf(path, *, absent=False):
                guard(benchmark.metadata_parent(path))
                operation("lstat", metadata=[path], mode=stat.S_IFREG if not absent else None, failed=absent)

            def read_back(checksum):
                leaf(target)
                guard("$root")
                operation("open", target)
                operation("read", target, checksum=checksum)
                operation("close", target)
                leaf(target)

            if omission != "before":
                leaf(target, absent=True)
            leaf(source)
            leaf(target, absent=True)
            guard(stage)
            guard("$root")
            operation("rename", metadata=[source, target])
            mutation = calls[-1]
            if omission == "late":
                guard(stage)
            if omission != "after":
                read_back(deploy.digest(b"wrong") if omission == "wrong_digest" else digest)
            benchmark.verify_retention_registry(calls, mutation, digest, 0)

        verify()
        for omission, message in (("before", "Missing fresh SFTP stylesheet registry absence verification"),
                                  ("after", "Missing fresh SFTP stylesheet registry read-back"),
                                  ("late", "Missing fresh SFTP stylesheet registry read-back"),
                                  ("wrong_digest", "Missing stylesheet registry read-back")):
            with self.subTest(omission=omission), self.assertRaisesRegex(ValueError, message):
                verify(omission)

    def test_new_active_stylesheet_must_be_verified_before_dependent_publication(self):
        new_css = stylesheet.versioned_path(deploy.digest(b"new css"))
        page = "en/index.html"
        sample = {"affected_checksums": {self.css: {"before": stylesheet.path_digest(self.css), "after": None},
                                         new_css: {"before": None, "after": stylesheet.path_digest(new_css)},
                                         page: {"before": self.inventory[page], "after": deploy.digest(b"new homepage")}},
                  "manifest_before_sha256": deploy.digest(self.manifest), "transaction_marker_sha256": deploy.digest(b"marker")}

        def verify(css_check):
            calls = []

            def operation(name, path=None, *, metadata=None, digest=None, mode=None, failed=False):
                offset = len(calls) + 1
                call = {"operation": name, "path": path, "interval": [offset, offset + 0.5, failed]}
                if metadata is not None:
                    call["metadata_paths"] = metadata
                if digest is not None:
                    call["sha256"] = digest
                if mode is not None:
                    call["attributes_mode"] = mode
                calls.append(call)

            def guard(parent):
                operation("lstat", metadata=[parent], mode=stat.S_IFDIR)
                operation("normalize", metadata=[parent])

            def read(path, digest):
                parent = benchmark.metadata_parent(path)
                if path == new_css:
                    operation("normalize", metadata=[parent])
                    guard(parent)
                guard(parent)
                operation("lstat", metadata=[path], mode=stat.S_IFREG)
                guard(parent)
                operation("open", path)
                operation("read", path, digest=digest)
                operation("close", path)
                guard(parent)
                operation("lstat", metadata=[path], mode=stat.S_IFREG)

            def pending_absent():
                guard("$root")
                operation("lstat", metadata=[deploy.PENDING], failed=True)

            pending_absent()
            read(deploy.MANIFEST, sample["manifest_before_sha256"])
            pending_absent()
            pending_absent()
            guard("stage")
            operation("lstat", metadata=["stage/pending"], mode=stat.S_IFREG)
            pending_absent()
            guard("stage")
            guard("$root")
            operation("rename", metadata=["stage/pending", deploy.PENDING])
            read(deploy.PENDING, sample["transaction_marker_sha256"])
            guard("$root")
            operation("lstat", metadata=[deploy.CSS_RETENTION], failed=True)
            read(deploy.MANIFEST, sample["manifest_before_sha256"])
            operation("normalize", metadata=["assets"], failed=False)
            guard("assets")
            guard("assets")
            operation("lstat", metadata=[new_css], failed=True)
            guard("assets")
            operation("rename", metadata=["stage/css", new_css])
            if css_check == "before_page":
                read(new_css, stylesheet.path_digest(new_css))
            read(page, self.inventory[page])
            operation("posix_rename", metadata=["stage/page", page])
            if css_check == "after_page":
                read(new_css, stylesheet.path_digest(new_css))
            read(deploy.MANIFEST, sample["manifest_before_sha256"])
            operation("posix_rename", metadata=["stage/manifest", deploy.MANIFEST])
            for call in calls:
                call.update(phase="staging_publish", verification_pass=0)
            benchmark.verify_live_apply_checks({"command": "publish", "wire_calls": [calls]}, sample, 0, {new_css})

        verify("before_page")
        for defect in ("absent", "after_page"):
            with self.subTest(defect=defect), self.assertRaisesRegex(ValueError, "Missing new active stylesheet"):
                verify(defect)

    def test_absence_evidence_is_bound_to_the_failed_native_lstat_and_final_pass(self):
        interval = [0.31, 0.32, True]
        channels = [{"verification": {"lstat": [interval]}}]
        step = {"phase_intervals": [["verification", 0.1, 0.2], ["verification", 0.3, 0.4]],
                "verification_pass": 2, "http_responses": [], "verified_downloads": [],
                "missing_paths": [{"path": "ru/right-triangle/index.html", "verification_pass": 2}],
                "sftp_verification_evidence": [{"channel": 0, "operation": "lstat", "interval": interval,
                                               "path": "ru/right-triangle/index.html", "verification_pass": 2}]}
        benchmark.verify_sftp_verification_order(step, channels, 1e-8)
        for field, value, message in (("verification_pass", 1, "outside its chronological pass"),
                                      ("path", "ru/other/index.html", "absence evidence differs")):
            with self.subTest(field=field):
                wrong = copy.deepcopy(step)
                wrong["sftp_verification_evidence"][0][field] = value
                with self.assertRaisesRegex(ValueError, message):
                    benchmark.verify_sftp_verification_order(wrong, channels, 1e-8)

    def test_sftp_channel_evidence_rejects_unsafe_or_unobserved_overlap(self):
        primary = {"verification": {"read": [[0.10, 0.20, False]], "remove": [[0.30, 0.40, False]]}}
        peer = {"verification": {"read": [[0.11, 0.21, False]]}}
        def verify(first, second):
            aggregate = {"verification": {
                "read": first["verification"]["read"] + second["verification"].get("read", []),
                "remove": first["verification"]["remove"]}}
            step = {"observed_client_intervals_by_phase": aggregate, "instrumented_sftp_channels": [first, second],
                    "observed_sftp_open_modes": [[], []], "operation_intervals": {"verification": {"sftp": aggregate["verification"]}}}
            benchmark.verify_sftp_channels(step, [first, second], 1e-8)
        verify(primary, peer)
        with self.assertRaisesRegex(ValueError, "verification overlaps a primary mutation"):
            verify(primary, {"verification": {"read": [[0.35, 0.45, False]]}})
        with self.assertRaisesRegex(ValueError, "read-only SFTP channel"):
            verify(primary, {"verification": {"write": [[0.11, 0.21, False]]}})
        with self.assertRaisesRegex(ValueError, "Overlapping operations on one SFTP channel"):
            verify(primary, {"verification": {"read": [[0.11, 0.21, False], [0.12, 0.22, False]]}})

    def test_sftp_channel_open_modes_are_reconciled_and_protect_write_opens(self):
        primary = {"staging_publish": {"open": [[0.1, 0.2, False]]}}
        peer = {"staging_publish": {"open": [[0.15, 0.25, False]]}}
        step = {"observed_client_intervals_by_phase": {"staging_publish": {
            "open": primary["staging_publish"]["open"] + peer["staging_publish"]["open"]}},
            "observed_sftp_open_modes": [["rb"], ["rb"]], "instrumented_sftp_channels": [primary, peer],
            "operation_intervals": {"staging_publish": {"sftp": {"open": primary["staging_publish"]["open"] + peer["staging_publish"]["open"]}}}}
        benchmark.verify_sftp_channels(step, [primary, peer], 1e-8)
        for modes, message in (([["rb"], ["xb+"]], "Unexpected write open"),
                               ([["xb+"], ["rb"]], "verification overlaps a primary mutation"),
                               ([["rb"], []], "Invalid SFTP channel open-mode evidence")):
            with self.subTest(modes=modes), self.assertRaisesRegex(ValueError, message):
                benchmark.verify_sftp_channels(dict(step, observed_sftp_open_modes=modes), [primary, peer], 1e-8)

    def test_instrumented_sftp_writes_cannot_overlap_on_the_primary_channel(self):
        native = [{"staging_publish": {"write": [[0.10, 0.11, False], [0.20, 0.21, False],
                                                   [0.30, 0.31, False], [0.40, 0.41, False]]}},
                  {"staging_publish": {"read": [[0.5, 0.6, False]]}},
                  {"staging_publish": {"read": [[0.51, 0.61, False]]}}]
        recorded = copy.deepcopy(native)
        observed = {"staging_publish": {"write": copy.deepcopy(native[0]["staging_publish"]["write"]),
                                        "read": [native[1]["staging_publish"]["read"][0], native[2]["staging_publish"]["read"][0]]}}
        step = {"observed_client_intervals_by_phase": observed, "observed_sftp_open_modes": [[], [], []],
                "instrumented_sftp_channels": recorded,
                "operation_intervals": {"staging_publish": {"sftp": copy.deepcopy(observed["staging_publish"])}}}
        benchmark.verify_sftp_channels(step, native, 1e-8)
        for event in recorded[0]["staging_publish"]["write"]:
            event[:2] = [0.10, 0.41]
        step["operation_intervals"]["staging_publish"]["sftp"]["write"] = copy.deepcopy(recorded[0]["staging_publish"]["write"])
        with self.assertRaisesRegex(ValueError, "Overlapping operations on one SFTP channel"):
            benchmark.verify_sftp_channels(step, native, 1e-8)

    def test_host_rejects_sftp_channels_without_independent_session_setup(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        step["observed_sftp_channels"] = [step["observed_client_intervals_by_phase"], {}]
        with self.assertRaisesRegex(ValueError, "Timed SSH calls differ from observed operations in phase"):
            launcher.verify_result(report, args, identity, recipe, image)

    def timing_evidence(self, step):
        def group(counts):
            return {"elapsed_seconds": 0.002 * sum(counts.values()), "operations": {
                name: {"count": count, "exceptions": 0, "min_seconds": 0.002, "median_seconds": 0.002,
                       "p95_seconds": 0.002, "max_seconds": 0.002, "sum_seconds": 0.002 * count,
                       "elapsed_seconds": 0.002 * count}
                for name, count in counts.items()}}
        step["observed_client_operations_by_phase"] = {"preparation_backup": dict(step["sftp_operations"])}
        step["observed_client_seconds_by_phase"] = {"preparation_backup": {
            name: count * 0.001 for name, count in step["sftp_operations"].items()}}
        step["observed_ssh_seconds"] = {"connect": 0.001, "open_sftp": 0.001}
        evidence = {"other": {"ssh": group({"connect": 1, "open_sftp": 1})},
                    "preparation_backup": {"sftp": group(step["sftp_operations"])}}
        step["phase_intervals"] = [["preparation_backup", 0.05, 0.25]]
        ssh_events = {"connect": [[0.005, 0.007, False]], "open_sftp": [[0.009, 0.011, False]]}
        step["observed_ssh_intervals"] = {name: [[start + 0.0005, end - 0.0005, failed] for start, end, failed in events]
                                          for name, events in ssh_events.items()}
        sftp_events = {}
        start = 0.06
        for name, count in step["sftp_operations"].items():
            sftp_events[name] = [[start + index * 0.003, start + index * 0.003 + 0.002, False] for index in range(count)]
            start += count * 0.003
        step["observed_client_intervals_by_phase"] = {"preparation_backup": {
            name: [[start + 0.0005, end - 0.0005, failed] for start, end, failed in events] for name, events in sftp_events.items()}}
        step["operation_intervals"] = {"other": {"ssh": ssh_events}, "preparation_backup": {"sftp": sftp_events}}
        if step["http_responses"]:
            evidence["verification"] = {"https": group({"GET": len(step["http_responses"])})}
            if step["verification_pass"] == 3:
                step["phase_intervals"].append(["verification", 0.21, 0.25])
            step["phase_intervals"].append(["verification", 0.25, 0.35])
            step["operation_intervals"]["verification"] = {"https": {"GET": [
                # The synthetic serial requests share exact boundary values.
                [response["observed_started_seconds"], 0.25 + (index + 1) * 0.002, False]
                for index, response in enumerate(step["http_responses"])]}}
            step["phase_intervals"].append(["verification", 0.36, 0.43])
            step["phase_seconds"]["verification"] = 0.21 if step["verification_pass"] == 3 else 0.17
            step["phase_intervals"].append(["finalization", 0.47, 0.49])
            step["phase_seconds"]["finalization"] = 0.02
            evidence["finalization"] = {"sftp": group({"remove": 1})}
            step["operation_intervals"]["finalization"] = {"sftp": {"remove": [[0.475, 0.477, False]]}}
            step["observed_client_intervals_by_phase"]["finalization"] = {"remove": [[0.4755, 0.4765, False]]}
            step["observed_client_operations_by_phase"]["finalization"] = {"remove": 1}
            step["observed_client_seconds_by_phase"]["finalization"] = {"remove": 0.001}
            step["sftp_operations"]["remove"] = 1
            step["observed_client_operations"]["remove"] = 1
        step["sftp_verification_evidence"] = []
        downloads = [event for event in step.get("verified_downloads", []) if event["verification_pass"]]
        if downloads:
            events = [[0.365 + index * 0.003, 0.367 + index * 0.003, False] for index in range(len(downloads))]
            native = [[start + 0.0005, end - 0.0005, failed] for start, end, failed in events]
            evidence["verification"]["sftp"] = group({"read": len(events)})
            step["operation_intervals"]["verification"]["sftp"] = {"read": events}
            step["observed_client_intervals_by_phase"]["verification"] = {"read": native}
            step["observed_client_operations_by_phase"]["verification"] = {"read": len(events)}
            step["observed_client_seconds_by_phase"]["verification"] = {"read": 0.001 * len(events)}
            step["sftp_operations"]["read"] = len(events)
            step["observed_client_operations"]["read"] = len(events)
            step["sftp_verification_evidence"] = [{"channel": 0, "operation": "read", "interval": list(interval),
                **{key: event[key] for key in ("path", "sha256", "bytes", "verification_pass")}}
                for interval, event in zip(native, downloads, strict=True)]
        step["observed_sftp_channels"] = [copy.deepcopy(step["observed_client_intervals_by_phase"])]
        step["instrumented_sftp_channels"] = [{phase: copy.deepcopy(subsystems["sftp"])
                                              for phase, subsystems in step["operation_intervals"].items() if "sftp" in subsystems}]
        step["observed_sftp_open_modes"] = [[]]
        return evidence

    def host_protocol_evidence(self, step, affected, original_directories, phase_reads, omitted_check=None):
        """Produce a synthetic, chronological command with explicit file guards."""
        prepare, staging, first, finish_gate, final, finalize, other = [], [], [], [], [], [], []
        present = {path for path, states in affected.items() if states["before"] is not None} | {deploy.MANIFEST}

        def metadata(calls, name, path, number=0, kind=None):
            calls.append((name, path, "metadata", number, 0, kind))

        def guard(calls, path, number=0):
            metadata(calls, "lstat", path, number, "directory")
            metadata(calls, "normalize", path, number)

        def lookup(calls, path, number=0):
            if omitted_check != "initial_canonical_lookup":
                metadata(calls, "normalize", path, number)
            guard(calls, path, number)

        def absent(calls, path, number=0):
            parent = benchmark.metadata_parent(path)
            nested_file = path in affected and parent != "$root"
            if nested_file:
                lookup(calls, parent, number)
            guard(calls, parent, number)
            metadata(calls, "lstat", path, number, "missing")
            if nested_file and omitted_check != "nested_absence_guard":
                guard(calls, parent, number)

        def absent_before_apply(calls, path, created=()):
            # Missing nested material directories are established by the first
            # absent ancestor, as in the actual SFTP directory walk.
            for parent in reversed(PurePosixPath(path).parents):
                if original_directories.get(parent.as_posix()) is False and parent.as_posix() not in created:
                    path = parent.as_posix()
                    break
            absent(calls, path)

        def append_file(calls, event, mode):
            path, scope = event["path"], event["scope"]
            number = event.get("verification_pass", 0)
            parent = benchmark.metadata_parent(path)
            if mode == "rb":
                if path in affected and parent != "$root":
                    lookup(calls, parent, number)
                guard(calls, parent, number)
                metadata(calls, "lstat", path, number, "regular")
            else:
                present.add(path)
            guard(calls, parent, number)
            calls.append(("open", path, scope, number, 0, mode))
            calls.append(("read" if mode == "rb" else "write", path, scope, number, event["bytes"],
                          event["sha256"] if mode == "rb" else None))
            if mode != "rb":
                calls.append(("chmod", path, scope, number, 0, None))
            calls.append(("close", path, scope, number, 0, None))
            if mode == "rb":
                guard(calls, parent, number)
                metadata(calls, "lstat", path, number, "regular")

        def mutate(calls, name, path):
            if name in {"rename", "posix_rename"}:
                source, destination = map(benchmark.metadata_parent, path)
                if path[1] in affected and destination != "$root":
                    lookup(calls, destination)
                if omitted_check != "rename_source_check":
                    guard(calls, source)
                    metadata(calls, "lstat", path[0], kind="regular")
                if omitted_check != "rename_target_check":
                    guard(calls, destination)
                    metadata(calls, "lstat", path[1], kind="regular" if path[1] in present else "missing")
                guard(calls, source)
                if source != destination:
                    guard(calls, destination)
                present.remove(path[0])
                present.add(path[1])
            elif name == "remove":
                parent = benchmark.metadata_parent(path)
                if path in affected and parent != "$root":
                    lookup(calls, parent)
                if omitted_check != "remove_file_check" or path not in affected:
                    guard(calls, parent)
                    metadata(calls, "lstat", path, kind="regular")
                guard(calls, parent)
                present.remove(path)
            elif name == "rmdir":
                guard(calls, path)
                guard(calls, benchmark.metadata_parent(path))
            else:
                guard(calls, benchmark.metadata_parent(path))
            metadata(calls, name, path)
            if name == "mkdir":
                guard(calls, path)

        uploads = {event["path"]: event for event in step["verified_uploads"]}
        reads = step["verified_downloads"]
        append_file(prepare, uploads[deploy.OPERATION_LOCK], "xb+")
        def read_group(calls, name):
            for event in phase_reads.get(name, ()):
                append_file(calls, event, "rb")

        append_file(prepare, next(event for event in reads if event["path"] == deploy.OPERATION_LOCK), "rb")
        if omitted_check != f"{step['command']}_entry_gate":
            absent(prepare, deploy.PENDING)
        preparation_reads = phase_reads.get("preparation", ())
        if step["command"] == "prepare":
            append_file(prepare, next(event for event in preparation_reads if event["path"] == deploy.MANIFEST), "rb")
            preparation_reads = [event for event in preparation_reads if event["path"] != deploy.MANIFEST]
        if omitted_check != f"{step['command']}_registry":
            absent(prepare, deploy.CSS_RETENTION)
        for event in preparation_reads:
            append_file(prepare, event, "rb")
        if step["command"] == "prepare" or omitted_check != "pre_staging_files":
            for path, states in affected.items():
                if states["before"] is None:
                    absent_before_apply(prepare, path)
        if step["command"] == "prepare" or omitted_check != "pre_staging_directories":
            for path, existed in original_directories.items():
                if existed:
                    lookup(prepare, path)
                else:
                    absent_before_apply(prepare, path)

        after_marker = {event["path"]: event for event in phase_reads.get("after_marker", ())}
        for event in reads:
            if event["verification_pass"]:
                append_file(first if event["verification_pass"] == 1 else final, event, "rb")

        def release_lock(calls):
            read_group(calls, "lock_release")
            mutate(calls, "remove", deploy.OPERATION_LOCK)

        if step["command"] == "prepare":
            release_lock(prepare)
        else:
            roles = {event["role"]: event["path"] for event in uploads.values() if event["role"] != "content"}
            directory = benchmark.metadata_parent(roles["probe"])
            mutate(staging, "mkdir", directory)

            def upload(path):
                append_file(staging, uploads[path], "xb+")
                for event in reads:
                    if not event["verification_pass"] and event["path"] == path:
                        append_file(staging, event, "rb")

            for path, event in uploads.items():
                if event["role"] in {"manifest", "content", "probe", "replacement"}:
                    upload(path)
            mutate(staging, "posix_rename", (roles["probe"], roles["replacement"]))
            upload(roles["pending"])
            read_group(staging, "pre_apply")
            if omitted_check != "pre_apply":
                if omitted_check != "pre_apply_absence":
                    for path, states in affected.items():
                        if states["before"] is None:
                            absent_before_apply(staging, path)
                if omitted_check != "pre_apply_directories":
                    for path, existed in original_directories.items():
                        if existed:
                            lookup(staging, path)
                        else:
                            absent_before_apply(staging, path)
            if omitted_check != "pre_record_gate":
                absent(staging, deploy.PENDING)
            read_group(staging, "pre_record")
            if omitted_check != "pre_record_pending":
                absent(staging, deploy.PENDING)
            if omitted_check != "post_record_gate":
                absent(staging, deploy.PENDING)
            mutate(staging, "rename", (roles["pending"], deploy.PENDING))
            append_file(staging, after_marker[deploy.PENDING], "rb")
            if omitted_check != "activation_registry":
                absent(staging, deploy.CSS_RETENTION)
            read_group(staging, "activation_manifest")
            if self.css in after_marker:
                append_file(staging, after_marker[self.css], "rb")
            remaining = {path for path in uploads if benchmark.metadata_parent(path) == directory} - {roles["probe"], roles["pending"]}
            created = set()
            # Use explicit authenticated target-path mutations to build the
            # positive synthetic trace, retaining the stage/read-back sequence.
            for name, destination in benchmark.expected_live_mutations(affected, "publish", False):
                if destination in after_marker:
                    append_file(staging, after_marker[destination], "rb")
                elif (destination in affected and affected[destination]["before"] is None
                      and omitted_check not in {"live_recheck", "live_absence"}):
                    absent_before_apply(staging, destination, created)
                if name == "remove":
                    mutate(staging, name, destination)
                    continue
                for parent in reversed(PurePosixPath(destination).parents):
                    value = parent.as_posix()
                    if original_directories.get(value) is False and value not in created:
                        mutate(staging, "mkdir", value)
                        created.add(value)
                if destination == deploy.MANIFEST:
                    source = roles["manifest"]
                else:
                    source = next(path for path in sorted(remaining) if uploads[path]["sha256"] == affected[destination]["after"]
                                  and uploads[path]["role"] == "content")
                mutate(staging, name, (source, destination))
                remaining.remove(source)
            for path in sorted(remaining):
                mutate(staging, "remove", path)
            mutate(staging, "rmdir", directory)
            read_group(finish_gate, "finish_gate")
            if omitted_check != "retirement_registry":
                absent(finalize, deploy.CSS_RETENTION)
            read_group(finalize, "marker_release")
            mutate(finalize, "remove", deploy.PENDING)
            read_group(finalize, "cleanup_lock")
            if omitted_check != "cleanup_pending":
                absent(finalize, deploy.PENDING)
            read_group(finalize, "cleanup_manifest")
            if omitted_check != "cleanup_registry":
                absent(finalize, deploy.CSS_RETENTION)
            release_lock(other)
        for event in step["missing_paths"]:
            number = event["verification_pass"]
            destination = first if number == 1 else final
            absent(destination, event["path"], number)
        if step["command"] != "prepare" and omitted_check != "final_directories":
            directory_checks = []
            for path in original_directories:
                lookup(directory_checks, path, 3)
            if omitted_check == "early_final_directories":
                final[:0] = directory_checks
            else:
                final.extend(directory_checks)
        phases = [("preparation_backup", 0.06, 0.24, prepare)]
        if staging:
            phases = [("preparation_backup", 0.051, 0.085, prepare), ("staging_publish", 0.086, 0.209, staging)]
            step["phase_intervals"] = [["preparation_backup", 0.05, 0.085], ["staging_publish", 0.085, 0.21]] + [
                span for span in step["phase_intervals"] if span[0] not in {"preparation_backup", "staging_publish"}]
            step["phase_seconds"].update(preparation_backup=0.035, staging_publish=0.125)
        if first:
            phases.append(("verification", 0.211, 0.249, first))
        if finish_gate:
            phases.append(("other", 0.351, 0.359, finish_gate))
        if final:
            phases.append(("verification", 0.365, 0.425, final))
        if finalize:
            phases.extend([("finalization", 0.471, 0.489, finalize), ("other", 0.491, 0.499, other)])
        if staging:
            step["operation_intervals"].setdefault("staging_publish", {})
        for group in step["operation_intervals"].values():
            group.pop("sftp", None)
        native, measured, wire_calls, modes, verify_reads = {}, {}, [], [], []
        wire_requests = {}
        packet_id = 0
        single = {"lstat": ("lstat", "attrs"), "normalize": ("realpath", "name"), "open": ("open", "handle"),
                  "close": ("close", "status"), "chmod": ("fsetstat", "status"), "remove": ("remove", "status"),
                  "mkdir": ("mkdir", "status"), "rmdir": ("rmdir", "status"), "rename": ("rename", "status"),
                  "posix_rename": ("extended", "status")}
        final_downloads = {(event["path"], event["verification_pass"]): event
                           for event in step["verified_downloads"] if event["verification_pass"]}
        for phase, start, end, specs in phases:
            duration = min(0.002, (end - start) / (len(specs) * 1.5))
            native.setdefault(phase, {})
            measured.setdefault(phase, {})
            for name, path, scope, number, length, mode in specs:
                failed = name == "lstat" and mode == "missing"
                outer = [start, start + duration, failed]
                interval = [start + duration * 0.075, start + duration * 0.925, failed]
                start += duration * 1.5
                native[phase].setdefault(name, []).append(interval)
                measured[phase].setdefault(name, []).append(outer)
                if name == "open":
                    modes.append(mode)
                if name in single:
                    request, response = single[name]
                    packet_specs = [(request, "status", 0, benchmark.SFTP_NO_SUCH_FILE) if failed else (request, response, 0, 0)]
                else:
                    chunk = benchmark.SFTP_READ_CHUNK if name == "read" else benchmark.SFTP_WRITE_CHUNK
                    packet_specs = [(name, "data" if name == "read" else "status", min(chunk, length - offset), 0)
                                    for offset in range(0, length, chunk)]
                    if name == "read":
                        packet_specs.append(("read", "status", 0, 1))
                packets = []
                offset = 0
                metadata = {}
                if scope == "metadata":
                    paths = list(path) if name in {"rename", "posix_rename"} else [path]
                    metadata["metadata_paths"] = paths
                    if failed:
                        metadata["errno"] = errno.ENOENT
                    elif name == "lstat":
                        if mode == "directory":
                            permissions = 0o700 if path.startswith(".world-illustrated-stage-") else 0o755
                            if permissions == 0o700 and omitted_check == "staging_directory_permissions":
                                permissions = 0o755
                            metadata["attributes_mode"] = stat.S_IFDIR | permissions
                        else:
                            permissions = 0o666 if path in uploads and omitted_check == "staged_file_permissions" else 0o644
                            metadata["attributes_mode"] = stat.S_IFREG | permissions
                    elif name == "normalize":
                        metadata["canonical_path"] = paths[0]
                for index, (request, response, size, status) in enumerate(packet_specs):
                    packet_id += 1
                    width = (interval[1] - interval[0]) / len(packet_specs)
                    packet = {"id": packet_id, "name": request, "response": response, "scope": scope, "bytes": size,
                              "started": interval[0] + width * index,
                              "completed": interval[1] if index == len(packet_specs) - 1 else interval[0] + width * (index + 1)}
                    if response == "status":
                        packet["status"] = status
                    if scope == "metadata":
                        packet.update({key: value for key, value in metadata.items() if key != "errno"})
                        if name == "posix_rename":
                            packet["extension"] = "posix-rename@openssh.com"
                    elif path is not None:
                        packet["path"] = path
                    if name in {"read", "write"}:
                        packet["offset"] = offset
                        packet["requested_bytes"] = benchmark.SFTP_READ_CHUNK if name == "read" else size
                        offset += size
                    packets.append(packet)
                    key = f"{scope}:{request}"
                    wire_requests[key] = wire_requests.get(key, 0) + 1
                wire_calls.append({"phase": phase, "operation": name, "scope": scope, **metadata,
                                   **({"sha256": mode} if name == "read" else {}),
                                   "path": path if scope != "metadata" else None,
                                   "verification_pass": number, "interval": interval[:], "packets": packets})
                if name == "read" and number:
                    verify_reads.append({"channel": 0, "operation": "read", "interval": interval[:],
                                         **{key: final_downloads[path, number][key] for key in ("path", "sha256", "bytes", "verification_pass")}})
                elif failed and number:
                    verify_reads.append({"channel": 0, "operation": "lstat", "interval": interval[:],
                                         "path": path, "verification_pass": number})
            step["operation_intervals"][phase]["sftp"] = measured[phase]
        step["observed_client_intervals_by_phase"] = native
        step["observed_sftp_channels"] = [copy.deepcopy(native)]
        step["instrumented_sftp_channels"] = [copy.deepcopy(measured)]
        step["observed_sftp_open_modes"] = [modes]
        step["sftp_verification_evidence"] = verify_reads
        step["wire_calls"] = [wire_calls]
        step["wire_requests"] = wire_requests
        step["observed_client_operations_by_phase"] = {phase: {name: len(events) for name, events in operations.items()}
                                                       for phase, operations in native.items()}
        step["observed_client_seconds_by_phase"] = {phase: {name: sum(end - start for start, end, _ in events)
                                                           for name, events in operations.items()} for phase, operations in native.items()}
        counts = {}
        for operations in step["observed_client_operations_by_phase"].values():
            for name, count in operations.items():
                counts[name] = counts.get(name, 0) + count
        step["sftp_operations"] = counts.copy()
        step["observed_client_operations"] = counts.copy()
        metrics = deploy.DeploymentMetrics()
        for phase, groups in step["operation_intervals"].items():
            for subsystem, operations in groups.items():
                for name, events in operations.items():
                    for start, end, failed in events:
                        metrics.record_timing(phase, subsystem, name, start, end, failed)
        step["operation_timings"] = metrics.operation_timings()

    def test_host_rejects_missing_or_inconsistent_operation_timings(self):
        report, args, identity, recipe, image = self.host_report()
        for field in ("operation_timings", "sftp", "https"):
            with self.subTest(field=field):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                if field == "operation_timings":
                    del step[field]
                else:
                    phase = "preparation_backup" if field == "sftp" else "verification"
                    operation = next(iter(step["operation_timings"][phase][field]["operations"].values()))
                    operation["count"] += 1
                with self.assertRaisesRegex(ValueError, "timing evidence|Timed SFTP|Timed HTTP"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_impossible_duration_or_phase_attribution(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        for defect in ("zero", "phase", "sum", "independent", "http", "sftp_phase"):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                timings = step["operation_timings"]
                if defect == "zero":
                    for groups in timings.values():
                        for group in groups.values():
                            group["elapsed_seconds"] = 0
                            for stats in group["operations"].values():
                                for key in stats:
                                    if key.endswith("_seconds"):
                                        stats[key] = 0
                elif defect == "phase":
                    timings["verification"]["ssh"] = timings.pop("other")["ssh"]
                elif defect == "sum":
                    timings["other"]["ssh"]["operations"]["connect"]["sum_seconds"] = 1_000_000
                elif defect == "independent":
                    step["observed_ssh_seconds"]["connect"] = 0.01
                elif defect == "http":
                    step["http_responses"][0]["observed_completed_seconds"] += 0.05
                else:
                    timings["verification"]["sftp"] = timings.pop("preparation_backup")["sftp"]
                with self.assertRaisesRegex(ValueError, "timing phase|timing subsystem|duration|HTTP elapsed time|HTTP manifest checks must bracket"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_forged_statistics_and_operation_chronology(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        for defect in ("distribution", "exception", "http_before_ssh", "serial_overlap", "phase_window"):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                if defect == "distribution":
                    stats = step["operation_timings"]["staging_publish"]["sftp"]["operations"]["write"]
                    self.assertGreaterEqual(stats["count"], 4)
                    # Ordered quantiles and min/max sum bounds alone allow
                    # these impossible median and p95 values.
                    duration = stats["median_seconds"]
                    stats.update(min_seconds=duration / 2, median_seconds=duration * 1.5,
                                 p95_seconds=duration * 1.5, max_seconds=duration * 1.5)
                elif defect == "exception":
                    step["operation_timings"]["other"]["ssh"]["operations"]["connect"]["exceptions"] = 1
                elif defect == "http_before_ssh":
                    shift = step["http_responses"][0]["observed_started_seconds"] - 0.0001
                    for response in step["http_responses"]:
                        response["observed_started_seconds"] -= shift
                        response["observed_completed_seconds"] -= shift
                elif defect == "serial_overlap":
                    # Move the SFTP evidence into a real phase but overlap
                    # the SSH setup: each isolated subsystem still fits.
                    group = step["operation_intervals"]
                    moved = group.pop("preparation_backup")["sftp"]
                    other = group["other"]["sftp"]
                    for name, events in moved.items():
                        for event in events:
                            event[0] -= 0.045
                            event[1] -= 0.045
                        other.setdefault(name, []).extend(events)
                    for field in ("observed_client_intervals_by_phase", "observed_sftp_channels", "instrumented_sftp_channels"):
                        view = step[field] if field == "observed_client_intervals_by_phase" else step[field][0]
                        moved = view.pop("preparation_backup")
                        for name, events in moved.items():
                            for event in events:
                                event[0] -= 0.045
                                event[1] -= 0.045
                            view["other"].setdefault(name, []).extend(events)
                    view = step["observed_client_intervals_by_phase"]
                    step["observed_client_operations_by_phase"] = {phase: {name: len(events) for name, events in operations.items()}
                                                                   for phase, operations in view.items()}
                    step["observed_client_seconds_by_phase"] = {phase: {name: math.fsum(end - start for start, end, _ in events)
                                                                         for name, events in operations.items()} for phase, operations in view.items()}
                    metrics = deploy.DeploymentMetrics()
                    for phase, subsystems in step["operation_intervals"].items():
                        for subsystem, operations in subsystems.items():
                            for name, events in operations.items():
                                for start, end, failed in events:
                                    metrics.record_timing(phase, subsystem, name, start, end, failed)
                    step["operation_timings"] = metrics.operation_timings()
                else:
                    step["phase_intervals"][0][2] -= 0.025
                with self.assertRaisesRegex(ValueError, "statistics differ|observed response|subsystem intervals overlap|phase intervals differ|outside its measured phase|SFTP session must be open before"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_consistently_reordered_subsystems(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)

        def shift(events, seconds):
            for event in events:
                event[0] += seconds
                event[1] += seconds

        def shift_ssh(step, name, seconds):
            shift(step["operation_intervals"]["other"]["ssh"][name], seconds)
            shift(step["observed_ssh_intervals"][name], seconds)

        def shift_phase(step, name, seconds):
            for span in step["phase_intervals"]:
                if span[0] == name:
                    span[1] += seconds
                    span[2] += seconds
            for events in step["operation_intervals"][name].values():
                for intervals in events.values():
                    shift(intervals, seconds)
            for intervals in step["observed_client_intervals_by_phase"].get(name, {}).values():
                shift(intervals, seconds)
            for field in ("observed_sftp_channels", "instrumented_sftp_channels"):
                for channel in step[field]:
                    for intervals in channel.get(name, {}).values():
                        shift(intervals, seconds)

        def shift_http(step, seconds):
            span = [span for span in step["phase_intervals"] if span[0] == "verification"][1]
            span[1] += seconds
            span[2] += seconds
            shift(step["operation_intervals"]["verification"]["https"]["GET"], seconds)
            for response in step["http_responses"]:
                response["observed_started_seconds"] += seconds
                response["observed_completed_seconds"] += seconds

        def shift_first_verification(step, seconds):
            span = next(span for span in step["phase_intervals"] if span[0] == "verification" and span[1] == 0.21)
            start, end = span[1:]
            span[1] += seconds
            span[2] += seconds
            for operations in (step["operation_intervals"]["verification"]["sftp"],
                               step["observed_client_intervals_by_phase"]["verification"],
                               step["observed_sftp_channels"][0]["verification"],
                               step["instrumented_sftp_channels"][0]["verification"]):
                for events in operations.values():
                    shift([event for event in events if start <= event[0] and event[1] <= end], seconds)
            for event in step["sftp_verification_evidence"]:
                if event["verification_pass"] == 1:
                    shift([event["interval"]], seconds)

        for defect, message in (("session_before_connect", "SSH connection must succeed before"),
                                ("failed_ssh", "SSH connection must succeed before"),
                                ("ssh_after_all", "SFTP session must be open before"),
                                ("http_before_ssh", "SFTP session must be open before"),
                                ("http_before_staging", "SFTP operations must precede public HTTPS|outside its chronological pass|Public HTTPS checks must finish")):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                if defect == "session_before_connect":
                    shift_ssh(step, "connect", 0.012)
                elif defect == "failed_ssh":
                    step["operation_intervals"]["other"]["ssh"]["connect"][0][2] = True
                    step["observed_ssh_intervals"]["connect"][0][2] = True
                    step["operation_timings"]["other"]["ssh"]["operations"]["connect"]["exceptions"] = 1
                elif defect == "ssh_after_all":
                    # Preserve every duration, statistic and phase window.
                    # Move both views of the connection after SFTP and HTTP.
                    shift_ssh(step, "connect", 0.44)
                    shift_ssh(step, "open_sftp", 0.44)
                elif defect == "http_before_ssh":
                    shift_http(step, -0.245)
                    shift_ssh(step, "connect", 0.105)
                    shift_ssh(step, "open_sftp", 0.105)
                    shift_phase(step, "preparation_backup", 0.1)
                    shift_phase(step, "staging_publish", 0.1)
                    shift_first_verification(step, 0.1)
                else:
                    shift_http(step, -0.22)
                    shift_phase(step, "preparation_backup", 0.10)
                    shift_phase(step, "staging_publish", 0.10)
                    shift_first_verification(step, 0.1)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rechecks_requested_profile_and_each_sample_queue(self):
        report, args, identity, recipe, image = self.host_report(profile="wan-6ms")
        sample = report["samples"][0]
        prepared, published = sample["steps"]
        publication = sample["publication"]
        profile = report["network_profile"]
        queue = sample["network_qdisc_before"][0]
        launcher.verify_result(report, args, identity, recipe, image)
        with self.assertRaisesRegex(ValueError, "Actual network profile differs"):
            launcher.verify_result({**report, "network_profile": {**profile, "name": "loopback"}}, args, identity, recipe, image)
        with self.assertRaisesRegex(ValueError, "profile changed"):
            launcher.verify_result({**report, "samples": [{**sample, "network_qdisc_before": [{**queue, "handle": "2:"}]}]}, args, identity, recipe, image)
        with self.assertRaisesRegex(ValueError, "code, recipe or base image identity changed"):
            launcher.verify_result({**report, "environment": {**report["environment"], "source_only_python": False}}, args, identity, recipe, image)
        wrong = {**published, "wire_write_bytes": published["wire_write_bytes"] + 100}
        with self.assertRaisesRegex(ValueError, "Actual SFTP writes differ"):
            launcher.verify_result({**report, "samples": [{**sample, "steps": [prepared, wrong]}]}, args, identity, recipe, image)
        wrong = {**published, "wire_read_bytes": 100}
        with self.assertRaisesRegex(ValueError, "Actual SFTP DATA responses differ"):
            launcher.verify_result({**report, "samples": [{**sample, "steps": [prepared, wrong]}]}, args, identity, recipe, image)
        wrong = {**publication, "sftp_bytes": published["sftp_bytes"]}
        with self.assertRaisesRegex(ValueError, "Publication sftp_bytes aggregate differs"):
            launcher.verify_result({**report, "samples": [{**sample, "publication": wrong}]}, args, identity, recipe, image)
        wrong = {**published, "observed_client_operations": {**published["observed_client_operations"], "lstat": 10}}
        with self.assertRaisesRegex(ValueError, "Reported SFTP client operations differ"):
            launcher.verify_result({**report, "samples": [{**sample, "steps": [prepared, wrong]}]}, args, identity, recipe, image)
        probe = next(event["path"] for event in published["verified_uploads"] if event["role"] == "probe")
        wrong = {**published, "verified_downloads": [event for event in published["verified_downloads"] if event["path"] != probe],
                 "wire_downloads": [event for event in published["wire_downloads"] if event["path"] != probe]}
        with self.assertRaisesRegex(ValueError, "Missing verified staging read-back"):
            launcher.verify_result({**report, "samples": [{**sample, "steps": [prepared, wrong]}]}, args, identity, recipe, image)

    def test_host_recomputes_scalability_summary_and_compares_samples(self):
        report, args, identity, recipe, image = self.host_report(sizes=(15, 100))
        launcher.verify_result(report, args, identity, recipe, image)
        missing = {key: value for key, value in report.items() if key != "scalability"}
        with self.assertRaisesRegex(ValueError, "Worker scalability summary differs"):
            launcher.verify_result(missing, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        wrong["scalability"]["repeat"]["client_operations"] += 10
        with self.assertRaisesRegex(ValueError, "Worker scalability summary differs"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        bigger = wrong["samples"][1]
        for field in ("sftp_operations", "observed_client_operations"):
            bigger["steps"][1][field]["lstat"] += 100
        bigger["steps"][1]["wire_requests"]["metadata:lstat"] += 100
        self.recombine_publication(bigger)
        with self.assertRaisesRegex(ValueError, "Client operations grew"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_missing_final_checksum_expectations(self):
        report, args, identity, recipe, image = self.host_report()
        step = report["samples"][0]["steps"][1]
        del step["required_final_checksums"][self.css]
        with self.assertRaisesRegex(ValueError, "Worker final SFTP checksum expectations differ"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_host_rejects_incomplete_http_and_final_audit_evidence(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        step["http_requests"] = []
        step["http_responses"] = []
        with self.assertRaisesRegex(ValueError, "HTTP response evidence differs"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        del wrong["samples"][0]["verified_release"]
        with self.assertRaisesRegex(ValueError, "Final release audit summary differs"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        wrong["samples"][0]["verified_release"] = None
        with self.assertRaisesRegex(ValueError, "Final release audit summary differs"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        for field, value in (("checked_public_files", 0), ("manifest_sha256", "0" * 64),
                             ("retained_stylesheets", [self.css])):
            with self.subTest(field=field):
                wrong = copy.deepcopy(report)
                wrong["samples"][0]["verified_release"][field] = value
                with self.assertRaisesRegex(ValueError, "Final release audit summary differs"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def ordered_http_checks(self, expected, *, active_css=None):
        checks = list(expected.elements())
        manifests = [check for check in checks if check[0] == deploy.MANIFEST]
        active_css = active_css if active_css is not None else self.css
        gate = [check for check in checks if (check[0] in ("", "en/", "ru/") and not check[1]) or check[:2] == (active_css, True)]
        affected = [check for check in checks if check not in manifests and check not in gate]
        return [manifests[0], *gate, *affected, manifests[1]]

    def add_http(self, step, expected, *, active_css=None, lengths=None):
        responses = []
        for serial, (path, exact, body, status, digest, content_type) in enumerate(self.ordered_http_checks(expected, active_css=active_css)):
            target = f"/{quote(path, safe='/')}"
            if not exact:
                target += f"?integrity={serial:032x}"
            size = lengths[digest] if digest is not None and lengths is not None else int(digest is not None)
            responses.append({"path": path, "target": target, "exact": exact, "body_included": body,
                              "status": status, "sha256": digest, "bytes": size, "reported_bytes": size,
                              "content_length": size if status == 200 else 333, "started": serial * 3 + 1, "completed": serial * 3 + 3,
                              "observed_started_seconds": 0.25 + serial * 0.002,
                              "observed_completed_seconds": 0.251 + serial * 0.002,
                              "content_type": content_type, "verification_pass": step["verification_pass"] - 1})
        step["http_responses"] = responses
        step["http_requests"] = [{"method": "GET", "target": event["target"], "status": event["status"],
                                  "verification_pass": event["verification_pass"], "content_length": event["content_length"],
                                  "started": event["started"] + 1} for event in responses]

    def test_http_checks_cover_canonical_pages_manifest_delta_and_retained_css(self):
        new_css = stylesheet.versioned_path(deploy.digest(b"new css"))
        removed = f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.pdf"
        added = f"en/{benchmark.ADDED_GUIDE}/{benchmark.ADDED_GUIDE}.en.pdf"
        changed = "en/index.html"
        after = {path: digest for path, digest in self.inventory.items() if path not in {self.css, removed}}
        after.update({new_css: stylesheet.path_digest(new_css), added: deploy.digest(b"added file"), changed: deploy.digest(b"changed catalog")})
        manifest_digest = deploy.digest(deploy.release_manifest(after, self.commit))
        affected = benchmark.affected_checksums(self.inventory, after)
        canonical = benchmark.canonical_checksums(self.inventory, after)
        checks = benchmark.expected_http_checks(affected, canonical, "after", manifest_digest, "publish", False)
        self.assertEqual(sum(checks.values()), 12)
        self.assertEqual(checks[deploy.MANIFEST, False, True, 200, manifest_digest, None], 2)
        self.assertEqual(checks["en/", False, False, 200, after[changed], None], 1)
        self.assertEqual(checks[changed, False, False, 200, after[changed], None], 1)
        self.assertEqual(checks[removed, False, False, 404, None, None], 1)
        self.assertEqual(checks[added, False, False, 200, after[added], None], 1)
        for exact in (False, True):
            self.assertEqual(checks[self.css, exact, False, 200, self.inventory[self.css], "text/css"], 1)
            self.assertEqual(checks[new_css, exact, False, 200, after[new_css], "text/css"], 1)
        self.assertFalse(benchmark.expected_http_checks(affected, canonical, "after", manifest_digest, "publish", True))
        old_manifest = deploy.digest(self.manifest)
        restored = benchmark.expected_http_checks(affected, canonical, "before", old_manifest, "restore", False)
        self.assertEqual(restored[removed, False, False, 200, self.inventory[removed], None], 1)
        self.assertEqual(restored[added, False, False, 404, None, None], 1)
        self.assertEqual(restored[deploy.MANIFEST, False, True, 200, old_manifest, None], 2)

    def test_http_evidence_requires_actual_server_requests_and_correct_public_checks(self):
        root, _ = self.seed()
        expected = benchmark.expected_http_checks(benchmark.affected_checksums(self.inventory, self.inventory),
                   benchmark.canonical_checksums(self.inventory, self.inventory), "after", deploy.digest(self.manifest), "publish", False)
        metrics = benchmark.ObservedMetrics()
        with benchmark.public_server(root) as http:
            http.metrics = metrics
            with metrics.phase("verification"):
                pass
            with metrics.phase("verification"):
                for path, exact, body, _, _, _ in self.ordered_http_checks(expected):
                    integrity.fetch_public(path, exact=exact, include_body=body)
            with metrics.phase("verification"):
                pass
            step = {"verification_pass": metrics.verification_pass, **http.take()}
        benchmark.verify_http_evidence(step, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        wrong["http_requests"].pop()
        with self.assertRaisesRegex(ValueError, "Actual HTTP server requests differ"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        response = next(event for event in wrong["http_responses"] if event["path"] == deploy.MANIFEST)
        wrong["http_responses"].remove(response)
        wrong["http_requests"] = [event for event in wrong["http_requests"] if event["target"] != response["target"]]
        with self.assertRaisesRegex(ValueError, "HTTP response evidence differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        wrong["http_responses"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "HTTP response evidence differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        response = next(event for event in wrong["http_responses"] if event["path"] == deploy.MANIFEST)
        response["body_included"] = False
        with self.assertRaisesRegex(ValueError, "HTTP response evidence differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        response = next(event for event in wrong["http_responses"] if event["exact"])
        response["content_type"] = "text/html"
        with self.assertRaisesRegex(ValueError, "HTTP response evidence differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        wrong["http_responses"][0]["verification_pass"] = 1
        with self.assertRaisesRegex(ValueError, "outside public verification pass"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        response = next(event for event in wrong["http_responses"] if event["exact"])
        response["exact"] = False
        with self.assertRaisesRegex(ValueError, "Invalid observed HTTP request target"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        wrong["http_responses"][0]["bytes"] = 0
        with self.assertRaisesRegex(ValueError, "Actual HTTP response length differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)
        wrong = copy.deepcopy(step)
        wrong["http_requests"][0]["content_length"] += 1
        with self.assertRaisesRegex(ValueError, "Actual HTTP response length differs"):
            benchmark.verify_http_evidence(wrong, expected, active_css=self.css)

    def test_manifest_http_checks_must_bracket_other_requests_and_responses(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        # Both manifest checks and all other responses retain their counts,
        # paths, hashes and valid per-request ordering. Only the bracket fails.
        for first_check in (True, False):
            wrong = copy.deepcopy(report)
            responses = wrong["samples"][0]["steps"][1]["http_responses"]
            earlier, later = responses[:2] if first_check else responses[-2:]
            earlier["completed"], later["started"] = later["started"], earlier["completed"]
            with self.subTest(first_check=first_check), self.assertRaisesRegex(ValueError, "HTTP manifest checks must bracket"):
                launcher.verify_result(wrong, args, identity, recipe, image)
        wrong = copy.deepcopy(report)
        step = wrong["samples"][0]["steps"][1]
        responses = step["http_responses"]
        responses.insert(1, responses.pop())
        requests = {event["target"]: event for event in step["http_requests"]}
        for serial, event in enumerate(responses):
            event["started"], event["completed"] = serial * 3 + 1, serial * 3 + 3
            requests[event["target"]]["started"] = serial * 3 + 2
        with self.assertRaisesRegex(ValueError, "HTTP manifest checks must bracket"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_affected_http_checks_before_the_gate(self):
        report, args, identity, recipe, image = self.host_report("single-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for gate_path in ("en/", self.css):
            for evidence in ("sequence", "interval", "both"):
                with self.subTest(gate_path=gate_path, evidence=evidence):
                    wrong = copy.deepcopy(report)
                    step = wrong["samples"][0]["steps"][1]
                    gate = next(event for event in step["http_responses"] if event["path"] == gate_path and
                                (gate_path != self.css or event["exact"]))
                    affected = next(event for event in step["http_responses"] if event["path"] == "robots.txt")
                    if evidence in ("sequence", "both"):
                        for key in ("started", "completed"):
                            gate[key], affected[key] = affected[key], gate[key]
                        requests = {event["target"]: event for event in step["http_requests"]}
                        first, second = requests[gate["target"]], requests[affected["target"]]
                        first["started"], second["started"] = second["started"], first["started"]
                    if evidence in ("interval", "both"):
                        # The set of native intervals, their matching recorded
                        # intervals, and all aggregate statistics stay identical.
                        for key in ("observed_started_seconds", "observed_completed_seconds"):
                            gate[key], affected[key] = affected[key], gate[key]
                    with self.assertRaisesRegex(ValueError, "canonical-page and exact active stylesheet checks must complete before"):
                        launcher.verify_result(wrong, args, identity, recipe, image)

    def test_http_gate_distinguishes_active_and_retained_stylesheets(self):
        new_css = stylesheet.versioned_path(deploy.digest(b"new css"))
        after = {path: digest for path, digest in self.inventory.items() if path != self.css}
        after.update({new_css: stylesheet.path_digest(new_css), "en/index.html": deploy.digest(b"changed catalog")})
        affected = benchmark.affected_checksums(self.inventory, after)
        canonical = benchmark.canonical_checksums(self.inventory, after)
        for state, command, active, retained in (("after", "publish", new_css, self.css),
                                                 ("before", "restore", self.css, new_css)):
            with self.subTest(state=state):
                manifest = deploy.release_manifest(after if state == "after" else self.inventory, self.commit)
                checks = benchmark.expected_http_checks(affected, canonical, state, deploy.digest(manifest), command, False)
                step = {"verification_pass": 2}
                self.add_http(step, checks, active_css=active)
                benchmark.verify_http_evidence(step, checks, active_css=active)
                for path, exact in ((retained, True), ("en/index.html", False), (active, False)):
                    with self.subTest(affected_path=path, exact=exact):
                        wrong = copy.deepcopy(step)
                        gate = next(event for event in wrong["http_responses"] if event["path"] == active and event["exact"])
                        later = next(event for event in wrong["http_responses"] if event["path"] == path and event["exact"] == exact)
                        for key in ("started", "completed", "observed_started_seconds", "observed_completed_seconds"):
                            gate[key], later[key] = later[key], gate[key]
                        requests = {event["target"]: event for event in wrong["http_requests"]}
                        first, second = requests[gate["target"]], requests[later["target"]]
                        first["started"], second["started"] = second["started"], first["started"]
                        with self.assertRaisesRegex(ValueError, "canonical-page and exact active stylesheet checks must complete before"):
                            benchmark.verify_http_evidence(wrong, checks, active_css=active)

    def test_host_enforces_http_concurrency_in_all_timing_evidence(self):
        report, args, identity, recipe, image = self.host_report("guide-add")
        launcher.verify_result(report, args, identity, recipe, image)

        def simultaneous(step, count, evidence):
            responses = step["http_responses"]
            affected = [event for event in responses if event["path"] not in (deploy.MANIFEST, "", "en/", "ru/") and not event["exact"]]
            self.assertGreaterEqual(len(affected), count)
            selected = affected[:count]
            start = selected[0]["observed_started_seconds"]
            hypothetical = {event["target"]: (event["observed_started_seconds"], event["observed_completed_seconds"]) for event in responses}
            for event in selected:
                duration = event["observed_completed_seconds"] - event["observed_started_seconds"]
                hypothetical[event["target"]] = (start, start + duration)
            if evidence in ("sequence", "both"):
                marks = []
                requests = {event["target"]: event for event in step["http_requests"]}
                for event in responses:
                    first, last = hypothetical[event["target"]]
                    marks.extend(((first, event, "started"), ((first + last) / 2, requests[event["target"]], "started"),
                                  (last, event, "completed")))
                for index, (_, event, key) in enumerate(sorted(marks, key=lambda mark: mark[0]), 1):
                    event[key] = index
            intervals = step["operation_intervals"]["verification"]["https"]["GET"]
            if evidence in ("observed", "both"):
                for event, interval in zip(responses, intervals, strict=True):
                    first, last = hypothetical[event["target"]]
                    shift = first - event["observed_started_seconds"]
                    interval[0] += shift
                    interval[1] += shift
                    event["observed_started_seconds"], event["observed_completed_seconds"] = first, last
            elif evidence == "instrumented":
                last = intervals[responses.index(selected[-1])][1]
                for event in selected:
                    intervals[responses.index(event)][:2] = [start, last]
            metrics = deploy.DeploymentMetrics()
            for first, last, failed in intervals:
                metrics.record_timing("verification", "https", "GET", first, last, failed)
            step["operation_timings"]["verification"]["https"] = metrics.operation_timings()["verification"]["https"]

        valid = copy.deepcopy(report)
        simultaneous(valid["samples"][0]["steps"][1], integrity.PUBLIC_WORKERS, "both")
        launcher.verify_result(valid, args, identity, recipe, image)
        for evidence, message in (("sequence", "HTTP event order"), ("observed", "Observed HTTP intervals"),
                                  ("instrumented", "Instrumented HTTP intervals"), ("both", "HTTP event order")):
            with self.subTest(evidence=evidence):
                wrong = copy.deepcopy(report)
                simultaneous(wrong["samples"][0]["steps"][1], integrity.PUBLIC_WORKERS + 1, evidence)
                with self.assertRaisesRegex(ValueError, f"{message} exceeds the limit of {integrity.PUBLIC_WORKERS} concurrent HTTP requests"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rejects_instrumented_http_intervals_crossing_stage_boundaries(self):
        report, args, identity, recipe, image = self.host_report("single-file")
        launcher.verify_result(report, args, identity, recipe, image)
        for defect, message in (("gate_starts_during_first_manifest", "HTTP manifest checks must bracket"),
                                ("first_manifest_ends_during_gate", "HTTP manifest checks must bracket"),
                                ("affected_starts_during_gate", "canonical-page and exact active stylesheet checks must complete before"),
                                ("gate_ends_during_affected", "canonical-page and exact active stylesheet checks must complete before"),
                                ("last_manifest_starts_during_affected", "HTTP manifest checks must bracket"),
                                ("affected_ends_during_last_manifest", "HTTP manifest checks must bracket")):
            with self.subTest(defect=defect):
                wrong = copy.deepcopy(report)
                step = wrong["samples"][0]["steps"][1]
                responses = step["http_responses"]
                intervals = step["operation_intervals"]["verification"]["https"]["GET"]
                first, last = intervals[0], intervals[-1]
                gate = next(interval for response, interval in zip(responses, intervals, strict=True)
                            if response["path"] == self.css and response["exact"])
                affected = next(interval for response, interval in zip(responses, intervals, strict=True) if response["path"] == "robots.txt")
                if defect == "gate_starts_during_first_manifest":
                    gate[0] = (first[0] + first[1]) / 2
                elif defect == "first_manifest_ends_during_gate":
                    first[1] = (gate[0] + gate[1]) / 2
                elif defect == "affected_starts_during_gate":
                    affected[0] = (gate[0] + gate[1]) / 2
                elif defect == "gate_ends_during_affected":
                    gate[1] = (affected[0] + affected[1]) / 2
                elif defect == "last_manifest_starts_during_affected":
                    last[0] = (affected[0] + affected[1]) / 2
                else:
                    affected[1] = (last[0] + last[1]) / 2
                # Only change the instrumented intervals and recompute their
                # statistics. Event order, native intervals, phase windows,
                # response identities and the eight-worker cap stay valid.
                metrics = deploy.DeploymentMetrics()
                for start, end, failed in intervals:
                    metrics.record_timing("verification", "https", "GET", start, end, failed)
                step["operation_timings"]["verification"]["https"] = metrics.operation_timings()["verification"]["https"]
                with self.assertRaisesRegex(ValueError, f"Instrumented HTTP intervals: {message}"):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_instrumented_http_stages_match_active_and_retained_css_on_publish_and_restore(self):
        new_css = stylesheet.versioned_path(deploy.digest(b"new css"))
        after = {path: digest for path, digest in self.inventory.items() if path != self.css}
        after.update({new_css: stylesheet.path_digest(new_css), "en/index.html": deploy.digest(b"changed catalog")})
        affected = benchmark.affected_checksums(self.inventory, after)
        canonical = benchmark.canonical_checksums(self.inventory, after)
        for state, command, active, retained in (("after", "publish", new_css, self.css),
                                                 ("before", "restore", self.css, new_css)):
            with self.subTest(state=state):
                manifest = deploy.release_manifest(after if state == "after" else self.inventory, self.commit)
                checks = benchmark.expected_http_checks(affected, canonical, state, deploy.digest(manifest), command, False)
                step = self.upload_step(command, self.lock_uploads())
                step["phase_seconds"]["verification"] = 0.1
                self.add_http(step, checks, active_css=active)
                step["operation_timings"] = self.timing_evidence(step)
                benchmark.verify_http_evidence(step, checks, active_css=active)
                benchmark.verify_operation_timings(step, active_css=active)

                # The evidence list need not be in chronological start order.
                # Matching is confined to the corresponding stage.
                shuffled = copy.deepcopy(step)
                shuffled["operation_intervals"]["verification"]["https"]["GET"].reverse()
                benchmark.verify_operation_timings(shuffled, active_css=active)

                intervals = step["operation_intervals"]["verification"]["https"]["GET"]
                gate, retired = (next(interval for response, interval in zip(step["http_responses"], intervals, strict=True)
                                     if response["path"] == path and response["exact"]) for path in (active, retained))
                retired[0] = (gate[0] + gate[1]) / 2
                metrics = deploy.DeploymentMetrics()
                for start, end, failed in intervals:
                    metrics.record_timing("verification", "https", "GET", start, end, failed)
                step["operation_timings"]["verification"]["https"] = metrics.operation_timings()["verification"]["https"]
                with self.assertRaisesRegex(ValueError, "Instrumented HTTP intervals: canonical-page and exact active stylesheet checks must complete before"):
                    benchmark.verify_operation_timings(step, active_css=active)

    def test_host_rejects_event_sequence_contradicting_disjoint_http_intervals(self):
        report, args, identity, recipe, image = self.host_report()
        launcher.verify_result(report, args, identity, recipe, image)
        step = report["samples"][0]["steps"][1]
        first, second = (next(event for event in step["http_responses"] if event["path"] == path) for path in ("en/", "ru/"))
        for key in ("started", "completed"):
            first[key], second[key] = second[key], first[key]
        requests = {event["target"]: event for event in step["http_requests"]}
        one, two = requests[first["target"]], requests[second["target"]]
        one["started"], two["started"] = two["started"], one["started"]
        with self.assertRaisesRegex(ValueError, "HTTP event order contradicts observed timing intervals"):
            launcher.verify_result(report, args, identity, recipe, image)

    def test_http_actual_bytes_are_independent_of_reported_response_size(self):
        root, _ = self.seed()
        expected = benchmark.expected_http_checks(benchmark.affected_checksums(self.inventory, self.inventory),
                   benchmark.canonical_checksums(self.inventory, self.inventory), "after", deploy.digest(self.manifest), "publish", False)
        metrics = benchmark.ObservedMetrics()
        original = integrity.Response

        def incorrect_size(*args, **kwargs):
            response = original(*args, **kwargs)
            return replace(response, size=0)

        with benchmark.public_server(root) as http, patch.object(integrity, "Response", side_effect=incorrect_size):
            http.metrics = metrics
            with metrics.phase("verification"):
                pass
            with metrics.phase("verification"):
                for path, exact, body, _, _, _ in self.ordered_http_checks(expected):
                    integrity.fetch_public(path, exact=exact, include_body=body)
            with metrics.phase("verification"):
                pass
            step = {"verification_pass": metrics.verification_pass, **http.take()}
        self.assertGreater(sum(event["bytes"] for event in step["http_responses"]), 0)
        self.assertEqual(sum(event["reported_bytes"] for event in step["http_responses"]), 0)
        with self.assertRaisesRegex(ValueError, "Reported HTTP response body bytes differ"):
            benchmark.verify_http_evidence(step, expected, active_css=self.css)

    def test_host_rejects_disagreement_in_http_body_byte_evidence(self):
        report, args, identity, recipe, image = self.host_report()
        wrong = copy.deepcopy(report)
        event = wrong["samples"][0]["steps"][1]["http_responses"][0]
        event["reported_bytes"] = 0
        with self.assertRaisesRegex(ValueError, "Reported HTTP response body bytes differ"):
            launcher.verify_result(wrong, args, identity, recipe, image)
        event["bytes"] = 0
        with self.assertRaisesRegex(ValueError, "Actual HTTP response length differs"):
            launcher.verify_result(wrong, args, identity, recipe, image)

    def test_http_success_with_empty_file_has_matching_zero_length(self):
        root, _ = self.seed()
        (root / "robots.txt").write_bytes(b"")
        after = {**self.inventory, "robots.txt": deploy.digest(b"")}
        manifest = deploy.release_manifest(after, self.commit)
        (root / deploy.MANIFEST).write_bytes(manifest)
        expected = benchmark.expected_http_checks(benchmark.affected_checksums(self.inventory, after),
                   benchmark.canonical_checksums(self.inventory, after), "after", deploy.digest(manifest), "publish", False)
        metrics = benchmark.ObservedMetrics()
        with benchmark.public_server(root) as http:
            http.metrics = metrics
            with metrics.phase("verification"):
                pass
            with metrics.phase("verification"):
                for path, exact, body, _, _, _ in self.ordered_http_checks(expected):
                    integrity.fetch_public(path, exact=exact, include_body=body)
            with metrics.phase("verification"):
                pass
            step = {"verification_pass": metrics.verification_pass, **http.take()}
        event = next(event for event in step["http_responses"] if event["path"] == "robots.txt")
        self.assertEqual((event["status"], event["bytes"], event["reported_bytes"], event["content_length"]), (200, 0, 0, 0))
        benchmark.verify_http_evidence(step, expected, active_css=self.css)

    def test_http_request_outside_measured_operation_is_rejected(self):
        root, _ = self.seed()
        with self.assertRaisesRegex(ValueError, "HTTP requests outside measured operation"):
            with benchmark.public_server(root):
                integrity.fetch_public("")

    def lock_uploads(self):
        return [(deploy.OPERATION_LOCK, deploy.json_bytes({"id": "1" * 32, "run_id": None, "run_attempt": None}), "control")]

    def release_uploads(self, manifest, marker, content=()):
        stage = ".world-illustrated-stage-" + "2" * 32
        uploads = [(f"{stage}/{index}", data, "content") for index, data in enumerate(content)]
        return uploads + [(f"{stage}/{len(content)}", manifest, "control"), (f"{stage}/pending", marker, "control"),
                          (f"{stage}/probe", b"", "control"), (f"{stage}/replacement", b"", "control")]

    def upload_step(self, command, uploads):
        return {"command": command, "interrupted": False, "observed_uploads": uploads,
                "opened": sorted({name for name, _, _ in uploads}), "observed_downloads": [], "wire_downloads": [], "wire_read_bytes": 0,
                "http_requests": [], "http_responses": [],
                "verification_pass": 0 if command == "prepare" else 2, "missing_paths": [],
                "wire_write_bytes": sum(len(data) for _, data, _ in uploads), "active_seconds": 0.5,
                "files": {"added": 0, "changed": 0, "removed": 0, "unchanged": len(self.inventory)},
                "phase_seconds": {"preparation_backup": 0.2}, "sftp_operations": {"write": len(uploads)},
                "observed_client_operations": {"write": len(uploads)}, "wire_requests": {"control:write": len(uploads)},
                "sftp_bytes": {**{f"{scope}_uploaded": sum(len(data) for _, data, category in uploads if category == scope)
                                  for scope in ("content", "control")}, "content_downloaded": 0, "control_downloaded": 0}}

    def add_downloads(self, step, downloads, *, final=(), earlier=()):
        events = [(path, data, scope, 0) for path, data, scope in downloads]
        events.extend((path, data, scope, 1) for path, data, scope in earlier)
        events.extend((path, data, scope, step["verification_pass"]) for path, data, scope in final)
        step["observed_downloads"] = events
        step["opened"] = sorted(set(step["opened"]) | {name for name, _, _, _ in events})
        counts = {}
        for path, data, scope, verification_pass in events:
            counts[path, scope, verification_pass] = counts.get((path, scope, verification_pass), 0) + len(data)
        step["wire_downloads"] = [{"path": path, "scope": scope, "verification_pass": verification_pass, "bytes": size}
                                  for (path, scope, verification_pass), size in counts.items()]
        step["wire_read_bytes"] = sum(counts.values())
        for scope in ("content", "control"):
            step["sftp_bytes"][f"{scope}_downloaded"] = sum(size for (_, category, _), size in counts.items() if category == scope)

    def test_direct_unchanged_download_and_open_are_rejected(self):
        unchanged = f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.pdf"
        marker = b"verified transaction marker"
        uploads = self.lock_uploads() + self.release_uploads(self.manifest, marker)
        for scope in ("metadata", "control", "content"):
            step = self.upload_step("publish", uploads)
            self.add_downloads(step, [(unchanged, (self.site / unchanged).read_bytes(), scope)])
            benchmark.verify_uploads(step, self.inventory, self.inventory, manifest=self.manifest, marker=marker)
            with self.assertRaisesRegex(ValueError, "Unexpected SFTP download path"):
                benchmark.verify_downloads(step, self.inventory, self.inventory, [self.manifest], marker=marker)
        step = self.upload_step("publish", uploads)
        step["opened"].append(unchanged)
        benchmark.verify_uploads(step, self.inventory, self.inventory, manifest=self.manifest, marker=marker)
        with self.assertRaisesRegex(ValueError, "Unexpected opened SFTP file path"):
            benchmark.verify_downloads(step, self.inventory, self.inventory, [self.manifest], marker=marker)

    def test_downloads_are_reconciled_by_path_payload_scope_and_wire_bytes(self):
        marker = b"verified transaction marker"
        payload = b"changed robots file"
        after = {**self.inventory, "robots.txt": deploy.digest(payload)}
        manifest = deploy.release_manifest(after, self.commit)
        uploads = self.lock_uploads() + self.release_uploads(manifest, marker, [payload])
        stage_file = next(path for path, _, scope in uploads if scope == "content")
        reads = uploads + [("robots.txt", (self.site / "robots.txt").read_bytes(), "content"),
                 (deploy.MANIFEST, self.manifest, "control"),
                 (deploy.PENDING, marker, "control"), (self.css, (self.site / self.css).read_bytes(), "content")]
        final = [("robots.txt", payload, "content"), (deploy.MANIFEST, manifest, "control"),
                 (self.css, (self.site / self.css).read_bytes(), "content")]

        def verify(downloads, mutate=None):
            step = self.upload_step("publish", uploads)
            self.add_downloads(step, downloads, final=final)
            benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)
            if mutate:
                mutate(step)
            benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker)
            return step

        valid = verify(reads)
        self.assertEqual(len(valid["verified_downloads"]), len(reads) + len(final))
        wrong_scope = [(path, data, "metadata" if path == stage_file else scope) for path, data, scope in reads]
        with self.assertRaisesRegex(ValueError, "Download classified differently"):
            verify(wrong_scope)
        wrong_data = [(path, b"corrupt" if path == stage_file else data, scope) for path, data, scope in reads]
        with self.assertRaisesRegex(ValueError, "Unexpected SFTP download payload"):
            verify(wrong_data)
        with self.assertRaisesRegex(ValueError, "Actual SFTP DATA responses differ"):
            verify(reads, lambda step: step["wire_downloads"][0].update(path="different-file"))
        with self.assertRaisesRegex(ValueError, "Actual SFTP DATA responses differ"):
            verify(reads, lambda step: step["wire_downloads"][0].update(verification_pass=1))
        with self.assertRaisesRegex(ValueError, "Actual SFTP DATA responses differ"):
            verify(reads, lambda step: step.update(wire_read_bytes=step["wire_read_bytes"] + 1))
        with self.assertRaisesRegex(ValueError, "Reported SFTP download bytes differ"):
            verify(reads, lambda step: step["sftp_bytes"].update(content_downloaded=0))
        with self.assertRaisesRegex(ValueError, "Unclassified SFTP file-handle operation"):
            verify(reads, lambda step: step["wire_requests"].update({"metadata:read": 1}))

    def test_every_staged_upload_requires_a_matching_read_back(self):
        marker = b"verified transaction marker"
        payload = b"changed robots file"
        after = {**self.inventory, "robots.txt": deploy.digest(payload)}
        manifest = deploy.release_manifest(after, self.commit)
        registry = deploy.json_bytes({self.css: "2026-12-27T00:00:00+00:00"})
        retention = (".world-illustrated-stage-" + "3" * 32 + "/retention", registry, "control")
        uploads = self.lock_uploads() + self.release_uploads(manifest, marker, [payload]) + [retention]
        for missing, _, _ in uploads:
            with self.subTest(path=missing):
                step = self.upload_step("publish", uploads)
                self.add_downloads(step, [event for event in uploads if event[0] != missing])
                benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker, retention=registry)
                with self.assertRaisesRegex(ValueError, "Missing verified staging read-back"):
                    benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker, retention=registry)

    def test_final_checksum_must_be_read_from_live_path_in_last_verification_pass(self):
        marker = b"verified transaction marker"
        previous = (self.site / "robots.txt").read_bytes()
        payload = b"changed robots file"
        changed = {**self.inventory, "robots.txt": deploy.digest(payload)}
        changed_manifest = deploy.release_manifest(changed, self.commit)
        css = (self.site / self.css).read_bytes()
        for command, before, after, manifests, target in (
                ("publish", self.inventory, changed, [self.manifest, changed_manifest], payload),
                ("restore", changed, self.inventory, [changed_manifest, self.manifest], previous)):
            uploads = self.lock_uploads() + self.release_uploads(manifests[-1], marker, [target])
            final_reads = [("robots.txt", target, "content"), (self.css, css, "content"),
                           (deploy.MANIFEST, manifests[-1], "control")]
            for path, _, _ in final_reads:
                with self.subTest(command=command, path=path):
                    step = self.upload_step(command, uploads)
                    self.add_downloads(step, uploads, earlier=final_reads, final=[event for event in final_reads if event[0] != path])
                    benchmark.verify_uploads(step, before, after, manifest=manifests[-1], marker=marker)
                    with self.assertRaisesRegex(ValueError, "Missing final SFTP checksum verification"):
                        benchmark.verify_downloads(step, before, after, manifests, marker=marker)
            step = self.upload_step(command, uploads)
            self.add_downloads(step, uploads, earlier=final_reads, final=final_reads)
            benchmark.verify_uploads(step, before, after, manifest=manifests[-1], marker=marker)
            benchmark.verify_downloads(step, before, after, manifests, marker=marker)

    def test_deleted_path_requires_absence_in_final_verification_pass(self):
        marker = b"verified transaction marker"
        path = f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.pdf"
        after = {name: digest for name, digest in self.inventory.items() if name != path}
        manifest = deploy.release_manifest(after, self.commit)
        uploads = self.lock_uploads() + self.release_uploads(manifest, marker)
        reads = [(self.css, (self.site / self.css).read_bytes(), "content"), (deploy.MANIFEST, manifest, "control")]
        for verification_pass in (1, 2):
            step = self.upload_step("publish", uploads)
            self.add_downloads(step, uploads, final=reads)
            step["missing_paths"] = [{"path": str(Path(path).parent), "verification_pass": verification_pass}]
            benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)
            if verification_pass == 1:
                with self.assertRaisesRegex(ValueError, "Missing final SFTP absence verification"):
                    benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker)
            else:
                benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker)

    def test_retired_stylesheet_requires_checksum_in_final_verification_pass(self):
        marker = b"verified transaction marker"
        old_css = (self.site / self.css).read_bytes()
        new_css = b"body { color: red; }"
        new_path = stylesheet.versioned_path(deploy.digest(new_css))
        after = {path: digest for path, digest in self.inventory.items() if path != self.css}
        after[new_path] = deploy.digest(new_css)
        manifest = deploy.release_manifest(after, self.commit)
        uploads = self.lock_uploads() + self.release_uploads(manifest, marker, [new_css])
        reads = [(new_path, new_css, "content"), (deploy.MANIFEST, manifest, "control")]
        step = self.upload_step("publish", uploads)
        self.add_downloads(step, uploads, earlier=[(self.css, old_css, "content")], final=reads)
        benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)
        with self.assertRaisesRegex(ValueError, "Missing final SFTP checksum verification"):
            benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker)
        step = self.upload_step("publish", uploads)
        self.add_downloads(step, uploads, final=reads + [(self.css, old_css, "content")])
        benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)
        benchmark.verify_downloads(step, self.inventory, after, [self.manifest, manifest], marker=marker)

    def test_independent_client_operation_observer_counts_outer_calls_and_failures(self):
        class Client:
            def listdir(self, path):
                return self.listdir_attr(path)

            def listdir_attr(self, path):
                return [path]

            def lstat(self, path):
                raise FileNotFoundError(path)

        client = Client()
        observer = benchmark.ClientOperations(benchmark.ObservedMetrics())
        observer.instrument(client, ("listdir", "listdir_attr", "lstat"))
        self.assertEqual(client.listdir("site"), ["site"])
        self.assertEqual(client.listdir_attr("site"), ["site"])
        with self.assertRaises(FileNotFoundError):
            client.lstat("missing")
        self.assertFalse(observer.active)
        self.assertEqual(observer.counts, {"listdir": 1, "listdir_attr": 1, "lstat": 1})
        self.assertEqual(observer.counts_by_phase["other"], observer.counts)
        self.assertTrue(all(value > 0 for value in observer.seconds_by_phase["other"].values()))
        self.assertEqual(len(observer.intervals_by_phase["other"]["lstat"]), 1)
        self.assertTrue(observer.intervals_by_phase["other"]["lstat"][0][2])

    def test_native_observer_retains_empty_and_nonempty_reads_before_verification(self):
        class File:
            def read(self, data):
                return data

        handle = File()
        observer = benchmark.ClientOperations(benchmark.ObservedMetrics())
        observer.scope = lambda: "content"
        observer.instrument(handle, ("read",), path="file")
        for data in (b"", b"verified bytes"):
            self.assertEqual(handle.read(data), data)
            call = observer.wire_calls[-1]
            self.assertEqual((call["operation"], call["path"], call["verification_pass"], call["read_payload"]),
                             ("read", "file", 0, data))
            self.assertFalse(call["interval"][2])

    def test_publication_and_recovery_aggregates_are_reconciled(self):
        prepared = self.upload_step("prepare", self.lock_uploads())
        published = self.upload_step("publish", self.lock_uploads() + self.release_uploads(self.manifest, b"marker"))
        published["interrupted"] = True
        restored = self.upload_step("restore", self.lock_uploads() + self.release_uploads(self.manifest, b"marker"))
        publication = benchmark.combine([prepared, published])
        publication["script_seconds"] = publication["active_seconds"]
        publication["active_seconds"] += 0.1
        sample = {"scenario": "interrupted", "steps": [prepared, published, restored],
                  "expected_delta": {"added": [], "changed": [], "removed": []},
                  "public_files_before": len(self.inventory), "public_files_after": len(self.inventory),
                  "publication": publication, "rollback": benchmark.combine([restored]),
                  "local_artifact_handoff": {"seconds": 0.1}}
        benchmark.verify_sample_metrics(sample)
        for step in (prepared, published, restored):
            with self.subTest(command=step["command"]):
                step["observed_client_operations"]["lstat"] = 1
                with self.assertRaisesRegex(ValueError, "Reported SFTP client operations differ"):
                    benchmark.verify_sample_metrics(sample)
                del step["observed_client_operations"]["lstat"]
        for field in ("sftp_operations", "wire_requests", "sftp_bytes", "phase_seconds", "active_seconds"):
            wrong = {**publication, field: published[field]}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Publication.*differs from measured steps"):
                benchmark.verify_sample_metrics({**sample, "publication": wrong})
        with self.assertRaisesRegex(ValueError, "Publication script duration differs"):
            benchmark.verify_sample_metrics({**sample, "publication": {**publication, "script_seconds": 0.5}})
        with self.assertRaisesRegex(ValueError, "Missing or unexpected recovery aggregate"):
            benchmark.verify_sample_metrics({key: value for key, value in sample.items() if key != "rollback"})
        with self.assertRaisesRegex(ValueError, "Recovery active duration differs"):
            benchmark.verify_sample_metrics({**sample, "rollback": {**sample["rollback"], "active_seconds": 0.1}})

    def test_unclassified_unchanged_upload_is_rejected(self):
        marker = b"verified transaction marker"
        uploads = self.lock_uploads() + self.release_uploads(self.manifest, marker)
        valid = self.upload_step("publish", uploads)
        benchmark.verify_uploads(valid, self.inventory, self.inventory, manifest=self.manifest, marker=marker)
        self.assertEqual(valid["staged_content"], {})
        unchanged = (self.site / f"en/{benchmark.GUIDE}/{benchmark.GUIDE}.en.pdf").read_bytes()
        stage = ".world-illustrated-stage-" + "2" * 32
        for name in ("unneeded-unchanged-guide", "1"):
            step = self.upload_step("publish", uploads + [(f"{stage}/{name}", unchanged, "control")])
            with self.assertRaisesRegex(ValueError, "Unexpected staging upload path|Unexpected numbered staging files"):
                benchmark.verify_uploads(step, self.inventory, self.inventory, manifest=self.manifest, marker=marker)
        step = self.upload_step("prepare", self.lock_uploads() + [(f"{stage}/0", unchanged, "control")])
        with self.assertRaisesRegex(ValueError, "Unexpected staging directory inventory"):
            benchmark.verify_uploads(step, self.inventory, self.inventory)

    def test_staged_control_payloads_and_classification_are_verified(self):
        payload = b"changed robots file"
        after = {**self.inventory, "robots.txt": deploy.digest(payload)}
        manifest = deploy.release_manifest(after, self.commit)
        marker = b"verified transaction marker"
        uploads = self.lock_uploads() + self.release_uploads(manifest, marker, [payload])
        step = self.upload_step("publish", uploads)
        benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)
        self.assertEqual(step["staged_content"], {deploy.digest(payload): 1})
        for wrong_role in ("probe", "replacement", "pending", "0"):
            wrong = [(name, b"unrelated payload" if name.endswith(f"/{wrong_role}") else data, scope) for name, data, scope in uploads]
            with self.assertRaisesRegex(ValueError, "Unexpected staged control payload|Staged content does not match the delta"):
                benchmark.verify_uploads(self.upload_step("publish", wrong), self.inventory, after, manifest=manifest, marker=marker)
        wrong = [(name, data, "control") for name, data, _ in uploads]
        with self.assertRaisesRegex(ValueError, "Upload classified differently"):
            benchmark.verify_uploads(self.upload_step("publish", wrong), self.inventory, after, manifest=manifest, marker=marker)
        step = self.upload_step("publish", uploads)
        step["wire_write_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "Actual SFTP writes differ"):
            benchmark.verify_uploads(step, self.inventory, after, manifest=manifest, marker=marker)

    def test_stylesheet_retention_upload_must_match_verified_registry(self):
        marker = b"verified transaction marker"
        registry = deploy.json_bytes({self.css: "2026-01-01T00:00:00+00:00"})
        uploads = self.lock_uploads() + self.release_uploads(self.manifest, marker)
        retention = (".world-illustrated-stage-" + "3" * 32 + "/retention", registry, "control")
        benchmark.verify_uploads(self.upload_step("publish", uploads + [retention]), self.inventory, self.inventory,
                                 manifest=self.manifest, marker=marker, retention=registry)
        wrong = (retention[0], b"{}", retention[2])
        with self.assertRaisesRegex(ValueError, "Unexpected staged control payload"):
            benchmark.verify_uploads(self.upload_step("publish", uploads + [wrong]), self.inventory, self.inventory,
                                     manifest=self.manifest, marker=marker, retention=registry)

    def test_output_session_rejects_concurrent_owner_and_hardlink_alias(self):
        args = self.artifact_args()
        args.output = self.root / "results.json"
        with benchmark.output_session(args):
            with self.assertRaisesRegex(ValueError, "Another benchmark owns"):
                with benchmark.output_session(args):
                    self.fail("Concurrent benchmark acquired result ownership")
        log = args.output.with_name(args.output.name + ".log")
        saved = args.artifact_metadata.read_bytes()
        os.link(args.artifact_metadata, log)
        with self.assertRaisesRegex(ValueError, "unalias"):
            with benchmark.output_session(args):
                self.fail("Aliased input accepted as output")
        self.assertEqual(args.artifact_metadata.read_bytes(), saved)

    def test_verified_source_rejects_inconsistent_run_metadata(self):
        args = self.artifact_args()
        run = json.loads(args.run_metadata.read_bytes())
        for key, value in (("repository", {"id": 1, "full_name": "other/repo"}),
                           ("path", ".github/workflows/unrelated.yml")):
            args.run_metadata.write_bytes(deploy.json_bytes({**run, key: value}))
            with self.assertRaisesRegex(ValueError, "successful source CI run"):
                benchmark.verified_source(args, self.root / "extracted")

    def test_source_metadata_hash_is_of_verified_snapshot(self):
        args = self.artifact_args()
        digest = benchmark.checksum(args.artifact_metadata)
        original = benchmark.checksum_inventory

        def mutate_after_read(site):
            inventory = original(site)
            args.artifact_metadata.write_text("{}")
            return inventory

        with patch.object(benchmark, "checksum_inventory", side_effect=mutate_after_read):
            _, _, provenance = benchmark.verified_source(args, self.root / "extracted")
        self.assertEqual(provenance["artifact_metadata_sha256"], digest)
        self.assertNotEqual(provenance["artifact_metadata_sha256"], benchmark.checksum(args.artifact_metadata))

    def test_host_runtime_must_match_inspected_image_and_isolation(self):
        image_id = "sha256:" + "1" * 64
        base = "base@sha256:" + "2" * 64
        image = {"Id": image_id, "Architecture": "amd64", "Config": {"Env": [f"BENCHMARK_BUILD_ENV_IMAGE={base}"]}}
        container = {"Id": "container", "Image": image_id, "Config": {"Image": image_id},
                     "HostConfig": {"NetworkMode": "none", "CapAdd": ["CAP_NET_ADMIN"]},
                     "Mounts": [{"Type": "bind", "Source": str(self.root), "Destination": "/work", "RW": False}]}
        self.assertEqual(launcher.verify_runtime(image, container, image_id, base, "wan-6ms", self.root)["image_id"], image_id)
        with self.assertRaisesRegex(ValueError, "container identity"):
            launcher.verify_runtime(image, {**container, "Image": "sha256:" + "0" * 64}, image_id, base, "wan-6ms", self.root)
        with self.assertRaisesRegex(ValueError, "image identity"):
            launcher.verify_runtime(image, container, "sha256:" + "0" * 64, base, "wan-6ms", self.root)
        with self.assertRaisesRegex(ValueError, "read-only code snapshot"):
            launcher.verify_runtime(image, {**container, "Mounts": [{**container["Mounts"][0], "RW": True}]}, image_id, base, "wan-6ms", self.root)
        with self.assertRaisesRegex(ValueError, "read-only code snapshot"):
            launcher.verify_runtime(image, container, image_id, base, "wan-6ms", self.site)

    def test_source_snapshot_excludes_stale_bytecode_and_live_edits(self):
        checkout = self.root / "checkout"
        snapshot = self.root / "snapshot"
        launcher.copy_source_snapshot(launcher.REPOSITORY, checkout)
        path = checkout / "scripts/benchmark_deployment.py"
        original = path.read_bytes()
        altered = original.replace(b'"repeat": 120', b'"repeat": 121', 1)
        self.assertNotEqual(altered, original)
        path.write_bytes(altered)
        stamp = path.stat()
        cache = Path(py_compile.compile(str(path), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP))
        path.write_bytes(original)
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        launcher.copy_source_snapshot(checkout, snapshot)
        self.assertTrue(cache.exists())
        self.assertEqual({p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()},
                         set(launcher.SNAPSHOT_FILES))
        path.write_bytes(altered)
        run = subprocess.run([sys.executable, "-I", "-B", "-X", f"pycache_prefix={self.root / 'fresh-cache'}", "-c",
                              "import sys; sys.path.insert(0, sys.argv[1]); from scripts import benchmark_deployment as b; "
                              "print(b.TARGET_SECONDS['repeat'], b.source_only_python())", str(snapshot)],
                             check=True, capture_output=True, text=True)
        self.assertEqual(run.stdout.strip(), "120 True")
        self.assertEqual((snapshot / "scripts/benchmark_deployment.py").read_bytes(), original)

    def test_launcher_rejects_worker_claim_of_verified_completion(self):
        args = benchmark.parse_args(["--artifact", "site.zip", "--artifact-metadata", "artifact.json",
                                     "--run-metadata", "run.json", "--commit", self.commit, "--output", "results.json"])
        report = benchmark.initial_report(args)
        with self.assertRaisesRegex(ValueError, "Unexpected completion claim"):
            launcher.merge_worker(report, {**report, "complete": True}, {"image_id": "invalid"})

    def test_failed_launcher_invalidates_previous_complete_result(self):
        output = self.root / "results.json"
        output.write_bytes(deploy.json_bytes({"complete": True, "samples": ["old"]}))
        args = self.artifact_args()
        argv = ["benchmark", "--artifact", str(args.artifact), "--artifact-metadata", str(args.artifact_metadata),
                "--run-metadata", str(args.run_metadata), "--commit", args.commit, "--output", str(output)]
        with patch.object(sys, "argv", argv), patch.object(launcher, "launch", side_effect=ValueError("Docker startup failure")):
            with self.assertRaisesRegex(ValueError, "Docker startup failure"):
                launcher.main()
        result = json.loads(output.read_bytes())
        self.assertFalse(result["complete"])
        self.assertEqual(result["samples"], [])
        self.assertIn("Docker startup failure", result["error"])

    def test_snapshot_copy_failure_invalidates_previous_complete_result(self):
        checkout = self.root / "checkout"
        launcher.copy_source_snapshot(launcher.REPOSITORY, checkout)
        (checkout / "scripts/stylesheet.py").unlink()
        output = self.root / "results.json"
        previous = {"benchmark_run_id": "old", "complete": True, "samples": ["old"]}
        output.write_bytes(deploy.json_bytes(previous))
        args = self.artifact_args()
        command = [sys.executable, "-B", str(checkout / "scripts/run_deployment_benchmark.py"),
                   "--artifact", str(args.artifact), "--artifact-metadata", str(args.artifact_metadata),
                   "--run-metadata", str(args.run_metadata), "--commit", args.commit, "--output", str(output)]
        failed = subprocess.run(command, cwd=checkout, capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        report = json.loads(output.read_bytes())
        self.assertNotEqual(report["benchmark_run_id"], previous["benchmark_run_id"])
        self.assertFalse(report["complete"])
        self.assertEqual(report["samples"], [])
        self.assertIn("stylesheet.py", report["error"])
        self.assertIn("finished_at", report)

    def test_snapshot_startup_holds_one_lock_and_keeps_run_identity(self):
        checkout = self.root / "checkout"
        launcher.copy_source_snapshot(launcher.REPOSITORY, checkout)
        args = self.artifact_args()
        args.output = self.root / "results.json"
        original = {"benchmark_run_id": "active", "complete": False, "samples": ["active"]}
        args.output.write_bytes(deploy.json_bytes(original))
        argv = ["--artifact", str(args.artifact), "--artifact-metadata", str(args.artifact_metadata),
                "--run-metadata", str(args.run_metadata), "--commit", args.commit, "--output", str(args.output)]
        command = [sys.executable, "-B", str(checkout / "scripts/run_deployment_benchmark.py"), *argv]
        with benchmark.output_session(args):
            failed = subprocess.run(command, cwd=checkout, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("Another benchmark owns", failed.stderr)
            self.assertEqual(json.loads(args.output.read_bytes()), original)
            self.assertFalse((checkout / "build").exists())
        # A failure inside the snapshot child proves it inherited the parent's
        # lock rather than creating a second report or trying to reacquire it.
        with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as child_stderr:
            run_child = partial(subprocess.run, stderr=child_stderr)
            with patch.object(launcher, "REPOSITORY", checkout), \
                    patch.object(launcher, "initial_report", wraps=launcher.initial_report) as initial, \
                    patch.object(launcher.subprocess, "run", side_effect=run_child) as child:
                result = launcher.run_snapshot([*argv, "--commit", "invalid"])
            child_stderr.seek(0)
            self.assertIn("Invalid source SHA", child_stderr.read())
        child.assert_called_once()
        self.assertNotEqual(result, 0)
        initial.assert_called_once()
        report = json.loads(args.output.read_bytes())
        self.assertNotEqual(report["benchmark_run_id"], "active")
        self.assertFalse(report["complete"])
        self.assertEqual(report["requested_commit"], "invalid")
        self.assertIn("Invalid source SHA", report["error"])
        self.assertIn("launcher_source_only_python", report)
