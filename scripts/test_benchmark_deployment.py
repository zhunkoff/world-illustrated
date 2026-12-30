"""Regression tests for the deployment benchmark's correctness and provenance."""

import argparse
import copy
from dataclasses import replace
from functools import partial
import json
import os
from pathlib import Path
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
        self.slugs = [benchmark.GUIDE, benchmark.LARGE_GUIDE] + [f"guide-{i:02}" for i in range(13)]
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

    def host_report(self, scenario="repeat"):
        args = benchmark.parse_args(["--artifact", "site.zip", "--artifact-metadata", "artifact.json",
                                     "--run-metadata", "run.json", "--commit", self.commit, "--output", "results.json",
                                     "--profile", "wan-6ms", "--sizes", "15", "--scenarios", scenario, "--repeats", "1"])
        queue = self.netem_queue()
        profile = {**self.netem_profile(queue), "qdisc_after": [queue]}
        identity = launcher.code_identity()
        recipe = benchmark.checksum(launcher.REPOSITORY / "scripts/benchmark.Dockerfile")
        image = (launcher.REPOSITORY / "build-env/image.lock").read_text().strip()
        marker = b"verified transaction marker"
        updates = {}
        if scenario == "single-file":
            updates = {"robots.txt": b"updated robots"}
        elif scenario == "guide-add":
            updates = {path: f"updated {path}".encode() for path in sorted(benchmark.CATALOG_DELTA | benchmark.guide_files(benchmark.ADDED_GUIDE))}
        after = {**self.inventory, **{path: deploy.digest(data) for path, data in updates.items()}}
        manifest = deploy.release_manifest(after, self.commit)
        groups = deploy.classify_paths(self.inventory, after)
        delta = {name: groups[name] for name in ("added", "changed", "removed")}
        prepared = self.upload_step("prepare", self.lock_uploads())
        published = self.upload_step("publish", self.lock_uploads() + self.release_uploads(manifest, marker, updates.values()))
        for step in (prepared, published):
            step["files"] = {name: len(paths) for name, paths in groups.items()}
        self.add_downloads(prepared, prepared["observed_uploads"])
        self.add_downloads(published, published["observed_uploads"], final=[(deploy.MANIFEST, manifest, "control"),
                           (self.css, (self.site / self.css).read_bytes(), "content"),
                           *((path, data, "content") for path, data in updates.items())])
        benchmark.verify_uploads(prepared, self.inventory, self.inventory)
        benchmark.verify_uploads(published, self.inventory, after, manifest=manifest, marker=marker)
        benchmark.verify_downloads(prepared, self.inventory, after, [self.manifest])
        benchmark.verify_downloads(published, self.inventory, after, [self.manifest, manifest], marker=marker)
        published["phase_seconds"]["verification"] = 0.1
        publication = benchmark.combine([prepared, published])
        publication["script_seconds"] = publication["active_seconds"]
        publication["active_seconds"] += 0.1
        sample = {"materials": 15, "scenario": scenario, "repeat": 1, "verified": True,
                  "network_qdisc_before": [queue], "network_qdisc_after": [queue], "expected_content_uploaded": sum(map(len, updates.values())),
                  "steps": [prepared, published], "expected_delta": delta,
                  "manifest_before_sha256": deploy.digest(self.manifest), "manifest_after_sha256": deploy.digest(manifest),
                  "transaction_marker_sha256": deploy.digest(marker), "active_stylesheets": [self.css],
                  "affected_checksums": benchmark.affected_checksums(self.inventory, after),
                  "canonical_checksums": benchmark.canonical_checksums(self.inventory, after),
                  "public_files_before": len(self.inventory), "public_files_after": len(after),
                  "local_artifact_handoff": {"seconds": 0.1}, "publication": publication,
                  "verified_release": {"checked_public_files": len(after), "retained_stylesheets": [],
                                       "manifest_sha256": deploy.digest(manifest)}}
        expected_http = benchmark.expected_http_checks(sample["affected_checksums"], sample["canonical_checksums"],
                                                       "after", sample["manifest_after_sha256"], "publish", False)
        self.add_http(published, expected_http)
        for step in (prepared, published):
            step["operation_timings"] = self.timing_evidence(step)
        report = {**benchmark.initial_report(args), "worker_complete": True, "source_commit": self.commit,
                  "launcher_sha256": identity["run_deployment_benchmark.py"],
                  "environment": {"code_sha256": identity, "dockerfile_sha256": recipe, "build_image": image, "source_only_python": True},
                  "expected_matrix": [[15, scenario, 1]], "samples": [sample], "network_profile": profile,
                  "scalability": benchmark.verify_scalability([sample])}
        return report, args, identity, recipe, image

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
            step["phase_intervals"].append(["verification", 0.25, 0.35])
            step["operation_intervals"]["verification"] = {"https": {"GET": [
                # The synthetic serial requests share exact boundary values.
                [response["observed_started_seconds"], 0.25 + (index + 1) * 0.002, False]
                for index, response in enumerate(step["http_responses"])]}}
        return evidence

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
                    stats = step["operation_timings"]["preparation_backup"]["sftp"]["operations"]["write"]
                    self.assertGreaterEqual(stats["count"], 4)
                    # Ordered quantiles and min/max sum bounds alone allow
                    # these impossible median and p95 values.
                    stats.update(min_seconds=0.001, median_seconds=0.003, p95_seconds=0.003, max_seconds=0.003)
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
                    for key in ("operation_timings", "operation_intervals"):
                        step[key]["other"]["sftp"] = step[key].pop("preparation_backup")["sftp"]
                    for key in ("observed_client_operations_by_phase", "observed_client_seconds_by_phase", "observed_client_intervals_by_phase"):
                        step[key]["other"] = step[key].pop("preparation_backup")
                    for group in (step["operation_intervals"]["other"]["sftp"], step["observed_client_intervals_by_phase"]["other"]):
                        for events in group.values():
                            for event in events:
                                event[0] -= 0.055
                                event[1] -= 0.055
                else:
                    step["phase_intervals"][0][2] -= 0.025
                with self.assertRaisesRegex(ValueError, "statistics differ|observed response|subsystem intervals overlap|phase intervals differ|outside its measured phase"):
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
            span, = (span for span in step["phase_intervals"] if span[0] == name)
            span[1] += seconds
            span[2] += seconds
            for events in step["operation_intervals"][name].values():
                for intervals in events.values():
                    shift(intervals, seconds)
            for intervals in step["observed_client_intervals_by_phase"].get(name, {}).values():
                shift(intervals, seconds)
            if name == "verification":
                for response in step["http_responses"]:
                    response["observed_started_seconds"] += seconds
                    response["observed_completed_seconds"] += seconds

        for defect, message in (("session_before_connect", "SSH connection must succeed before"),
                                ("failed_ssh", "SSH connection must succeed before"),
                                ("ssh_after_all", "SFTP session must be open before"),
                                ("http_before_ssh", "SFTP session must be open before"),
                                ("http_before_staging", "SFTP operations must precede public HTTPS")):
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
                    shift_ssh(step, "connect", 0.4)
                    shift_ssh(step, "open_sftp", 0.4)
                elif defect == "http_before_ssh":
                    shift_phase(step, "verification", -0.245)
                    shift_ssh(step, "connect", 0.105)
                    shift_ssh(step, "open_sftp", 0.105)
                    shift_phase(step, "preparation_backup", 0.1)
                else:
                    shift_phase(step, "verification", -0.22)
                    shift_phase(step, "preparation_backup", 0.10)
                with self.assertRaisesRegex(ValueError, message):
                    launcher.verify_result(wrong, args, identity, recipe, image)

    def test_host_rechecks_requested_profile_and_each_sample_queue(self):
        report, args, identity, recipe, image = self.host_report()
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
        report, args, identity, recipe, image = self.host_report()
        args.sizes = [15, 100]
        larger = copy.deepcopy(report["samples"][0])
        larger["materials"] = 100
        larger["public_files_before"] += 85 * 8
        larger["public_files_after"] += 85 * 8
        larger["verified_release"]["checked_public_files"] += 85 * 8
        for step in larger["steps"]:
            step["files"]["unchanged"] += 85 * 8
        report["samples"].append(larger)
        report["expected_matrix"].append([100, "repeat", 1])
        report["scalability"] = benchmark.verify_scalability(report["samples"])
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
            bigger["steps"][1][field]["lstat"] = 100
        bigger["steps"][1]["wire_requests"]["metadata:lstat"] = 100
        bigger["publication"]["sftp_operations"]["lstat"] = 100
        bigger["publication"]["wire_requests"]["metadata:lstat"] = 100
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

    def add_http(self, step, expected, *, active_css=None):
        responses = []
        for serial, (path, exact, body, status, digest, content_type) in enumerate(self.ordered_http_checks(expected, active_css=active_css)):
            target = f"/{quote(path, safe='/')}"
            if not exact:
                target += f"?integrity={serial:032x}"
            size = int(digest is not None)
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
