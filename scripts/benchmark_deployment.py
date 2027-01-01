"""Measure incremental publication against an isolated OpenSSH and HTTP server."""

from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager, redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import errno
from functools import partial, wraps
from hashlib import file_digest, sha1
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import socket
import stat
import statistics
import struct
import subprocess
import sys
import tempfile
from threading import Lock, Thread, local
import time
import zipfile
import zlib
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

from scripts import deploy_site as deploy, github_api_transport, production_integrity as integrity, stylesheet
from scripts.section_catalog import material_count, title_key
from scripts.run_deployment_benchmark import (ALL_SCENARIOS, CODE_FILES, CURRENT_SCENARIOS, NETWORK_PROFILES, SIZES, SCALE_SCENARIOS,
                                              initial_report, output_session, parse_args, recovery_archive_directory, require, write_atomic, write_report)

GUIDE = "unit-conversion"
LARGE_GUIDE = "us-presidents"
NESTED_FILE = "ru/right-triangle/index.html"
NESTED_GROWTH_BYTES = 496
# The same evidence harness can measure the pre-optimization deployment code.
SFTP_CHANNELS = getattr(deploy, "SFTP_READ_WORKERS", 1)
# Only the authenticated historical main implementation predates the extra
# parent check on a missing nested file. Every other variant must retain it.
PRE_OPTIMIZATION_DEPLOY_SHA256 = "c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f"
CALIBRATION_SAMPLES = 20
CALIBRATION_BYTES = 1024 * 1024
SFTP_READ_CHUNK = 8192
SFTP_WRITE_CHUNK = 32768
SFTP_METADATA_CALL_PATHS = {"lstat": 1, "normalize": 1, "mkdir": 1, "rmdir": 1, "remove": 1,
                            "rename": 2, "posix_rename": 2, "listdir": 1}
SFTP_METADATA_PACKET_PATHS = {"lstat": 1, "realpath": 1, "mkdir": 1, "rmdir": 1, "remove": 1,
                              "rename": 2, "opendir": 1}
SFTP_NO_SUCH_FILE = 2
SFTP_EOF = 1
ADDED_GUIDE = "benchmark-added-guide"
LANGUAGES = ("en", "ru")
REPOSITORY_ID = 1489765577
BUILD_WORKFLOW_ID = 448573754
REPOSITORY_NAME = "zhunkoff/world-illustrated"
TARGET_SECONDS = {"repeat": 120, "single-file": 120, "single-nested-file": 120, "guide-update": 300,
                  "guide-update-large": 300, "guide-add": 300, "css": 600}
CATALOG_DELTA = {"en/index.html", "ru/index.html", "sitemap.xml"}
CANONICAL_PAGES = ("index.html", "en/index.html", "ru/index.html")


def replace_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def clone_tree(source, destination):
    # Independent copies ensure a faulty in-place write cannot change either
    # the reference fixture or another material's output.
    shutil.copytree(source, destination, copy_function=shutil.copyfile)


def guide_paths(site, slug):
    return [path for language in LANGUAGES for path in sorted((site / language / slug).iterdir())]


def guide_files(slug):
    return {f"{language}/{slug}/{filename}" for language in LANGUAGES
            for filename in ("index.html", *(f"{slug}.{language}.{ext}" for ext in ("pdf", "png", "svg")))}


def collection_slugs(inventory):
    matches = {path: deploy.GUIDE_FILE.fullmatch(path) for path in inventory}
    paths = {path for path, match in matches.items() if match}
    slugs = {matches[path].group(2) for path in paths}
    require(paths == {path for slug in slugs for path in guide_files(slug)},
            "Incomplete bilingual collection inventory")
    return slugs


def verify_collection(inventory, expected_slugs):
    actual = collection_slugs(inventory)
    require(actual == expected_slugs,
            f"Collection differs: expected {len(expected_slugs)} materials, found {len(actual)}; "
            f"missing={sorted(expected_slugs - actual)}, unexpected={sorted(actual - expected_slugs)}")


def fixture_delta(before, after):
    return {"added": after.keys() - before.keys(), "removed": before.keys() - after.keys(),
            "changed": {path for path in before.keys() & after.keys() if before[path] != after[path]}}


@dataclass(frozen=True)
class SectionCard:
    slug: str
    title: str
    markup: bytes


@dataclass(frozen=True)
class SectionListing:
    surrounding: tuple[bytes, bytes, bytes]
    cards: tuple[SectionCard, ...]


def section_catalogs(site):
    pages = {language: {path.parent.name: path for path in sorted((site / language / "sections").glob("*/index.html"))}
             for language in LANGUAGES}
    require(pages["en"].keys() == pages["ru"].keys(), "Incomplete bilingual section catalogs")
    return pages


def read_section_listing(path, language):
    html = path.read_bytes()
    listings = list(re.finditer(rb'<ul class="section-guide-list">\n(.*?)\n    </ul>', html, re.DOTALL))
    counts = list(re.finditer(rb'<p class="section-count">([^<]*)</p>', html))
    require(len(listings) == len(counts) == 1, f"Unexpected fixture section structure: {path}")
    listing, count = listings[0], counts[0]
    require(count.end(1) < listing.start(1), f"Unexpected fixture section layout: {path}")
    cards = []
    for match in re.finditer(
        rb'      <li>\n        <a class="section-guide-card" href="/(en|ru)/([a-z0-9]+(?:-[a-z0-9]+)*)/">.*?</li>',
        listing[1], re.DOTALL,
    ):
        markup = match[0]
        slug = match[2].decode()
        titles = re.findall(rb"<h2>([^<]*)</h2>", markup)
        preview = f'src="/{language}/{slug}/{slug}.{language}.svg"'.encode()
        require(match[1].decode() == language and len(titles) == 1 and markup.count(preview) == 1,
                f"Unexpected fixture section card: {path}: {slug}")
        cards.append(SectionCard(slug, unescape(titles[0].decode()), markup))
    require(cards and b"\n".join(card.markup for card in cards) == listing[1]
            and len({card.slug for card in cards}) == len(cards),
            f"Unexpected fixture section cards: {path}")
    require(count[1] == material_count(language, len(cards)).encode(),
            f"Unexpected fixture section material count: {path}")
    require(cards == sorted(cards, key=lambda card: title_key(language, card.title, card.slug)),
            f"Unexpected fixture section card order: {path}")
    surrounding = (html[:count.start(1)], html[count.end(1):listing.start(1)], html[listing.end(1):])
    return SectionListing(surrounding, tuple(cards))


def clone_section_card(card, slug, language):
    old_href = f'href="/{language}/{card.slug}/"'.encode()
    new_href = f'href="/{language}/{slug}/"'.encode()
    old_preview = f'src="/{language}/{card.slug}/{card.slug}.{language}.svg"'.encode()
    new_preview = f'src="/{language}/{slug}/{slug}.{language}.svg"'.encode()
    markup = card.markup.replace(old_href, new_href, 1).replace(old_preview, new_preview, 1)
    return SectionCard(slug, card.title, markup)


def section_clones(listing, additions, language):
    by_slug = {card.slug: card for card in listing.cards}
    return [clone_section_card(by_slug[template], slug, language)
            for slug, template in additions if template in by_slug]


def catalog_section_counts(site, language, additions):
    counts = {}
    for slug, path in section_catalogs(site)[language].items():
        listing = read_section_listing(path, language)
        before = len(listing.cards)
        counts[slug] = (before, before + len(section_clones(listing, additions, language)))
    return counts


def replace_catalog_section_counts(html, language, counts):
    seen = set()

    def update(match):
        slug = match[1].decode()
        require(slug in counts and slug not in seen, f"Unexpected fixture homepage section: {slug}")
        seen.add(slug)
        before, after = counts[slug]
        require(match[2] == material_count(language, before).encode(),
                f"Unexpected fixture homepage section count: {slug}")
        return match[0][:match.start(2) - match.start()] + material_count(language, after).encode()

    pattern = (rb'<a class="section-card" href="/' + language.encode()
               + rb'/sections/([a-z0-9]+(?:-[a-z0-9]+)*)/">.*?<p class="section-card-count">([^<]*)')
    html = re.sub(pattern, update, html, flags=re.DOTALL)
    require(seen == set(counts) and seen, f"Missing fixture homepage section cards: {language}")
    return html


def section_cards_by_slug(site, language):
    cards = {}
    for path in section_catalogs(site)[language].values():
        for card in read_section_listing(path, language).cards:
            require(card.slug not in cards, f"Duplicate fixture section card: {language}/{card.slug}")
            cards[card.slug] = card
    return cards


def recent_listing(html, language, cards):
    marker = b'<section class="recently-published">'
    if marker not in html:
        return None, ()
    matches = list(re.finditer(marker + rb'\n      <h2>[^<]*</h2>\n      <ul class="section-guide-list">\n'
                               rb'(.*?)\n      </ul>\n    </section>', html, re.DOTALL))
    error = f"Unexpected fixture recently published block: {language}"
    require(len(matches) == html.count(marker) == 1, error)
    listing = matches[0]
    ids = []
    for match in re.finditer(rb'<a class="section-guide-card" href="/(en|ru)/([a-z0-9]+(?:-[a-z0-9]+)*)/">',
                             listing[1]):
        slug = match[2].decode()
        require(match[1].decode() == language and slug in cards and slug not in ids, error)
        ids.append(slug)
    require(len(ids) == min(4, len(cards)) and ids, error)
    expected = b"\n".join(cards[slug].markup.replace(b"<h2>", b"<h3>", 1).replace(b"</h2>", b"</h3>", 1)
                          for slug in ids)
    require(listing[1] == expected, error)
    return listing, tuple(ids)


def replace_recent_cards(site, html, language, additions):
    if b'<section class="recently-published">' not in html:
        return html
    cards = section_cards_by_slug(site, language)
    listing, original = recent_listing(html, language, cards)
    # Synthetic additions represent new first publications on the same day,
    # later than the authenticated source collection. Existing cards keep
    # their published order. No real publication dates or PDFs are changed.
    new_cards = [clone_section_card(cards[template], slug, language)
                 for slug, template in sorted(additions)[:4]]
    selected = (*new_cards, *(cards[slug] for slug in original))[:4]
    markup = b"\n".join(card.markup.replace(b"<h2>", b"<h3>", 1).replace(b"</h2>", b"</h3>", 1)
                        for card in selected)
    return html[:listing.start(1)] + markup + html[listing.end(1):]


def add_guides_to_sections(site, additions):
    pages = section_catalogs(site)
    if not pages["en"]:
        # Older authenticated artifacts predate section catalogs.
        return
    for language, sections in pages.items():
        seen = set()
        for path in sections.values():
            listing = read_section_listing(path, language)
            clones = section_clones(listing, additions, language)
            if not clones:
                continue
            for clone in clones:
                require(clone.slug not in seen, f"Duplicate source section card for {clone.slug}")
                seen.add(clone.slug)
            cards = sorted((*listing.cards, *clones), key=lambda card: title_key(language, card.title, card.slug))
            prefix, middle, suffix = listing.surrounding
            replace_file(path, prefix + material_count(language, len(cards)).encode()
                         + middle + b"\n".join(card.markup for card in cards) + suffix)
        require(seen == {slug for slug, _ in additions}, f"Missing source section cards: {language}")


def verify_section_additions(source, target, additions):
    before, after = section_catalogs(source), section_catalogs(target)
    changed = set()
    for language, sections in before.items():
        require(sections.keys() == after[language].keys(), f"Unexpected fixture section inventory: {language}")
        if not sections:
            continue
        seen = set()
        for slug, path in sections.items():
            original = read_section_listing(path, language)
            source_cards = {card.slug: card for card in original.cards}
            # Derive the exact permitted markup from the authenticated source,
            # independently of the generator's cloning helpers. This also
            # covers additions outside the four recently published cards.
            clones = []
            for added, template in additions:
                if template not in source_cards:
                    continue
                card = source_cards[template]
                markup = card.markup.replace(f'href="/{language}/{template}/"'.encode(),
                                             f'href="/{language}/{added}/"'.encode(), 1)
                markup = markup.replace(f'src="/{language}/{template}/{template}.{language}.svg"'.encode(),
                                        f'src="/{language}/{added}/{added}.{language}.svg"'.encode(), 1)
                clones.append(SectionCard(added, card.title, markup))
            if not clones:
                continue
            expected = {card.slug: card for card in original.cards}
            for clone in clones:
                require(clone.slug not in expected and clone.slug not in seen,
                        f"Duplicate source section card for {clone.slug}")
                expected[clone.slug] = clone
                seen.add(clone.slug)
            actual_path = after[language][slug]
            actual = read_section_listing(actual_path, language)
            require(actual.surrounding == original.surrounding
                    and {card.slug: card for card in actual.cards} == expected,
                    f"Unexpected fixture section catalog: {actual_path}")
            changed.add(path.relative_to(source).as_posix())
        require(seen == {slug for slug, _ in additions}, f"Missing source section cards: {language}")
    return changed


def verify_scaled_collection(source_site, scaled_site, source, scaled, templates, size):
    original_slugs = set(templates)
    additions = [(f"benchmark-{index:04d}", templates[index % len(templates)])
                 for index in range(size - len(templates))]
    expected_slugs = original_slugs | {slug for slug, _ in additions}
    verify_collection(scaled, expected_slugs)
    added = expected_slugs - original_slugs
    changed = CATALOG_DELTA | verify_added_guides(source_site, scaled_site, additions) if additions else set()
    expected = {"added": {path for slug in added for path in guide_files(slug)},
                "changed": changed, "removed": set()}
    require(fixture_delta(source, scaled) == expected, "Unexpected scaled fixture delta")


def verify_annotation(original, path, marker):
    """Check the original payload and the exact permitted annotation independently of annotate()."""
    data = path.read_bytes()
    if path.suffix == ".png":
        require(original.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"), "Unexpected source PNG ending")
        chunk = b"tEXtBenchmark\x00" + marker.encode()
        prefix, ending = original[:-12], original[-12:]
        inserted = data[len(prefix):-len(ending)]
        valid = (data.startswith(prefix) and data.endswith(ending)
                 and len(inserted) == len(chunk) + 8
                 and int.from_bytes(inserted[:4], "big") == len(chunk) - 4
                 and inserted[4:-4] == chunk
                 and int.from_bytes(inserted[-4:], "big") == zlib.crc32(chunk))
    else:
        suffix = (f"\n% {marker}\n" if path.suffix == ".pdf" else f"\n<!-- {marker} -->\n").encode()
        valid = data == original + suffix
    require(valid, f"Unexpected fixture payload: {path}")


def expected_homepage_catalog(source, language, additions, original):
    # Independently derive the counts from section membership and reconstruct
    # the exact homepage bytes at the source offsets, without the generator's
    # count calculation or replacement functions.
    counts = {}
    for slug, path in section_catalogs(source)[language].items():
        members = {card.slug for card in read_section_listing(path, language).cards}
        counts[slug] = (len(members), len(members) + sum(template in members for _, template in additions))

    error = f"Unexpected fixture homepage catalog: {language}"
    listings = list(re.finditer(rb'<ul class="section-catalog">(.*?)</ul>', original, re.DOTALL))
    require(len(listings) == 1, error)
    listing = listings[0]
    pieces, offset, seen = [], 0, set()
    previous_card_end = 0
    for card in re.finditer(rb'<li>\s*<a class="section-card" href="/(en|ru)/sections/([a-z0-9]+(?:-[a-z0-9]+)*)/">'
                            rb'.*?</a>\s*</li>', listing[1], re.DOTALL):
        require(not listing[1][previous_card_end:card.start()].strip(), f"{error}: invalid section listing")
        previous_card_end = card.end()
        slug = card[2].decode()
        require(card[1].decode() == language and slug in counts and slug not in seen, f"{error}: {slug}")
        seen.add(slug)
        before, after = counts[slug]
        count_matches = list(re.finditer(rb'<p class="section-card-count">([^<]*)</p>', card[0]))
        require(len(count_matches) == 1 and count_matches[0][1] == material_count(language, before).encode(),
                f"{error}: invalid source count for {slug}")
        count = count_matches[0]
        card_offset = listing.start(1) + card.start()
        start = card_offset + count.start(1)
        pieces.extend((original[offset:start], material_count(language, after).encode()))
        offset = card_offset + count.end(1)
    require(seen == set(counts) and seen and not listing[1][previous_card_end:].strip(),
            f"{error}: invalid or missing section cards")
    pieces.append(original[offset:])
    return b"".join(pieces)


def expected_recent_homepage(source, language, additions, html):
    if b'<section class="recently-published">' not in html:
        return html, ()
    cards = section_cards_by_slug(source, language)
    listing, original = recent_listing(html, language, cards)
    templates = dict(additions)
    require(len(templates) == len(additions), "Duplicate recently published fixture addition")
    # Independently reconstruct the chosen cards from the authenticated section
    # markup, without using the generator's cloning or replacement functions.
    selected = []
    for slug in (sorted(templates) + list(original))[:4]:
        template = templates.get(slug, slug)
        markup = cards[template].markup
        markup = markup.replace(f'href="/{language}/{template}/"'.encode(),
                                f'href="/{language}/{slug}/"'.encode(), 1)
        markup = markup.replace(f'src="/{language}/{template}/{template}.{language}.svg"'.encode(),
                                f'src="/{language}/{slug}/{slug}.{language}.svg"'.encode(), 1)
        selected.append(markup.replace(b"<h2>", b"<h3>", 1).replace(b"</h2>", b"</h3>", 1))
    return html[:listing.start(1)] + b"\n".join(selected) + html[listing.end(1):], original


def verify_added_guides(source, target, additions):
    recent_orders = {}
    for language in LANGUAGES:
        for slug, template in additions:
            for name in sorted(guide_files(template)):
                if not name.startswith(f"{language}/"):
                    continue
                path = source / name
                original = path.read_bytes()
                if path.suffix == ".html":
                    original = original.replace(template.encode(), slug.encode())
                destination = target / language / slug / path.name.replace(template, slug)
                verify_annotation(original, destination, f"benchmark fixture {language} {slug}")

        catalog = source / language / "index.html"
        original = catalog.read_bytes()
        if b'<ul class="section-catalog">' in original:
            expected = expected_homepage_catalog(source, language, additions, original)
            expected, recent_orders[language] = expected_recent_homepage(source, language, additions, expected)
            require((target / language / "index.html").read_bytes() == expected,
                    f"Unexpected fixture homepage catalog: {language}")
            continue
        # Reconstruct the catalog by inserting the expected cards at offsets in
        # the source, without calling the fixture generator or using its output.
        pieces, offset, seen = [], 0, set()
        for match in re.finditer(rb'<li class="guide-card">.*?</li>', original, re.DOTALL):
            card = match.group()
            clones = [(slug, template) for slug, template in additions
                      if f"/{language}/{template}/".encode() in card]
            if not clones:
                continue
            pieces.append(original[offset:match.end()])
            for slug, template in clones:
                require(slug not in seen, f"Duplicate source catalog card for {slug}")
                seen.add(slug)
                pieces.extend((b"\n", card.replace(template.encode(), slug.encode())))
            offset = match.end()
        pieces.append(original[offset:])
        require(seen == {slug for slug, _ in additions}, "Missing source catalog cards")
        require((target / language / "index.html").read_bytes() == b"".join(pieces),
                f"Unexpected fixture catalog: {language}")

    if any(recent_orders.values()):
        require(recent_orders.keys() == set(LANGUAGES) and recent_orders["en"] == recent_orders["ru"],
                "Unexpected bilingual fixture recently published order")

    sitemap = (source / "sitemap.xml").read_bytes()
    prefix, closing, suffix = sitemap.partition(b"</urlset>")
    require(closing and b"</urlset>" not in suffix, "Unexpected source sitemap ending")
    entries = [f"  <url>\n    <loc>https://{deploy.HOST}/{language}/{slug}/</loc>\n  </url>\n".encode()
               for slug, _ in additions for language in LANGUAGES]
    require((target / "sitemap.xml").read_bytes() == prefix + b"".join(entries) + closing + suffix,
            "Unexpected fixture sitemap")
    return verify_section_additions(source, target, additions)


def benchmark_plan(sizes, selected, repeats):
    require(repeats > 0 and len(set(sizes)) == len(sizes), "Invalid repetitions or duplicate sizes")
    if selected is not None:
        require(len(set(selected)) == len(selected), "Duplicate scenario")
        require(15 in sizes or not set(selected).intersection(CURRENT_SCENARIOS),
                "Selected current-size scenarios require --sizes 15")
        require(all(size == 15 or set(selected).intersection(SCALE_SCENARIOS) for size in sizes),
                "A requested collection size has no applicable scenario")
    plan = [(size + (name == "guide-delete"), name, number)
            for size in sizes for name in (ALL_SCENARIOS if size == 15 else SCALE_SCENARIOS)
            if selected is None or name in selected for number in range(1, repeats + 1)]
    require(bool(plan), "Requested sizes and scenarios produced no samples")
    return plan


def verify_matrix(samples, plan):
    actual = Counter((sample["materials"], sample["scenario"], sample["repeat"]) for sample in samples)
    expected = Counter(plan)
    require(actual == expected and all(sample["verified"] for sample in samples),
            f"Incomplete benchmark matrix: missing={list((expected - actual).elements())}, "
            f"unexpected={list((actual - expected).elements())}")


def verify_scenario(base, target, before, after, scenario, slugs):
    added, changed, removed = set(), set(), set()
    before_slugs, after_slugs = slugs, slugs
    if scenario == "single-file":
        changed = {"robots.txt"}
    elif scenario == "single-nested-file":
        changed = {NESTED_FILE}
    elif scenario in {"guide-update", "interrupted", "guide-update-large"}:
        changed = guide_files(LARGE_GUIDE if scenario == "guide-update-large" else GUIDE)
    elif scenario == "guide-add":
        added = guide_files(ADDED_GUIDE)
        after_slugs = slugs | {ADDED_GUIDE}
    elif scenario == "guide-delete":
        removed = guide_files(ADDED_GUIDE)
        before_slugs = slugs | {ADDED_GUIDE}
    elif scenario == "css":
        old, new = stylesheet.active_path(before), stylesheet.active_path(after)
        require(old != new, "CSS scenario retained the old stylesheet URL")
        added, removed = {new}, {old}
        changed = {path for path in before if path.endswith(".html")}
        for path in changed:
            require((target / path).read_bytes() == (base / path).read_bytes().replace(old.encode(), new.encode()),
                    f"CSS scenario changed more than stylesheet references: {path}")
    else:
        require(scenario == "repeat", f"Unknown scenario: {scenario}")
    verify_collection(before, before_slugs)
    verify_collection(after, after_slugs)
    if scenario == "guide-add":
        changed = CATALOG_DELTA | verify_added_guides(base, target, [(ADDED_GUIDE, GUIDE)])
    elif scenario == "guide-delete":
        changed = CATALOG_DELTA | verify_added_guides(target, base, [(ADDED_GUIDE, GUIDE)])
    actual = fixture_delta(before, after)
    expected = {"added": added, "removed": removed, "changed": changed}
    require(actual == expected, f"Unexpected {scenario} fixture delta: expected={expected}, observed={actual}")
    if scenario == "single-file":
        require((target / "robots.txt").read_bytes() == (base / "robots.txt").read_bytes() + b"\n# benchmark\n",
                "Unexpected single-file fixture payload")
    elif scenario == "single-nested-file":
        original = (base / NESTED_FILE).read_bytes()
        data = (target / NESTED_FILE).read_bytes()
        # A controlled equivalent of the production HTML edit: exact original
        # payload, same affected path and 496 additional bytes.
        suffix = data[len(original):]
        prefix, ending = b"\n<!-- benchmark nested-file update", b" -->\n"
        require(data.startswith(original) and len(suffix) == NESTED_GROWTH_BYTES
                and suffix.startswith(prefix) and suffix.endswith(ending)
                and suffix[len(prefix):-len(ending)] == b" " * (NESTED_GROWTH_BYTES - len(prefix) - len(ending)),
                "Unexpected nested single-file fixture payload")
    elif scenario in {"guide-update", "interrupted", "guide-update-large"}:
        for path in sorted(changed):
            verify_annotation((base / path).read_bytes(), target / path, "benchmark update")
    elif scenario == "css":
        require((target / new).read_bytes() == (base / old).read_bytes() + b"\n/* benchmark CSS update */\n",
                "Unexpected CSS fixture payload")
    return {key: sorted(paths) for key, paths in expected.items()}


def annotate(data, suffix, marker):
    if suffix == ".png":
        # Add a valid, deterministic ancillary chunk without re-encoding pixels.
        require(data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"), "Unexpected PNG ending")
        chunk = b"tEXtBenchmark\x00" + marker.encode()
        return data[:-12] + struct.pack(">I", len(chunk) - 4) + chunk + struct.pack(">I", zlib.crc32(chunk)) + data[-12:]
    if suffix == ".pdf":
        return data + f"\n% {marker}\n".encode()
    return data + f"\n<!-- {marker} -->\n".encode()


def add_guides(site, additions):
    # Each new bilingual material has its own file bytes and inode. Preserve
    # representative file sizes and use all original templates when scaling.
    for language in LANGUAGES:
        catalog = site / language / "index.html"
        html = catalog.read_text()
        cards = re.findall(r'<li class="guide-card">.*?</li>', html, re.DOTALL)
        additions_by_template = {}
        for slug, template in additions:
            source = site / language / template
            directory = site / language / slug
            directory.mkdir()
            for path in source.iterdir():
                destination = directory / path.name.replace(template, slug)
                data = path.read_bytes()
                if path.suffix == ".html":
                    data = data.replace(template.encode(), slug.encode())
                destination.write_bytes(annotate(data, path.suffix, f"benchmark fixture {language} {slug}"))
            additions_by_template.setdefault(template, []).append(slug)
        if '<ul class="section-catalog">' in html:
            counts = catalog_section_counts(site, language, additions)
            updated = replace_catalog_section_counts(html.encode(), language, counts)
            replace_file(catalog, replace_recent_cards(site, updated, language, additions))
        else:
            # Older authenticated artifacts list individual guides on the homepage.
            for template, slugs in additions_by_template.items():
                card, = [card for card in cards if f'/{language}/{template}/' in card]
                html = html.replace(card, card + "\n" + "\n".join(card.replace(template, slug) for slug in slugs), 1)
            replace_file(catalog, html.encode())
    sitemap = site / "sitemap.xml"
    urls = "".join(f"  <url>\n    <loc>https://{deploy.HOST}/{language}/{slug}/</loc>\n  </url>\n"
                   for slug, _ in additions for language in LANGUAGES)
    replace_file(sitemap, sitemap.read_text().replace("</urlset>", urls + "</urlset>").encode())
    add_guides_to_sections(site, additions)


def update_guide(site, slug):
    for path in guide_paths(site, slug):
        replace_file(path, annotate(path.read_bytes(), path.suffix, "benchmark update"))


def change_css(site):
    old = stylesheet.active_path(deploy.file_map(site))
    data = (site / old).read_bytes() + b"\n/* benchmark CSS update */\n"
    new = stylesheet.versioned_path(deploy.digest(data))
    (site / old).unlink()
    replace_file(site / new, data)
    for path in site.rglob("*.html"):
        body = path.read_bytes()
        require(body.count(old.encode()) == 1, f"Expected one stylesheet reference: {path}")
        replace_file(path, body.replace(old.encode(), new.encode()))


def checksum_inventory(site):
    return {deploy.site_path(name): checksum(path) for name, path in deploy.regular_files(site)}


def checksum(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def fixture_size(site):
    stats = [path.stat() for _, path in deploy.regular_files(site)]
    unique = {(stat.st_dev, stat.st_ino): stat.st_size for stat in stats}
    require(len(unique) == len(stats), "Fixture shares file inodes")
    return {"files": len(stats), "bytes": sum(unique.values()), "unique_inodes": len(unique)}


def verified_fixture_size(site, inventory):
    result = {**fixture_size(site), "distinct_sha256": len(set(inventory.values()))}
    require(result["files"] == len(inventory) == result["distinct_sha256"],
            "Fixture contains duplicate content or an inconsistent inventory")
    return result


class LocalRecords:
    """In-memory release identity/status API for the real lifecycle functions."""

    def __init__(self, commit, manifest):
        self.record = {"id": 2, "task": integrity.RECORD_TASK, "sha": commit,
                       "environment": integrity.BASELINE_ENVIRONMENT,
                       "payload": {"schema": 1, "commit": commit,
                                   "manifest_sha256": deploy.digest(manifest),
                                   "production_deployment_id": 1}}
        self.statuses = {2: {"state": "success"}}

    def require_idle(self):
        pass

    def latest_deployment(self, environment):
        if environment == "production":
            return {"id": 1}
        return self.record if environment == self.record["environment"] else None

    def latest_status(self, identifier):
        return self.statuses.get(identifier)

    def api(self, path, body):
        if path == "deployments":
            self.record = {"id": self.record["id"] + 1, "task": body["task"],
                           "sha": body["ref"], "environment": body["environment"],
                           "payload": body["payload"]}
            return self.record
        require(path == f"deployments/{self.record['id']}/statuses", "Unexpected record API call")
        self.statuses[self.record["id"]] = body
        return body


class QuietHTTPHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.request_started = self.server.observation.mark()
        super().do_GET()

    def log_request(self, code="-", size="-"):
        observation = self.server.observation
        self.request_evidence = {"method": self.command, "target": self.path, "status": int(code),
                                 "verification_pass": observation.verification_pass,
                                 "started": self.request_started if self.command == "GET" else observation.mark(),
                                 "content_length": None}
        observation.requests.append(self.request_evidence)

    def send_header(self, keyword, value):
        if keyword.lower() == "content-length":
            self.request_evidence["content_length"] = int(value)
        super().send_header(keyword, value)


class HTTPObservation:
    """Keep the server's actual requests and completed client responses separate."""

    def __init__(self):
        self.requests = []
        self.responses = []
        self.metrics = None
        self.sequence = 0
        self.lock = Lock()

    def mark(self):
        with self.lock:
            self.sequence += 1
            return self.sequence

    @property
    def verification_pass(self):
        return self.metrics.read_pass if self.metrics is not None else 0

    def take(self):
        evidence = {"http_requests": self.requests[:], "http_responses": self.responses[:]}
        self.requests.clear()
        self.responses.clear()
        self.metrics = None
        return evidence


@contextmanager
def public_server(root):
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHTTPHandler, directory=root)) as server:
        observation = HTTPObservation()
        server.observation = observation
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def fetch(path, *, include_body=False, exact=False):
            require(observation.metrics is not None, "HTTP requests outside measured operation")
            observed_started = time.monotonic() - observation.metrics.started
            target = f"/{quote(path, safe='/')}"
            headers = {"Accept-Encoding": "identity"}
            if not exact:
                target += f"?integrity={uuid4().hex}"
                headers.update({"Cache-Control": "no-cache, no-store", "Pragma": "no-cache"})
            request = Request(f"http://127.0.0.1:{server.server_port}{target}", headers=headers)
            verification_pass = observation.verification_pass
            started = observation.mark()
            try:
                with build_opener(ProxyHandler({}), integrity.NoRedirect()).open(request, timeout=30) as response:
                    data = response.read()
                    status, digest, body_bytes = response.status, deploy.digest(data), len(data)
                    content_type = response.headers.get_content_type()
                    content_length = response.headers.get("Content-Length")
                    require(content_length == str(body_bytes), "Incomplete benchmark HTTP response")
                    result = integrity.Response(status, digest, body_bytes, data if include_body else None,
                                                content_type=content_type,
                                                cache_control=", ".join(response.headers.get_all("Cache-Control", [])))
            except HTTPError as error:
                status, digest, body_bytes = error.code, None, 0
                content_type = error.headers.get_content_type()
                content_length = error.headers.get("Content-Length")
                result = integrity.Response(status, content_type=content_type)
                error.close()
            completed = observation.mark()
            observed_completed = time.monotonic() - observation.metrics.started
            require(content_length is not None and content_length.isdecimal(), "Missing or invalid benchmark HTTP Content-Length")
            observation.responses.append({"target": target, "path": path, "exact": exact,
                                          "body_included": result.body is not None, "status": status,
                                          "sha256": digest, "bytes": body_bytes, "reported_bytes": result.size,
                                          "content_type": content_type, "content_length": int(content_length),
                                          "started": started, "completed": completed,
                                          "observed_started_seconds": observed_started,
                                          "observed_completed_seconds": observed_completed,
                                          "verification_pass": verification_pass})
            return result
        try:
            with patch.object(integrity, "fetch_public", fetch):
                yield observation
                require(not observation.requests and not observation.responses, "HTTP requests outside measured operation")
        finally:
            server.shutdown()
            thread.join()


class InterruptedPublication(OSError):
    pass


class ObservedRemote(deploy.RemoteSite):
    """Retain the deployment's request classification and inject an interruption."""

    def __init__(self, client, metrics, fail_at=None):
        self.fail_at = fail_at
        super().__init__(client, metrics)

    def call(self, operation, method, *args, **kwargs):
        self.metrics.sftp_context.client = self.sftp
        try:
            return super().call(operation, method, *args, **kwargs)
        finally:
            del self.metrics.sftp_context.client

    @contextmanager
    def open(self, path, mode):
        relative = path.relative_to(self.root).as_posix()
        if path in self.content_staging or not relative.startswith(".world-illustrated-"):
            category = "content"
        else:
            category = "control"
        self.sftp.scope = category
        try:
            with super().open(path, mode) as handle:
                yield handle
        finally:
            self.sftp.scope = "metadata"

    def rename(self, source, destination, overwrite=True):
        super().rename(source, destination, overwrite)
        if self.fail_at is not None and destination == self.root / self.fail_at:
            raise InterruptedPublication(f"Interrupted after installing {self.fail_at}")


class ClientOperations:
    """Count outermost SFTP API calls independently of RemoteSite.call."""

    def __init__(self, metrics):
        self.metrics = metrics
        self.counts = Counter()
        self.counts_by_phase = defaultdict(Counter)
        self.seconds_by_phase = defaultdict(Counter)
        self.intervals_by_phase = defaultdict(lambda: defaultdict(list))
        self.verification_evidence = []
        self.wire_calls = []
        self.packets = None
        self.scope = lambda: "metadata"
        self.active = False

    def instrument(self, target, names, *, path=None):
        for name in names:
            setattr(target, name, self.observe(name, getattr(target, name), path))

    def observe(self, name, method, path=None):
        @wraps(method)
        def counted(*args, **kwargs):
            if self.active:
                return method(*args, **kwargs)
            phase = self.metrics.phase_name or "other"
            verification_pass = getattr(self.metrics, "read_pass", 0)
            self.counts[name] += 1
            self.counts_by_phase[phase][name] += 1
            self.active = True
            self.packets = []
            scope = self.scope()
            file_path = args[0] if name == "open" else path
            metadata = {"metadata_paths": list(args[:SFTP_METADATA_CALL_PATHS[name]])} if name in SFTP_METADATA_CALL_PATHS else {}
            started = time.monotonic()
            failed = True
            missing = False
            result = None
            try:
                result = method(*args, **kwargs)
                failed = False
                return result
            except OSError as error:
                missing = name == "lstat" and error.errno == errno.ENOENT
                if name in SFTP_METADATA_CALL_PATHS:
                    metadata["errno"] = error.errno
                raise
            finally:
                finished = time.monotonic()
                if not failed:
                    if name == "lstat":
                        metadata["attributes_mode"] = result.st_mode
                    elif name == "normalize":
                        metadata["canonical_path"] = result
                    elif name == "read" and path is not None:
                        # Keep the actual native read result until the command
                        # timer has stopped. Hash it with its own call interval.
                        metadata["read_payload"] = result
                self.seconds_by_phase[phase][name] += finished - started
                interval = (started, finished, failed)
                self.intervals_by_phase[phase][name].append(interval)
                self.wire_calls.append({"phase": phase, "operation": name, "scope": scope, **metadata,
                                        "path": file_path, "verification_pass": verification_pass,
                                        "interval": interval, "packets": self.packets})
                if verification_pass and (missing or (name == "read" and not failed and path is not None)):
                    self.verification_evidence.append((verification_pass, name, args[0] if missing else path,
                                                       interval, None if missing else result))
                self.active = False
                self.packets = None
        return counted


class ObservedMetrics(deploy.DeploymentMetrics):
    """Identify reads in the final verification pass without changing phase timing."""

    def __init__(self):
        super().__init__()
        self.verification_pass = 0
        self.ssh_seconds = {}
        self.ssh_intervals = {}
        self.sftp_context = local()
        self.sftp_channel_intervals = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    def record_timing(self, phase, subsystem, operation, started, finished, failed):
        super().record_timing(phase, subsystem, operation, started, finished, failed)
        if subsystem == "sftp":
            with self.timing_lock:
                self.sftp_channel_intervals[self.sftp_context.client][phase][operation].append((started, finished, failed))

    @contextmanager
    def phase(self, name):
        if name == "verification":
            self.verification_pass += 1
        with super().phase(name):
            yield

    @property
    def read_pass(self):
        return self.verification_pass if self.phase_name == "verification" else 0


class OpenSSH:
    def __init__(self, directory, home):
        self.directory = directory
        self.home = home

    @contextmanager
    def server(self):
        import paramiko

        require(os.getuid() == 0 and Path("/.dockerenv").exists()
                and {name for _, name in socket.if_nameindex()
                     if int((Path("/sys/class/net") / name / "flags").read_text(), 16) & 1} == {"lo"},
                "Run the benchmark in a disposable Docker container with --network none")
        # Debian's base image has a locked root account. Allow only the newly
        # generated public key on the disposable loopback daemon.
        subprocess.run(["passwd", "-d", "root"], check=True, stdout=subprocess.DEVNULL)
        for name in ("host", "client"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f",
                            str(self.directory / name)], check=True)
        self.key = paramiko.Ed25519Key.from_private_key_file(str(self.directory / "client"))
        self.host_key = paramiko.Ed25519Key.from_private_key_file(str(self.directory / "host"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        config = self.directory / "sshd_config"
        config.write_text(f"""ListenAddress 127.0.0.1
Port {self.port}
HostKey {self.directory / 'host'}
AuthorizedKeysFile {self.directory / 'client.pub'}
PidFile {self.directory / 'sshd.pid'}
StrictModes no
UsePAM no
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowUsers root
DisableForwarding yes
PermitTTY no
Subsystem sftp internal-sftp
ForceCommand internal-sftp -d {self.home}
""")
        Path("/run/sshd").mkdir(exist_ok=True)
        with (self.directory / "sshd.log").open("w+") as log:
            process = subprocess.Popen(["/usr/sbin/sshd", "-D", "-e", "-f", str(config)], stderr=log)
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        break
                    try:
                        # The readiness probe runs after netem is installed.
                        # Allow a round trip on the highest shaped profile.
                        with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                            break
                    except OSError:
                        time.sleep(0.05)
                else:
                    raise RuntimeError("SSH server did not start")
                if process.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read())
                yield self
            finally:
                process.terminate()
                process.wait(timeout=10)

    @contextmanager
    def connect(self, metrics, fail_at=None, *, parallel_reads=False):
        import paramiko
        from paramiko.message import Message
        from paramiko.sftp import CMD_ATTRS, CMD_CLOSE, CMD_DATA, CMD_FSETSTAT, CMD_HANDLE, CMD_NAME, CMD_NAMES, CMD_OPEN, CMD_READ, CMD_STATUS, CMD_WRITE
        from paramiko.sftp_attr import SFTPAttributes

        class CountingSFTP(paramiko.SFTPClient):
            def __init__(self, channel):
                self.requests = Counter()
                self.scope = "metadata"
                self.opened = set()
                self.open_modes = []
                self.handles = {}
                self.directory_handles = {}
                self.uploads = []
                self.downloads = []
                self.wire_write_bytes = 0
                self.read_requests = {}
                self.pending_packets = {}
                self.wire_reads = Counter()
                self.missing_paths = set()
                self.client_operations = ClientOperations(metrics)
                self.client_operations.scope = lambda: self.scope
                super().__init__(channel)
                self.client_operations.instrument(self, (
                    "normalize", "lstat", "stat", "mkdir", "listdir", "listdir_attr", "open", "file",
                    "posix_rename", "rename", "remove", "unlink", "rmdir", "chmod", "chown", "truncate",
                    "readlink", "symlink", "utime", "get", "getfo", "put", "putfo",
                ))

            def _async_request(self, fileobj, request_type, *args):
                require(self.client_operations.active, f"Unobserved SFTP client operation: {CMD_NAMES[request_type]}")
                self.requests[f"{self.scope}:{CMD_NAMES[request_type]}"] += 1
                size = len(args[2]) if request_type == CMD_WRITE else 0
                if request_type == CMD_WRITE:
                    self.wire_write_bytes += size
                started = time.monotonic()
                number = super()._async_request(fileobj, request_type, *args)
                packet = {"id": number, "name": CMD_NAMES[request_type], "scope": self.scope,
                          "bytes": size, "started": started}
                name = packet["name"]
                if name in SFTP_METADATA_PACKET_PATHS:
                    packet["metadata_paths"] = list(args[:SFTP_METADATA_PACKET_PATHS[name]])
                elif name == "extended":
                    packet["extension"] = os.fsdecode(args[0])
                    packet["metadata_paths"] = list(args[1:3])
                elif name in {"readdir", "close"} and args[0] in self.directory_handles:
                    packet["metadata_paths"] = [self.directory_handles[args[0]]]
                    if name == "close":
                        del self.directory_handles[args[0]]
                if request_type == CMD_OPEN:
                    packet["path"] = args[0]
                elif request_type in {CMD_READ, CMD_WRITE, CMD_FSETSTAT, CMD_CLOSE} and args[0] in self.handles:
                    packet["path"] = self.handles[args[0]]
                    if request_type == CMD_CLOSE:
                        del self.handles[args[0]]
                if request_type in {CMD_READ, CMD_WRITE}:
                    require(args[0] in self.handles, "SFTP transfer uses an unobserved file handle")
                    packet["offset"] = int(args[1])
                    packet["requested_bytes"] = int(args[2]) if request_type == CMD_READ else size
                require(number not in self.pending_packets, "Repeated SFTP request identifier")
                self.pending_packets[number] = packet
                self.client_operations.packets.append(packet)
                if request_type == CMD_READ:
                    require(args[0] in self.handles, "SFTP read uses an unobserved file handle")
                    self.read_requests[number] = (self.handles[args[0]], self.scope, metrics.read_pass)
                return number

            def _read_packet(self):
                packet_type, payload = super()._read_packet()
                if self.client_operations.active:
                    require(len(payload) >= 4, "Missing SFTP response identifier")
                    number = struct.unpack(">I", payload[:4])[0]
                    require(number in self.pending_packets, "SFTP response has no observed request")
                    packet = self.pending_packets.pop(number)
                    packet.update(completed=time.monotonic(), response=CMD_NAMES[packet_type])
                    if packet_type == CMD_STATUS:
                        require(len(payload) >= 8, "Missing SFTP status code")
                        packet["status"] = struct.unpack(">I", payload[4:8])[0]
                    elif packet_type == CMD_ATTRS and packet["name"] == "lstat":
                        packet["attributes_mode"] = SFTPAttributes._from_msg(Message(payload[4:])).st_mode
                    elif packet_type == CMD_NAME and packet["name"] == "realpath":
                        response = Message(payload[4:])
                        require(response.get_int() == 1, "Unexpected SFTP REALPATH response")
                        packet["canonical_path"] = response.get_text()
                    elif packet_type == CMD_HANDLE and packet["name"] == "opendir":
                        handle = Message(payload[4:]).get_binary()
                        require(handle not in self.directory_handles, "Repeated SFTP directory handle")
                        self.directory_handles[handle] = packet["metadata_paths"][0]
                if packet_type == CMD_DATA:
                    require(self.client_operations.active, "Unexpected SFTP DATA outside an observed call")
                    require(len(payload) >= 8, "Invalid SFTP DATA response")
                    number, length = struct.unpack(">II", payload[:8])
                    require(number in self.read_requests and len(payload) == length + 8,
                            "SFTP DATA response differs from the observed read request")
                    self.wire_reads[self.read_requests.pop(number)] += length
                    packet["bytes"] = length
                elif packet_type == CMD_STATUS and len(payload) >= 4:
                    self.read_requests.pop(struct.unpack(">I", payload[:4])[0], None)
                return packet_type, payload

            def lstat(self, path):
                try:
                    return super().lstat(path)
                except OSError as error:
                    if error.errno == errno.ENOENT and metrics.read_pass:
                        self.missing_paths.add((path, metrics.read_pass))
                    raise

            def open(self, filename, mode="r", bufsize=-1):
                self.open_modes.append(mode)
                handle = super().open(filename, mode, bufsize)
                self.opened.add(filename)
                self.handles[handle.handle] = filename
                original_write = handle.write
                original_read = handle.read

                def record_write(data):
                    result = original_write(data)
                    payload = data.encode() if isinstance(data, str) else bytes(data)
                    self.uploads.append((filename, payload, self.scope))
                    return result

                handle.write = record_write

                def record_read(size=None):
                    data = original_read(size)
                    self.downloads.append((filename, data, self.scope, metrics.read_pass))
                    return data

                handle.read = record_read
                self.client_operations.instrument(handle, ("read", "write", "chmod", "close", "stat", "chown",
                                                           "truncate", "utime", "readv", "readline", "readlines",
                                                           "writelines", "flush"), path=filename)
                return handle

            file = open

        with paramiko.SSHClient() as ssh, ExitStack() as stack:
            ssh.get_host_keys().add(f"[127.0.0.1]:{self.port}", self.host_key.get_name(), self.host_key)
            with metrics.timing("ssh", "connect"):
                started = time.monotonic()
                ssh.connect("127.0.0.1", port=self.port, username="root", pkey=self.key,
                            allow_agent=False, look_for_keys=False, timeout=10)
                finished = time.monotonic()
                metrics.ssh_seconds["connect"] = finished - started
                metrics.ssh_intervals["connect"] = [(started, finished, False)]
            sessions = []
            for _ in range(SFTP_CHANNELS if parallel_reads else 1):
                with metrics.timing("ssh", "open_sftp"):
                    started = time.monotonic()
                    session = CountingSFTP.from_transport(ssh.get_transport())
                    finished = time.monotonic()
                    metrics.ssh_seconds["open_sftp"] = metrics.ssh_seconds.get("open_sftp", 0) + (finished - started)
                    metrics.ssh_intervals.setdefault("open_sftp", []).append((started, finished, False))
                sftp = stack.enter_context(session)
                sftp.get_channel().settimeout(60)
                sessions.append(sftp)
            remote = ObservedRemote(sessions[0], metrics, fail_at)
            require(str(remote.root) == str(self.home / deploy.DOCUMENT_ROOT), "Unexpected SSH document root")
            if len(sessions) > 1:
                remote.set_read_peers(ObservedRemote(sftp, metrics) for sftp in sessions[1:])
            yield remote


def observed_relative(path, root):
    path = Path(os.fsdecode(path))
    require(path.is_absolute() and ".." not in path.parts and path.is_relative_to(root) and path != root,
            f"Unexpected SFTP file path: {path}")
    return path.relative_to(root).as_posix()


def observed_metadata(record, root):
    """Use distinct tokens for the authenticated home lookup and document root."""
    def relative(path, *, canonical=False):
        value = os.fsdecode(path)
        home = Path(root).parents[len(Path(deploy.DOCUMENT_ROOT).parts) - 1]
        if value == "." or (canonical and Path(value) == home):
            return "$home"
        if Path(value) == root:
            return "$root"
        return observed_relative(value, root)

    result = {}
    if "metadata_paths" in record:
        result["metadata_paths"] = [relative(path) for path in record["metadata_paths"]]
    if "canonical_path" in record:
        result["canonical_path"] = relative(record["canonical_path"], canonical=True)
    return result


def measure(ssh, http, command, operation, *, fail_at=None):
    metrics = ObservedMetrics()
    http.metrics = metrics
    with ssh.connect(metrics, fail_at, parallel_reads=command == "publish") as remote:
        try:
            operation(remote)
        except InterruptedPublication:
            if fail_at is None:
                raise
            interrupted = True
        else:
            require(fail_at is None, "Planned interruption did not occur")
            interrupted = False
        clients = [reader.sftp for reader in (remote, *getattr(remote, "read_peers", ()))]
        requests, client_operations, wire_reads = Counter(), Counter(), Counter()
        client_operations_by_phase = defaultdict(Counter)
        client_seconds_by_phase = defaultdict(Counter)
        client_intervals = defaultdict(lambda: defaultdict(list))
        opened, missing_paths = set(), set()
        uploads, downloads = [], []
        wire_write_bytes = 0
        for index, client in enumerate(clients):
            observer = client.client_operations
            requests.update(client.requests)
            client_operations.update(observer.counts)
            for phase, counts in observer.counts_by_phase.items():
                client_operations_by_phase[phase].update(counts)
                client_seconds_by_phase[phase].update(observer.seconds_by_phase[phase])
                for name, events in observer.intervals_by_phase[phase].items():
                    client_intervals[phase][name].extend(events)
            opened.update(client.opened)
            missing_paths.update(client.missing_paths)
            uploads.extend(client.uploads)
            downloads.extend(client.downloads)
            wire_reads.update(client.wire_reads)
            wire_write_bytes += client.wire_write_bytes
            require(not client.read_requests and not client.pending_packets and not client.handles
                    and not client.directory_handles, "Outstanding SFTP responses or handles")
            if index:
                require(not client.uploads and not client.wire_write_bytes and all(mode == "rb" for mode in client.open_modes),
                        "Unexpected write on an SFTP verification channel")
        root = remote.root
    result = metrics.snapshot(command)
    result.pop("started_monotonic")
    # Keep both the instrumented and independently observed call intervals so
    # the host can recompute every statistic and check the actual phase windows.
    def relative(events):
        return [[start - metrics.started, end - metrics.started, failed] for start, end, failed in events]

    operation_intervals = {}
    for (phase, subsystem, name), events in metrics.timing_events.items():
        operation_intervals.setdefault(phase, {}).setdefault(subsystem, {})[name] = relative(events)
    result["operation_intervals"] = operation_intervals
    result["phase_intervals"] = [[phase, start - metrics.started, end - metrics.started]
                                 for phase, start, end in metrics.phase_intervals]
    result["observed_client_intervals_by_phase"] = {phase: {name: relative(events) for name, events in operations.items()}
                                                     for phase, operations in client_intervals.items()}
    result["observed_sftp_channels"] = [
        {phase: {name: relative(events) for name, events in operations.items()}
         for phase, operations in client.client_operations.intervals_by_phase.items()} for client in clients]
    result["instrumented_sftp_channels"] = [
        {phase: {name: relative(events) for name, events in operations.items()}
         for phase, operations in metrics.sftp_channel_intervals[client].items()} for client in clients]
    result["observed_sftp_open_modes"] = [client.open_modes for client in clients]
    result["observed_ssh_intervals"] = {name: relative(events) for name, events in metrics.ssh_intervals.items()}
    finished = time.monotonic()
    result["active_seconds"] = finished - metrics.started
    result["measurement_window"] = [metrics.started, finished]
    # Hash and classify completed writes independently after the timed operation.
    observed_uploads = [(observed_relative(path, root), data, scope) for path, data, scope in uploads]
    observed_downloads = [(observed_relative(path, root), data, scope, verification_pass)
                          for path, data, scope, verification_pass in downloads]
    wire_downloads = [{"path": observed_relative(path, root), "scope": scope, "verification_pass": verification_pass, "bytes": size}
                      for (path, scope, verification_pass), size in sorted(wire_reads.items())]
    missing = [{"path": observed_relative(path, root), "verification_pass": verification_pass}
               for path, verification_pass in sorted(missing_paths)]
    result["sftp_verification_evidence"] = [
        {"channel": index, "verification_pass": number, "operation": name, "path": observed_relative(path, root),
         "interval": relative([interval])[0], **({"bytes": len(data), "sha256": deploy.digest(data)} if name == "read" else {})}
        for index, client in enumerate(clients)
        for number, name, path, interval, data in client.client_operations.verification_evidence]
    def wire_call(call):
        evidence = {key: value for key, value in call.items() if key != "read_payload"}
        if "read_payload" in call:
            evidence["sha256"] = deploy.digest(call["read_payload"])
        return {**evidence, **observed_metadata(call, root),
                "path": observed_relative(call["path"], root) if call["path"] is not None else None,
                "interval": relative([call["interval"]])[0],
                "packets": [{**packet, **observed_metadata(packet, root), "started": packet["started"] - metrics.started,
                             "completed": packet["completed"] - metrics.started,
                             **({"path": observed_relative(packet["path"], root)} if "path" in packet else {})}
                            for packet in call["packets"]]}

    result["wire_calls"] = [[wire_call(call) for call in client.client_operations.wire_calls] for client in clients]
    return {**result, **http.take(), "observed_client_operations": client_operations,
            "observed_client_operations_by_phase": client_operations_by_phase,
            "observed_client_seconds_by_phase": client_seconds_by_phase, "observed_ssh_seconds": metrics.ssh_seconds,
            "wire_requests": requests, "opened": sorted({observed_relative(path, root) for path in opened}),
            "observed_uploads": observed_uploads, "wire_write_bytes": wire_write_bytes,
            "observed_downloads": observed_downloads, "wire_downloads": wire_downloads,
            "wire_read_bytes": sum(wire_reads.values()), "verification_pass": metrics.verification_pass,
            "missing_paths": missing, "interrupted": interrupted}


def verify_backup(backup, before, after):
    plan, _ = deploy.load_backup(backup)
    groups = deploy.classify_paths(before, after)
    require(deploy.classified_release(plan) == groups, "Incorrect change classification")
    expected = set(groups["changed"] + groups["removed"]) | {deploy.MANIFEST}
    files = dict(deploy.regular_files(backup / "files"))
    require(set(files) == expected, "Backup contains unexpected or missing content")
    for path in expected - {deploy.MANIFEST}:
        require(deploy.digest(files[path].read_bytes()) == before[path], f"Backup checksum: {path}")
    return {"files": len(files), "content_bytes": sum(files[path].stat().st_size for path in expected - {deploy.MANIFEST}),
            "metadata_bytes": files[deploy.MANIFEST].stat().st_size + (backup / "manifest-after.json").stat().st_size + (backup / "plan.json").stat().st_size}


def verify_upload_evidence(step):
    uploads = step["verified_uploads"]
    roles = Counter(event["role"] for event in uploads)
    content = Counter(event["sha256"] for event in uploads if event["role"] == "content")
    require(len({event["path"] for event in uploads}) == len(uploads), "Repeated upload to the same staging path")
    expected_roles = Counter(step["expected_upload_roles"])
    main_dirs, retention_dirs, numbered = set(), set(), set()
    for event in uploads:
        path, role = event["path"], event["role"]
        if role == "lock":
            require(path == deploy.OPERATION_LOCK, "Unexpected operation lock upload path")
            continue
        match = re.fullmatch(r"(\.world-illustrated-stage-[0-9a-f]{32})/([^/]+)", path)
        require(match is not None, f"Unexpected staging upload path: {path}")
        directory, name = match.groups()
        if role == "retention":
            require(name == role, f"Unexpected staging upload path: {path}")
            retention_dirs.add(directory)
            continue
        main_dirs.add(directory)
        if role in {"content", "manifest"}:
            require(re.fullmatch(r"0|[1-9][0-9]*", name) is not None, f"Unexpected staging upload path: {path}")
            numbered.add(int(name))
        else:
            require(role in {"pending", "probe", "replacement"} and name == role, f"Unexpected staging upload path: {path}")
    require(len(main_dirs) == expected_roles["manifest"] and len(retention_dirs) == expected_roles["retention"]
            and not main_dirs.intersection(retention_dirs), "Unexpected staging directory inventory")
    require(numbered == set(range(expected_roles["content"] + expected_roles["manifest"])), "Unexpected numbered staging files")
    require(roles == expected_roles, "Unexpected staging upload roles")
    require(content == Counter(step["staged_content"]) == Counter(step["expected_staged_content"]),
            "Staged content does not match the delta")
    expected_hashes = step["expected_control_sha256"]
    require(expected_hashes.keys() == roles.keys() - {"lock", "content"}, "Unexpected staged control checksum inventory")
    require(all(expected_hashes[role] == deploy.digest(b"") for role in ("probe", "replacement") if role in roles),
            "Atomic overwrite probes must have the empty payload checksum")
    require(all(event["sha256"] == expected_hashes[event["role"]] for event in uploads if event["role"] in expected_hashes),
            "Unexpected staged control checksum")
    require(all(event["scope"] == ("content" if event["role"] == "content" else "control") for event in uploads),
            "Upload classified differently from its verified payload")
    content_bytes = sum(event["bytes"] for event in uploads if event["role"] == "content")
    control_bytes = sum(event["bytes"] for event in uploads if event["role"] != "content")
    require(step["sftp_bytes"]["content_uploaded"] == content_bytes
            and step["sftp_bytes"]["control_uploaded"] == control_bytes
            and step["wire_write_bytes"] == content_bytes + control_bytes,
            "Actual SFTP writes differ from the independently verified uploads")


def verify_lock_payload(data):
    lock = json.loads(data, object_pairs_hook=deploy.unique_object)
    require(isinstance(lock, dict) and lock.keys() == {"id", "run_id", "run_attempt"}
            and isinstance(lock["id"], str) and re.fullmatch(r"[0-9a-f]{32}", lock["id"])
            and lock["run_id"] is None and lock["run_attempt"] is None and data == deploy.json_bytes(lock),
            "Invalid staged operation lock payload")


def verify_uploads(step, before, after, *, manifest=None, marker=None, retention=None):
    groups = deploy.classify_paths(before, after)
    expected = Counter(after[path] for path in groups["added"] + groups["changed"])
    expected_roles = Counter({"lock": 1, "content": sum(expected.values())})
    controls = {}
    if manifest is not None:
        controls = {"manifest": manifest, "pending": marker, "probe": b"", "replacement": b""}
    if retention is not None:
        controls["retention"] = retention
    expected_roles.update(controls.keys())
    uploads = []
    dynamic_controls = {}
    for path, data, scope in step.pop("observed_uploads"):
        if path == deploy.OPERATION_LOCK:
            verify_lock_payload(data)
            role = "lock"
        else:
            match = re.fullmatch(r"(\.world-illustrated-stage-[0-9a-f]{32})/([^/]+)", path)
            require(match is not None, f"Unexpected SFTP upload path: {path}")
            _, name = match.groups()
            if name == "retention":
                role = name
            else:
                if re.fullmatch(r"0|[1-9][0-9]*", name):
                    role = "manifest" if data == manifest else "content"
                else:
                    role = name
                require(role in {"content", "manifest", "pending", "probe", "replacement"},
                        f"Unexpected staging upload path: {path}")
            if role != "content":
                require(role in controls and data == controls[role], f"Unexpected staged control payload: {path}")
        # These two values depend on the isolated run's UUID or clock. Retain
        # their actual JSON so the host can independently hash and size them.
        if role in {"lock", "retention"}:
            dynamic_controls[role] = data.decode("utf-8")
        uploads.append({"path": path, "role": role, "scope": scope, "bytes": len(data), "sha256": deploy.digest(data)})

    step["verified_uploads"] = uploads
    step["dynamic_control_payloads"] = dynamic_controls
    step["expected_upload_roles"] = dict(expected_roles)
    step["expected_staged_content"] = dict(expected)
    step["expected_control_sha256"] = {role: deploy.digest(data) for role, data in controls.items()}
    step["staged_content"] = dict(Counter(event["sha256"] for event in uploads if event["role"] == "content"))
    verify_upload_evidence(step)


def verify_download_evidence(step):
    downloads = step["verified_downloads"]
    expected = step["expected_downloads"]
    observed = Counter()
    for event in downloads:
        path, scope = event["path"], event["scope"]
        require(path in expected, f"Unexpected SFTP download path: {path}")
        require(scope == expected[path]["scope"], f"Download classified differently from its verified path: {path}")
        require(event["sha256"] in expected[path]["sha256"], f"Unexpected SFTP download payload: {path}")
        verification_pass = event["verification_pass"]
        require(type(verification_pass) is int and 0 <= verification_pass <= step["verification_pass"],
                "Invalid SFTP download verification pass")
        observed[path, scope, verification_pass] += event["bytes"]

    wire = Counter()
    for event in step["wire_downloads"]:
        require(type(event["bytes"]) is int and event["bytes"] >= 0, "Invalid SFTP wire payload length")
        wire[event["path"], event["scope"], event["verification_pass"]] += event["bytes"]
    require(len(wire) == len(step["wire_downloads"]), "Repeated SFTP DATA response totals")
    require(observed == wire and sum(wire.values()) == step["wire_read_bytes"],
            "Actual SFTP DATA responses differ from the independently verified downloads")
    for scope in ("content", "control"):
        require(step["sftp_bytes"][f"{scope}_downloaded"] == sum(size for (_, category, _), size in observed.items() if category == scope),
                "Reported SFTP download bytes differ from the independently verified downloads")
    require(set(step["opened"]).issubset(expected), "Unexpected opened SFTP file path")
    require(not any(step["wire_requests"].get(f"metadata:{operation}", 0) for operation in ("open", "close", "read", "write")),
            "Unclassified SFTP file-handle operation")
    read_backs = {(event["path"], event["scope"], event["sha256"], event["bytes"]) for event in downloads}
    for event in step["verified_uploads"]:
        require((event["path"], event["scope"], event["sha256"], event["bytes"]) in read_backs,
                f"Missing verified staging read-back: {event['path']}")
    required = step["required_final_checksums"]
    if required:
        last_pass = step["verification_pass"]
        require(type(last_pass) is int and last_pass > 0, "Missing final SFTP verification pass")
        verified = {(event["path"], event["sha256"]) for event in downloads if event["verification_pass"] == last_pass}
        absent = {event["path"] for event in step["missing_paths"] if event["verification_pass"] == last_pass}
        for path, digest in required.items():
            if digest is None:
                require(path in absent or any(parent.as_posix() in absent for parent in Path(path).parents),
                        f"Missing final SFTP absence verification: {path}")
            else:
                require((path, digest) in verified, f"Missing final SFTP checksum verification: {path}")


def affected_checksums(before, after):
    delta = deploy.classify_paths(before, after)
    paths = set(delta["added"] + delta["changed"] + delta["removed"])
    paths.update((stylesheet.active_path(before), stylesheet.active_path(after)))
    return {path: {"before": before.get(path), "after": after.get(path)} for path in sorted(paths)}


def final_checksums(affected, state, manifest_digest, command, interrupted):
    if command == "prepare" or interrupted:
        return {}
    # Displaced immutable stylesheets are retained in the CSS publication.
    checksums = {path: values[state] or stylesheet.path_digest(path) for path, values in affected.items()}
    checksums[deploy.MANIFEST] = manifest_digest
    return checksums


def canonical_checksums(before, after):
    return {path: {"before": before[path], "after": after[path]} for path in CANONICAL_PAGES}


def expected_http_checks(affected, canonical, state, manifest_digest, command, interrupted):
    checks = Counter()
    if command == "prepare" or interrupted:
        return checks

    def add(path, digest, *, exact=False, body=False):
        status = 200 if digest is not None else 404
        content_type = "text/css" if digest is not None and stylesheet.path_digest(path) is not None else None
        checks[path, exact, body, status, digest, content_type] += 1

    add(deploy.MANIFEST, manifest_digest, body=True)
    add(deploy.MANIFEST, manifest_digest, body=True)
    for path in CANONICAL_PAGES:
        add(path.removesuffix("index.html"), canonical[path][state])
    for path, values in affected.items():
        if values["before"] == values["after"]:
            continue
        digest = values[state]
        retained = stylesheet.path_digest(path) if digest is None else None
        add(path, digest or retained)
        if retained is not None:
            add(path, retained, exact=True)
    active = stylesheet.active_path(path for path, values in affected.items() if values[state] is not None)
    add(active, affected[active][state], exact=True)
    return checks


def verify_http_concurrency(intervals, evidence):
    # Treat intervals as half-open: a completion at the next start releases
    # the worker slot before that next request is counted.
    boundaries = [(moment, change) for start, end in intervals
                  for moment, change in ((start, 1), (end, -1))]
    outstanding = 0
    for _, change in sorted(boundaries):
        outstanding += change
        require(0 <= outstanding <= integrity.PUBLIC_WORKERS,
                f"{evidence} exceeds the limit of {integrity.PUBLIC_WORKERS} concurrent HTTP requests")


def http_verification_groups(responses, active_css):
    manifests = sorted((event for event in responses if event["path"] == deploy.MANIFEST),
                       key=lambda event: event["started"])
    require(len(manifests) == 2, "Missing bracketing manifest timing intervals")
    first, last = manifests
    # Only the exact request for the active CSS belongs to the gate. Retired
    # stylesheet checks and canonical-page file paths belong to the delta.
    gate_paths = {(path.removesuffix("index.html"), False) for path in CANONICAL_PAGES} | {(active_css, True)}
    gate = [event for event in responses if (event["path"], event["exact"]) in gate_paths]
    require(len(gate) == len(gate_paths) and {(event["path"], event["exact"]) for event in gate} == gate_paths,
            "Missing canonical-page or exact active stylesheet gate evidence")
    affected = [event for event in responses
                if event["path"] != deploy.MANIFEST and (event["path"], event["exact"]) not in gate_paths]
    return [first], gate, affected, [last]


def verify_http_stage_order(groups, evidence):
    first, gate, affected, last = groups
    middle = gate + affected
    require(first[0][1] <= min(event[0] for event in middle) and max(event[1] for event in middle) <= last[0][0],
            f"{evidence}: HTTP manifest checks must bracket all other public verification requests")
    require(not affected or max(event[1] for event in gate) <= min(event[0] for event in affected),
            f"{evidence}: canonical-page and exact active stylesheet checks must complete before affected paths")


def verify_http_evidence(step, expected, *, active_css):
    requests = Counter((event["method"], event["target"], event["status"], event["verification_pass"])
                       for event in step["http_requests"])
    by_target = {event["target"]: event for event in step["http_requests"]}
    require(len(by_target) == len(step["http_requests"]), "Repeated HTTP server request target")
    order = set()
    timing_bounds = []
    responses = Counter()
    observed = Counter()
    for event in step["http_responses"]:
        path, target, exact = event["path"], event["target"], event["exact"]
        route = f"/{quote(path, safe='/')}"
        require(type(exact) is bool and type(event["body_included"]) is bool and
                (target == route if exact else re.fullmatch(re.escape(route) + r"\?integrity=[0-9a-f]{32}", target)),
                "Invalid observed HTTP request target")
        status, digest, size = event["status"], event["sha256"], event["bytes"]
        require(type(size) is int and size >= 0 and
                (status == 200 and isinstance(digest, str) and deploy.DIGEST.fullmatch(digest)
                 or status == 404 and digest is None and size == 0 and not event["body_included"]),
                "Invalid observed HTTP response")
        server = by_target.get(target)
        require(server is not None, "Actual HTTP server requests differ from completed client responses")
        length = event["content_length"]
        require(type(length) is int and length >= 0 and type(server["content_length"]) is int and server["content_length"] == length
                and (status != 200 or size == length), "Actual HTTP response length differs from server and client Content-Length")
        require(type(event["reported_bytes"]) is int and event["reported_bytes"] == size,
                "Reported HTTP response body bytes differ from actual read")
        moments = (event["started"], server["started"], event["completed"])
        require(all(type(moment) is int and moment > 0 and moment not in order for moment in moments)
                and moments[0] < moments[1] < moments[2], "Invalid HTTP request and completion order")
        order.update(moments)
        start, end = event["observed_started_seconds"], event["observed_completed_seconds"]
        require(type(start) in {int, float} and type(end) in {int, float}
                and math.isfinite(start) and math.isfinite(end) and 0 < start < end,
                "Invalid independent HTTP timing interval")
        timing_bounds.extend((moment, start, end) for moment in moments)
        verification_pass = event["verification_pass"]
        require(type(verification_pass) is int and verification_pass > 0 and verification_pass == step["verification_pass"] - 1,
                "HTTP response observed outside public verification pass")
        content_type = event["content_type"] if status == 200 and stylesheet.path_digest(path) is not None else None
        responses["GET", target, status, verification_pass] += 1
        observed[path, exact, event["body_included"], status, digest, content_type] += 1
    require(requests == responses, "Actual HTTP server requests differ from completed client responses")
    require(observed == expected, "HTTP response evidence differs from required public verification checks")
    if expected:
        groups = http_verification_groups(step["http_responses"], active_css)
        for start_key, end_key, evidence in (("started", "completed", "HTTP event order"),
                                              ("observed_started_seconds", "observed_completed_seconds", "Observed HTTP intervals")):
            verify_http_stage_order([[(event[start_key], event[end_key]) for event in group] for group in groups], evidence)
            verify_http_concurrency(((event[start_key], event[end_key]) for event in step["http_responses"]), evidence)

        # Request and server sequence marks occur inside the independently
        # observed interval, but a thread may be descheduled before a mark.
        # Check that the recorded sequence can fit those windows without
        # requiring concurrent start marks to have identical timestamp order.
        earliest = 0.0
        for _, start, end in sorted(timing_bounds):
            earliest = max(earliest, start)
            require(earliest <= end, "HTTP event order contradicts observed timing intervals")


def verify_publication_evidence(sample):
    affected = sample["affected_checksums"]
    canonical = sample["canonical_checksums"]
    require(set(canonical) == set(CANONICAL_PAGES), "Invalid canonical page checksum inventory")
    for path, values in canonical.items():
        require(set(values) == {"before", "after"} and all(isinstance(value, str) and deploy.DIGEST.fullmatch(value)
                for value in values.values()), "Invalid canonical page checksum evidence")
        require(values == affected[path] if path in affected else values["before"] == values["after"],
                "Canonical page checksums differ from the sample delta")
    for step in sample["steps"]:
        state = "before" if step["command"] == "restore" else "after"
        expected = expected_http_checks(affected, canonical, state, sample[f"manifest_{state}_sha256"],
                                        step["command"], step["interrupted"])
        active = stylesheet.active_path(path for path, values in affected.items() if values[state] is not None) if expected else None
        verify_http_evidence(step, expected, active_css=active)
    state = "before" if sample["scenario"] == "interrupted" else "after"
    retained = sorted(path for path, values in affected.items() if values[state] is None and stylesheet.path_digest(path) is not None)
    expected_audit = {"checked_public_files": sample[f"public_files_{state}"],
                      "retained_stylesheets": retained, "manifest_sha256": sample[f"manifest_{state}_sha256"]}
    require(sample.get("verified_release") == expected_audit, "Final release audit summary differs from verified workload")


def verify_sample_operation_timings(sample):
    affected = sample["affected_checksums"]
    for step in sample["steps"]:
        state = "before" if step["command"] == "restore" else "after"
        active = stylesheet.active_path(path for path, values in affected.items() if values[state] is not None) if step["http_responses"] else None
        verify_operation_timings(step, active_css=active)


def verify_downloads(step, before, after, manifests, *, marker=None, retention=None):
    affected = affected_checksums(before, after)
    expected = {}
    for path, states in affected.items():
        hashes = {states["before"]}
        if step["command"] != "prepare":
            hashes.add(states["after"])
        hashes.discard(None)
        if hashes:
            expected[path] = {"scope": "content", "sha256": sorted(hashes)}
    expected[deploy.MANIFEST] = {"scope": "control", "sha256": sorted({deploy.digest(data) for data in manifests})}
    for path, data in ((deploy.PENDING, marker), (deploy.CSS_RETENTION, retention)):
        if data is not None:
            expected[path] = {"scope": "control", "sha256": [deploy.digest(data)]}
    # Read-backs of numbered staging files, empty probes and the lock must
    # match their independently audited upload payloads exactly.
    for event in step["verified_uploads"]:
        expected[event["path"]] = {"scope": "content" if event["role"] == "content" else "control",
                                   "sha256": [event["sha256"]]}

    step["expected_downloads"] = expected
    step["required_final_checksums"] = final_checksums(affected, "after", deploy.digest(manifests[-1]),
                                                      step["command"], step["interrupted"])
    step["verified_downloads"] = [{"path": path, "scope": scope, "bytes": len(data), "sha256": deploy.digest(data),
                                   "verification_pass": verification_pass}
                                  for path, data, scope, verification_pass in step.pop("observed_downloads")]
    verify_download_evidence(step)


def verify_opened(steps, before, after):
    unchanged = set(deploy.classify_paths(before, after)["unchanged"])
    # The release protocol always checks its active immutable CSS by SHA-256.
    # This one fixed read cannot grow with the number of unchanged guides.
    unchanged -= {path for path in unchanged if stylesheet.path_digest(path) is not None}
    for step in steps:
        require(not unchanged.intersection(step["opened"]), "Unchanged content opened over SFTP")


def verify_retention_entries(entries, retained_paths):
    require(isinstance(entries, dict) and entries.keys() == retained_paths,
            "Retired stylesheet registry differs from the expected retained paths")
    for path, timestamp in entries.items():
        require(isinstance(timestamp, str), f"Invalid stylesheet retirement time: {path}")
        moment = datetime.fromisoformat(timestamp)
        require(moment.utcoffset() == timedelta(0) and moment.isoformat() == timestamp,
                f"Invalid stylesheet retirement time: {path}")


def verify_release(root, inventory, previous, commit, records):
    manifest = deploy.release_manifest(inventory, commit)
    require(not list(root.glob(".world-illustrated-stage-*")), "Staging files remain")
    retained = {path: previous[path] for path in previous.keys() - inventory.keys()
                if stylesheet.path_digest(path) is not None}
    expected = {**inventory, **retained, deploy.MANIFEST: deploy.digest(manifest),
                ".htaccess": deploy.digest(b"benchmark host config")}
    files = dict(deploy.regular_files(root))
    registry = files.pop(deploy.CSS_RETENTION, None)
    entries = json.loads(registry.read_bytes(), object_pairs_hook=deploy.unique_object) if registry else {}
    verify_retention_entries(entries, retained.keys())
    require(files.keys() == expected.keys(),
            f"Published inventory differs: missing={sorted(expected.keys() - files.keys())}, "
            f"unexpected={sorted(files.keys() - expected.keys())}")
    for path, digest in expected.items():
        require(checksum(files[path]) == digest, f"Published checksum differs: {path}")
    require(records.latest_status(records.record["id"])["state"] == "success", "Release record not verified")
    require(records.record["payload"]["manifest_sha256"] == deploy.digest(manifest), "Release record mismatch")
    return {"checked_public_files": len(inventory), "retained_stylesheets": sorted(retained),
            "manifest_sha256": deploy.digest(manifest)}


def archive_handoff(backup):
    started = time.monotonic()
    archive = backup.with_suffix(".zip")
    saved = backup.with_name("saved-backup")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for path, file in deploy.regular_files(backup):
            output.write(file, path)
    checksum = deploy.digest(archive.read_bytes())
    with zipfile.ZipFile(archive) as source:
        source.extractall(saved)
    finished = time.monotonic()
    return saved, {"seconds": finished - started, "measurement_window": [started, finished], "archive_bytes": archive.stat().st_size,
                   "archive_sha256": checksum}


def recovery_archive_name(size, scenario, number):
    return f"{size}-{scenario}-{number}.zip"


def verify_recovery_archive(archive, handoff, expected):
    """Authenticate the actual measured archive and every recovery member."""
    require(archive.is_file() and not archive.is_symlink() and archive.stat().st_nlink == 1,
            "Missing or invalid recovery handoff archive")
    with os.fdopen(os.open(archive, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
        info = os.fstat(file.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Missing or invalid recovery handoff archive")
        require(type(handoff.get("archive_bytes")) is int and handoff["archive_bytes"] > 0
                and handoff["archive_bytes"] == info.st_size
                and handoff.get("archive_sha256") == file_digest(file, "sha256").hexdigest(),
                "Recovery handoff archive identity differs from retained bytes")
        file.seek(0)
        with zipfile.ZipFile(file) as source:
            infos = source.infolist()
            require(len(infos) == len(expected) and {entry.filename for entry in infos} == expected.keys(),
                    "Recovery handoff archive inventory differs from authenticated fixture")
            for entry in infos:
                digest, size = expected[entry.filename]
                require(stat.S_ISREG(entry.external_attr >> 16) and entry.compress_type == zipfile.ZIP_DEFLATED
                        and entry.file_size == size, f"Invalid recovery handoff archive member: {entry.filename}")
                with source.open(entry) as member:
                    require(file_digest(member, "sha256").hexdigest() == digest,
                            f"Recovery handoff archive member differs from authenticated fixture: {entry.filename}")
        after = os.fstat(file.fileno())
        require((after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_nlink)
                == (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)
                and os.path.samestat(info, archive.lstat()),
                "Recovery handoff archive changed during verification")


def combine(steps):
    result = {"active_seconds": sum(step["active_seconds"] for step in steps), "files": steps[-1]["files"]}
    for field in ("phase_seconds", "sftp_operations", "sftp_bytes", "wire_requests"):
        total = Counter()
        for step in steps:
            total.update(step[field])
        result[field] = dict(total)
    return result


def reconcile_metrics(label, aggregate, steps, handoff=None):
    """Independently check the totals used in the report against all measured steps."""
    require(aggregate["files"] == steps[-1]["files"], f"{label} file classification differs from its final step")
    for field in ("sftp_operations", "wire_requests", "sftp_bytes", "phase_seconds"):
        keys = set().union(*(step[field].keys() for step in steps))
        require(aggregate[field].keys() == keys, f"{label} {field} aggregate differs from measured steps")
        for key in keys:
            values = [step[field].get(key, 0) for step in steps]
            if field == "phase_seconds":
                valid = all(math.isfinite(value) and value >= 0 for value in values)
                valid = valid and math.isclose(aggregate[field][key], math.fsum(values), rel_tol=1e-12, abs_tol=1e-9)
            else:
                valid = all(type(value) is int and value >= 0 for value in values)
                valid = valid and aggregate[field][key] == sum(values)
            require(valid, f"{label} {field} aggregate differs from measured steps: {key}")
    for step in steps:
        duration = step["active_seconds"]
        require(math.isfinite(duration) and duration >= 0 and math.fsum(step["phase_seconds"].values()) <= duration + 1e-9,
                f"Invalid measured step duration: {step['command']}")
    script_seconds = math.fsum(step["active_seconds"] for step in steps)
    expected_active = script_seconds
    if handoff is not None:
        require(math.isfinite(handoff) and handoff >= 0, "Invalid local artifact handoff duration")
        require(math.isclose(aggregate["script_seconds"], script_seconds, rel_tol=1e-12, abs_tol=1e-9),
                f"{label} script duration differs from measured steps")
        expected_active += handoff
    require(math.isclose(aggregate["active_seconds"], expected_active, rel_tol=1e-12, abs_tol=1e-9),
            f"{label} active duration differs from measured steps")


def verify_sample_metrics(sample):
    interrupted = sample["scenario"] == "interrupted"
    steps = sample["steps"]
    require([step["command"] for step in steps] == (["prepare", "publish", "restore"] if interrupted else ["prepare", "publish"]),
            "Unexpected benchmark operation steps")
    require([step["interrupted"] for step in steps] == ([False, True, False] if interrupted else [False, False]),
            "Unexpected interruption evidence in measured steps")
    for step in steps:
        observed = step["observed_client_operations"]
        require(all(type(count) is int and count > 0 for count in observed.values())
                and step["sftp_operations"] == observed,
                f"Reported SFTP client operations differ from independently observed calls: {step['command']}")
    delta = {key: len(sample["expected_delta"][key]) for key in ("added", "changed", "removed")}
    delta["unchanged"] = sample["public_files_before"] - delta["changed"] - delta["removed"]
    require(delta["unchanged"] >= 0 and delta["unchanged"] + delta["changed"] + delta["added"] == sample["public_files_after"],
            "Invalid benchmark file inventory totals")
    require(all(step["files"] == delta for step in steps[:2]), "Publication step classification differs from expected delta")
    reconcile_metrics("Publication", sample["publication"], steps[:2], sample["local_artifact_handoff"]["seconds"])
    require(("rollback" in sample) == interrupted, "Missing or unexpected recovery aggregate")
    if interrupted:
        recovery_delta = {**delta, "added": delta["removed"], "removed": delta["added"]}
        require(steps[2]["files"] == recovery_delta, "Recovery classification differs from expected delta")
        reconcile_metrics("Recovery", sample["rollback"], steps[2:])


def verify_operation_timings(step, *, active_css):
    """Reconcile timings with independent calls, phase attribution and durations."""
    tolerance = 1e-8

    def positive_duration(value):
        return type(value) in {int, float} and math.isfinite(value) and value > 0

    phase_seconds = step["phase_seconds"]
    other_seconds = step["active_seconds"] - math.fsum(phase_seconds.values())
    expected_counts = defaultdict(dict)
    expected_seconds = defaultdict(dict)
    observed_counts = step["observed_client_operations_by_phase"]
    observed_seconds = step["observed_client_seconds_by_phase"]
    require(observed_counts.keys() == observed_seconds.keys(), "Missing independent SFTP phase timing evidence")
    total = Counter()
    for phase, counts in observed_counts.items():
        require(counts and counts.keys() == observed_seconds[phase].keys()
                and all(type(count) is int and count > 0 for count in counts.values()), "Invalid observed SFTP phase counts")
        total.update(counts)
        expected_counts[phase]["sftp"] = counts
        expected_seconds[phase]["sftp"] = observed_seconds[phase]
    require(total == step["observed_client_operations"], "Independent SFTP phase counts differ from observed operations")
    channels = step.get("observed_sftp_channels", [])
    require(1 <= len(channels) <= SFTP_CHANNELS and (step["command"] == "publish" or len(channels) == 1),
            "Unexpected SFTP verification channel count")
    expected_counts["other"]["ssh"] = {"connect": 1, "open_sftp": len(channels)}
    expected_seconds["other"]["ssh"] = step["observed_ssh_seconds"]
    http_intervals = []
    for response in step["http_responses"]:
        start, end = response["observed_started_seconds"], response["observed_completed_seconds"]
        require(positive_duration(start) and positive_duration(end) and start < end <= step["active_seconds"],
                "Invalid independent HTTP timing interval")
        http_intervals.append((start, end))
    if http_intervals:
        expected_counts["verification"]["https"] = {"GET": len(http_intervals)}
        expected_seconds["verification"]["https"] = {"GET": math.fsum(end - start for start, end in http_intervals)}

    require(isinstance(step.get("operation_timings"), dict), "Missing operation timing evidence")
    timings = step["operation_timings"]
    require(timings.keys() == expected_counts.keys(), "Unexpected or missing operation timing phase")
    for phase, subsystems in timings.items():
        require(phase == "other" or phase in phase_seconds, "Unexpected timing phase")
        limit = other_seconds if phase == "other" else phase_seconds[phase]
        require(subsystems.keys() == expected_counts[phase].keys(), "Unexpected timing subsystem in phase")
        for subsystem, group in subsystems.items():
            serial = subsystem == "ssh" or (subsystem == "sftp" and len(channels) == 1)
            elapsed = group["elapsed_seconds"]
            operations = group["operations"]
            require(operations and positive_duration(elapsed) and elapsed <= limit + tolerance,
                    "Invalid subsystem elapsed duration")
            observed = expected_seconds[phase][subsystem]
            counts = expected_counts[phase][subsystem]
            require(operations.keys() == observed.keys() == counts.keys()
                    and {name: stats["count"] for name, stats in operations.items()} == counts,
                    f"Timed {subsystem.upper()} calls differ from observed operations in phase")
            for name, stats in operations.items():
                count, exceptions = stats["count"], stats["exceptions"]
                require(type(count) is int and count > 0 and type(exceptions) is int and 0 <= exceptions <= count,
                        "Invalid timed operation counts")
                durations = [stats[key] for key in ("min_seconds", "median_seconds", "p95_seconds", "max_seconds",
                                                     "elapsed_seconds", "sum_seconds")]
                minimum, _, _, maximum, operation_elapsed, total_seconds = durations
                require(all(positive_duration(value) for value in durations)
                        and all(left <= right + tolerance for left, right in zip(durations, durations[1:]))
                        and operation_elapsed <= elapsed + tolerance
                        and positive_duration(observed[name]) and observed[name] <= total_seconds + tolerance
                        and minimum * (count - 1) + maximum <= total_seconds + tolerance
                        and total_seconds <= maximum * (count - 1) + minimum + tolerance
                        and (count != 1 or abs(maximum - minimum) <= tolerance),
                        "Invalid timed operation durations")
                if serial:
                    require(math.isclose(operation_elapsed, total_seconds, rel_tol=0, abs_tol=tolerance),
                            "Serial operation duration differs from elapsed time")
            sum_elapsed = math.fsum(stats["elapsed_seconds"] for stats in operations.values())
            require(elapsed <= sum_elapsed + tolerance,
                    "Invalid subsystem elapsed duration")
            if serial:
                require(math.isclose(elapsed, sum_elapsed, rel_tol=0, abs_tol=tolerance),
                        "Serial subsystem duration differs from elapsed time")
            elif subsystem == "https":
                # The independently observed HTTP intervals are inside the
                # corresponding instrumented calls, including when they overlap.
                independent_elapsed = deploy.DeploymentMetrics.elapsed((start, end, False) for start, end in http_intervals)
                require(independent_elapsed <= operations["GET"]["elapsed_seconds"] + tolerance,
                        "HTTP elapsed time is shorter than observed response intervals")
    verify_timing_intervals(step, active_css=active_css)


def interval_union(intervals):
    """Recalculate wall time from ordered intervals without the deployment summary."""
    end = 0.0
    seconds = 0.0
    for start, finish, _ in sorted(intervals):
        seconds += max(0.0, finish - max(start, end))
        end = max(end, finish)
    return seconds


def sftp_events(channels):
    return Counter((phase, name, *event) for channel in channels
                   for phase, operations in channel.items() for name, events in operations.items() for event in events)


def verify_metadata_rename(name, paths, packet, uploads, affected, command):
    source, destination = paths
    require(source in uploads, "SFTP rename source is not a verified staged upload")
    event = uploads[source]
    role = event["role"]
    if name == "posix_rename":
        require(packet.get("extension") == "posix-rename@openssh.com", "Unexpected SFTP atomic overwrite extension")
    if role == "probe":
        require(name == "posix_rename" and destination == source.rsplit("/", 1)[0] + "/replacement"
                and destination in uploads and uploads[destination]["role"] == "replacement",
                "SFTP atomic overwrite probe differs from its verified private staging paths")
    elif role == "content":
        state = "before" if command == "restore" else "after"
        require(destination in affected and affected[destination][state] == event["sha256"]
                and name == ("rename" if stylesheet.path_digest(destination) is not None else "posix_rename"),
                "SFTP content rename differs from the verified release delta")
    elif role == "retention":
        require(destination == deploy.CSS_RETENTION, "SFTP retention rename does not target its registry")
    else:
        require((role, name, destination) in {("manifest", "posix_rename", deploy.MANIFEST),
                                             ("pending", "rename", deploy.PENDING)},
                "Unexpected SFTP control rename")
    return role == "probe"


def metadata_parent(path):
    parent = PurePosixPath(path).parent.as_posix()
    return "$root" if parent == "." else parent


def directory_guard_matches(events, path, operation):
    return (len(events) == 2 and [(event["operation"], event.get("metadata_paths")) for event in events]
            == [("lstat", [path]), ("normalize", [path])]
            and all(not event["interval"][2] and event["phase"] == operation["phase"]
                    and event["verification_pass"] == operation["verification_pass"] for event in events))


def existing_directory_lookup_matches(events, path, operation):
    return (len(events) == 3 and events[0]["operation"] == "normalize"
            and events[0]["metadata_paths"] == [path] and not events[0]["interval"][2]
            and events[0]["phase"] == operation["phase"] and events[0]["verification_pass"] == operation["verification_pass"]
            and directory_guard_matches(events[1:], path, operation))


def nested_read_prefix(calls, index):
    # A nested read resolves its existing parent, then performs an independent
    # immediate-parent check before looking up the file. A rename's destination
    # LSTAT alone is not evidence that the file was read and found absent.
    call = calls[index]
    parent = metadata_parent(call["metadata_paths"][0])
    prefix = calls[max(0, index - 5):index]
    return (len(prefix) == 5 and existing_directory_lookup_matches(prefix[:3], parent, call)
            and directory_guard_matches(prefix[3:], parent, call))


def file_guard_matches(events, path, operation, *, present):
    return (len(events) == 3 and directory_guard_matches(events[:2], metadata_parent(path), operation)
            and events[2]["operation"] == "lstat" and events[2]["metadata_paths"] == [path]
            and events[2]["phase"] == operation["phase"] and events[2]["verification_pass"] == operation["verification_pass"]
            and (not present or not events[2]["interval"][2]))


def verify_directory_guards(calls, modes, directories, protected_nested_paths):
    """Bind fresh canonical parent checks to the file or directory they protect."""
    def checked(events, path, operation):
        require(directory_guard_matches(events, path, operation),
                f"Missing fresh SFTP directory guard for {path} at {operation['operation']}")

    def checked_destination_lookup(index, path, operation):
        if path not in protected_nested_paths:
            return
        parent = metadata_parent(path)
        lookup = calls[max(0, index - 3):index]
        created = (len(lookup) == 3 and lookup[0]["operation"] == "mkdir"
                   and lookup[0]["metadata_paths"] == [parent] and not lookup[0]["interval"][2]
                   and lookup[0]["phase"] == operation["phase"] and lookup[0]["verification_pass"] == operation["verification_pass"]
                   and directory_guard_matches(lookup[1:], parent, operation))
        require(created or existing_directory_lookup_matches(lookup, parent, operation),
                f"Missing initial SFTP canonical directory lookup before mutation: {path}")

    mode_index = 0
    mode = None
    for index, call in enumerate(calls):
        name, path = call["operation"], call["path"]
        paths = call.get("metadata_paths", [])
        if name == "open":
            mode = modes[mode_index]
            mode_index += 1
            checked(calls[index - 2:index], metadata_parent(path), call)
            if mode == "rb":
                preceding = calls[index - 3:index - 2]
                require(preceding and preceding[0]["operation"] == "lstat" and preceding[0]["metadata_paths"] == [path]
                        and not preceding[0]["interval"][2] and preceding[0]["phase"] == call["phase"]
                        and preceding[0]["verification_pass"] == call["verification_pass"],
                        f"Missing successful SFTP file check before reading {path}")
                if path in protected_nested_paths:
                    require(nested_read_prefix(calls, index - 3),
                            f"Missing initial SFTP canonical directory lookup before reading: {path}")
        elif name == "close" and mode == "rb":
            checked(calls[index + 1:index + 3], metadata_parent(path), call)
            following = calls[index + 3:index + 4]
            require(following and following[0]["operation"] == "lstat" and following[0]["metadata_paths"] == [path]
                    and not following[0]["interval"][2] and following[0]["phase"] == call["phase"]
                    and following[0]["verification_pass"] == call["verification_pass"],
                    f"Missing fresh SFTP file check after reading {path}")
        elif name == "lstat" and paths[0] not in directories:
            checked(calls[index - 2:index], metadata_parent(paths[0]), call)
            if call["interval"][2] and paths[0] in protected_nested_paths:
                read_prefix = nested_read_prefix(calls, index)
                if read_prefix or call["verification_pass"]:
                    require(read_prefix and directory_guard_matches(calls[index + 1:index + 3], metadata_parent(paths[0]), call),
                            f"Missing fresh SFTP parent guard after nested file absence: {paths[0]}")
        elif name in {"rename", "posix_rename"}:
            source, destination = map(metadata_parent, paths)
            checked(calls[index - 2:index], destination, call)
            if source != destination:
                checked(calls[index - 4:index - 2], source, call)
            parents = 2 if source == destination else 4
            start = index - parents - 6
            leaf_checks = calls[max(0, start):index - parents]
            require(len(leaf_checks) == 6 and file_guard_matches(leaf_checks[:3], paths[0], call, present=True)
                    and file_guard_matches(leaf_checks[3:], paths[1], call, present=False),
                    f"Missing fresh SFTP source or target file check before rename: {paths[0]} -> {paths[1]}")
            checked_destination_lookup(start, paths[1], call)
        elif name in {"mkdir", "remove"}:
            checked(calls[index - 2:index], metadata_parent(paths[0]), call)
            if name == "mkdir":
                checked(calls[index + 1:index + 3], paths[0], call)
            else:
                require(file_guard_matches(calls[index - 5:index - 2], paths[0], call, present=True),
                        f"Missing fresh SFTP file check before removal: {paths[0]}")
                checked_destination_lookup(index - 5, paths[0], call)
        elif name == "rmdir":
            parents = (paths[0], metadata_parent(paths[0]))
            first = calls[index - 4:index - 2]
            second = calls[index - 2:index]
            if first and first[0].get("metadata_paths") == [parents[1]]:
                parents = parents[::-1]
            checked(first, parents[0], call)
            checked(second, parents[1], call)
        elif name == "listdir":
            checked(calls[index - 2:index], paths[0], call)
            checked(calls[index + 1:index + 3], paths[0], call)


def expected_live_mutations(affected, command, interrupted):
    """Derive the chronological live-file delta from the fixture, including the planned interruption."""
    def ordering(path, checksum):
        if path == deploy.MANIFEST:
            return 2, 0, path
        if path == "index.html":
            level = 4
        elif path in {"en/index.html", "ru/index.html"}:
            level = 3
        elif path.endswith(".html") and deploy.SECTION_FILE.fullmatch(path):
            level = 2
        elif path.endswith(".html"):
            level = 1
        else:
            level = 0
        return (1, -level, path) if checksum is None else (0, level, path)

    def mutations(updates):
        return [("remove" if checksum is None else "rename" if stylesheet.path_digest(path) is not None
                 else "posix_rename", path) for path, checksum in sorted(updates.items(), key=lambda item: ordering(*item))]

    if command == "prepare":
        return []
    updates = {path: states["after"] for path, states in affected.items() if states["before"] != states["after"]
               and (states["after"] is not None or stylesheet.path_digest(path) is None)}
    updates[deploy.MANIFEST] = "manifest"
    published = mutations(updates)
    if interrupted or command == "restore":
        fail_at = f"en/{GUIDE}/{GUIDE}.en.pdf"
        require(("posix_rename", fail_at) in published, "Missing planned live interruption path")
        published = published[:published.index(("posix_rename", fail_at)) + 1]
    if command == "restore":
        # The isolated interruption occurs before the manifest rename. The
        # rollback changes only the prefix actually installed before failure.
        return mutations({path: affected[path]["before"] for _, path in published})
    return published


def path_checks_in_window(channels, start, end, *, latest=False, protected_nested_paths=frozenset(), require_fast_directories=False):
    """Collect completed, guarded checks from a particular transaction boundary."""
    reads, missing, directories = {}, {}, {}

    def remember(checks, key, finished):
        select = max if latest else min
        checks[key] = select(checks.get(key, finished), finished)

    for channel in channels:
        calls = sorted(channel, key=lambda call: call["interval"][0])
        for index, call in enumerate(calls):
            first, last, failed = call["interval"]
            if first < start or last > end:
                continue
            if call["operation"] == "read" and not failed:
                # The native handle and directory-guard verifier checks the
                # surrounding open, close and parent/leaf checks. Bind the
                # complete protected read, including the final leaf LSTAT,
                # to this boundary rather than counting a read in isolation.
                before, after = calls[index - 6:index], calls[index + 1:index + 5]
                if (len(before) == 6 and len(after) == 4
                        and before[-1]["operation"] == "open" and before[-1]["path"] == call["path"]
                        and after[0]["operation"] == "close" and after[0]["path"] == call["path"]
                        and after[-1]["operation"] == "lstat" and after[-1]["metadata_paths"] == [call["path"]]
                        and all(not event["interval"][2] for event in before + after)
                        and start <= before[0]["interval"][0] and after[-1]["interval"][1] <= end):
                    if call["path"] in protected_nested_paths and (not nested_read_prefix(calls, index - 4)
                            or calls[index - 9]["interval"][0] < start):
                        continue
                    remember(reads, (call["path"], call["sha256"]), after[-1]["interval"][1])
            elif call["operation"] == "lstat":
                path, = call["metadata_paths"]
                if failed:
                    if path in protected_nested_paths:
                        after = calls[index + 1:index + 3]
                        if (not nested_read_prefix(calls, index)
                                or not directory_guard_matches(after, metadata_parent(path), call)
                                or calls[index - 5]["interval"][0] < start or after[-1]["interval"][1] > end):
                            continue
                        last = after[-1]["interval"][1]
                    elif path in {deploy.PENDING, deploy.OPERATION_LOCK, deploy.CSS_RETENTION}:
                        guard = calls[index - 2:index]
                        if not directory_guard_matches(guard, metadata_parent(path), call) or guard[0]["interval"][0] < start:
                            continue
                    remember(missing, path, last)
                elif stat.S_ISDIR(call["attributes_mode"]) and index + 1 < len(calls):
                    following = calls[index + 1]
                    if (following["operation"] == "normalize" and following["metadata_paths"] == [path]
                            and not following["interval"][2] and following["interval"][1] <= end):
                        if require_fast_directories and (not existing_directory_lookup_matches(calls[index - 1:index + 2], path, call)
                                or calls[index - 1]["interval"][0] < start):
                            continue
                        remember(directories, path, following["interval"][1])
    return reads, missing, directories


def absence_check_time(path, missing):
    candidates = [missing[item] for item in (path, *(parent.as_posix() for parent in PurePosixPath(path).parents))
                  if item in missing]
    return min(candidates) if candidates else None


def require_path_checks(expected, reads, missing, boundary):
    completed = []
    for path, digest in expected.items():
        finished = absence_check_time(path, missing) if digest is None else reads.get((path, digest))
        require(finished is not None, f"Missing {boundary} SFTP checksum or absence verification: {path}")
        completed.append(finished)
    return max(completed)


def pre_apply_state(step, sample):
    affected = sample["affected_checksums"]
    applied = {path for _, path in expected_live_mutations(affected, "publish", True)} if step["command"] == "restore" else set()
    expected = {path: states["after" if path in applied else "before"] for path, states in affected.items()
                if step["command"] != "prepare" or states["before"] != states["after"]}
    expected[deploy.MANIFEST] = sample["manifest_before_sha256"]
    return expected, applied


def require_directory_checks(expected, absent, directories, boundary, start):
    completed = [start]
    for path, present in expected.items():
        checked = directories.get(path) if present else absence_check_time(path, absent)
        require(checked is not None, f"Missing {boundary} SFTP directory verification: {path}")
        completed.append(checked)
    return max(completed)


def verify_expected_state_checks(step, sample, original_directories, start, end, protected_nested_paths, boundary,
                                 *, manifest_checked=False):
    expected, applied = pre_apply_state(step, sample)
    if manifest_checked:
        # prepare() reads the manifest before validating the retention registry.
        del expected[deploy.MANIFEST]
    reads, missing, _ = path_checks_in_window(step["wire_calls"], start, end, protected_nested_paths=protected_nested_paths)
    completed = require_path_checks(expected, reads, missing, boundary) if expected else start
    # verify_expected completes all independent file checks before checking the
    # directory inventory. Earlier directory walks during the reads cannot
    # substitute for this separate boundary.
    _, absent, directories = path_checks_in_window(step["wire_calls"], completed, end,
                                                  protected_nested_paths=protected_nested_paths,
                                                  require_fast_directories=bool(protected_nested_paths))
    newly_present = deploy.parent_directories(path for path in applied if expected[path] is not None)
    expected_directories = {path: existed or path in newly_present for path, existed in original_directories.items()}
    return require_directory_checks(expected_directories, absent, directories, boundary, completed)


def verify_primary_check(step, path, digest, start, end, boundary):
    """Require a fresh guarded control-file observation on the coordinator."""
    reads, missing, _ = path_checks_in_window([step["wire_calls"][0]], start, end)
    return require_path_checks({path: digest}, reads, missing, boundary)


def verify_recovery_authorization(step, sample, spans):
    # Recovery authorization reads the remote marker and manifest before
    # restore() independently checks the mixed state allowed by the marker.
    require(len(spans) == 2 and spans[0][1] <= spans[1][0], "Missing independent SFTP recovery authorization boundary")
    start, end = spans[0]
    start = verify_primary_check(step, deploy.PENDING, sample["transaction_marker_sha256"], start, end,
                                 "recovery authorization marker")
    verify_primary_check(step, deploy.MANIFEST, sample["manifest_before_sha256"], start, end,
                         "recovery authorization manifest")


def verify_pre_staging_checks(step, sample, original_directories, protected_nested_paths):
    # prepare() and the publish/restore preflight independently check the
    # pending state before checking the release files and directory inventory.
    spans = sorted((start, end) for phase, start, end in step["phase_intervals"] if phase == "preparation_backup")
    require(spans, "Missing SFTP pre-staging preparation boundary")
    if step["command"] == "restore":
        verify_recovery_authorization(step, sample, spans)
    start, end = spans[-1]
    if step["command"] != "prepare":
        creations = [call["interval"][0] for call in step["wire_calls"][0]
                     if call["operation"] == "mkdir" and call["metadata_paths"][0].startswith(".world-illustrated-stage-")]
        require(creations and end <= min(creations), "SFTP staging starts before pre-staging verification finishes")
    pending = sample["transaction_marker_sha256"] if step["command"] == "restore" else None
    checked = verify_primary_check(step, deploy.PENDING, pending, start, end, "transaction entry")
    preparing = step["command"] == "prepare"
    if preparing:
        checked = verify_primary_check(step, deploy.MANIFEST, sample["manifest_before_sha256"], checked, end,
                                       "prepare manifest")
    # All isolated fixtures start with no retention registry. Require its
    # own guarded observation before backing up or checking affected files.
    checked = verify_primary_check(step, deploy.CSS_RETENTION, None, checked, end, "pre-staging stylesheet registry")
    verify_expected_state_checks(step, sample, original_directories, checked, end, protected_nested_paths, "pre-staging",
                                 manifest_checked=preparing)


def verify_pre_record_checks(step, sample, start, end):
    """Require distinct pending/manifest checks around record authorization."""
    pending = sample["transaction_marker_sha256"] if step["command"] == "restore" else None
    start = verify_primary_check(step, deploy.PENDING, pending, start, end, "pre-record transaction gate")
    start = verify_primary_check(step, deploy.MANIFEST, sample["manifest_before_sha256"], start, end, "pre-record manifest")
    start = verify_primary_check(step, deploy.PENDING, pending, start, end, "pre-record pending marker")
    return verify_primary_check(step, deploy.PENDING, pending, start, end, "post-record transaction gate")


def verify_live_apply_checks(step, sample, pre_apply_completed, protected_nested_paths):
    """Require fresh serial file and active-CSS checks at each live mutation boundary."""
    affected = sample["affected_checksums"]
    expected, _ = pre_apply_state(step, sample)
    calls = sorted(step["wire_calls"][0], key=lambda call: call["interval"][0])
    channels = [calls]  # The mutation coordinator performs these checks itself.
    live = [call for call in calls if call["operation"] in {"rename", "posix_rename", "remove"}
            and call["metadata_paths"][-1] in expected]
    require(live, "Missing live SFTP mutation evidence")
    state = "before" if step["command"] == "restore" else "after"
    active_css = stylesheet.active_path(path for path, states in affected.items() if states[state] is not None)
    # Bind the checks to the authorized transaction after staging. A marker
    # read earlier in preparation (or before installing the marker) cannot
    # stand in for the check after installation or recovery authorization.
    start = pre_apply_completed
    if step["command"] == "publish":
        marker = next(call for call in calls if call["operation"] == "rename"
                      and call["metadata_paths"][-1] == deploy.PENDING)
        # Exclude rename()'s own source/destination leaf checks from the
        # transaction observations that must authorize installation.
        marker_index = calls.index(marker)
        require(marker_index >= 10, "Missing SFTP pre-record transaction boundary")
        verify_pre_record_checks(step, sample, start, calls[marker_index - 10]["interval"][0])
        start = marker["interval"][1]
    else:
        start = verify_pre_record_checks(step, sample, start, live[0]["interval"][0])
    reads, missing, _ = path_checks_in_window(channels, start, live[0]["interval"][0], latest=True)
    start = require_path_checks({deploy.PENDING: sample["transaction_marker_sha256"]}, reads, missing,
                                "durable transaction marker")
    # activate_stylesheets() independently verifies the current registry and
    # previous published manifest after marker authorization. The subsequent
    # per-file checks (including a live manifest check) must remain separate.
    start = verify_primary_check(step, deploy.CSS_RETENTION, None, start, live[0]["interval"][0], "stylesheet activation registry")
    start = verify_primary_check(step, deploy.MANIFEST, sample["manifest_before_sha256"], start, live[0]["interval"][0],
                                 "stylesheet activation manifest")
    active_mutation = next((call for call in live if call["metadata_paths"][-1] == active_css), None)
    active_checksum = affected[active_css][state]
    if active_mutation is None:
        reads, missing, _ = path_checks_in_window(channels, start, live[0]["interval"][0],
                                                protected_nested_paths=protected_nested_paths)
        start = require_path_checks({active_css: active_checksum}, reads, missing, "reused active stylesheet")

    for index, call in enumerate(live):
        path = call["metadata_paths"][-1]
        reads, missing, _ = path_checks_in_window(channels, start, call["interval"][0],
                                                protected_nested_paths=protected_nested_paths)
        require_path_checks({path: expected[path]}, reads, missing, "fresh live pre-mutation")
        start = call["interval"][1]
        if call is active_mutation:
            require(index + 1 < len(live), "Missing dependent live publication after new active stylesheet")
            reads, missing, _ = path_checks_in_window(channels, start, live[index + 1]["interval"][0],
                                                    protected_nested_paths=protected_nested_paths)
            start = require_path_checks({active_css: active_checksum}, reads, missing, "new active stylesheet")


def verify_restored_directory_checks(step, original_directories, protected_nested_paths, start, end):
    # Restore verifies the directory inventory again after private staging
    # and any restored directory cleanup, before public HTTPS verification.
    cleanup = [call["interval"][1] for call in step["wire_calls"][0]
               if call["operation"] == "rmdir" and call["phase"] == "staging_publish"]
    require(cleanup, "Missing SFTP restored directory cleanup boundary")
    start = max(start, *cleanup)
    require(start <= end, "Missing SFTP restored directory verification before public verification")
    _, absent, directories = path_checks_in_window([step["wire_calls"][0]], start, end,
                                                  require_fast_directories=bool(protected_nested_paths))
    require_directory_checks(original_directories, absent, directories, "restored before public", start)


def verify_post_apply_checks(step, sample, original_directories, protected_nested_paths):
    if step["command"] == "prepare" or step["interrupted"]:
        return
    spans = sorted((start, end) for phase, start, end in step["phase_intervals"] if phase == "verification")
    require(len(spans) == step["verification_pass"] == 3,
            "Missing first post-apply SFTP, public HTTPS or final SFTP verification boundary")
    reads, missing, _ = path_checks_in_window(step["wire_calls"], *spans[0], protected_nested_paths=protected_nested_paths)
    require_path_checks(step["required_final_checksums"], reads, missing, "first post-apply")
    if step["command"] == "restore":
        verify_restored_directory_checks(step, original_directories, protected_nested_paths, spans[0][1], spans[1][0])
    verify_primary_check(step, deploy.PENDING, sample["transaction_marker_sha256"], spans[1][1], spans[-1][0],
                         "transaction gate before final SFTP verification")
    reads, missing, _ = path_checks_in_window(step["wire_calls"], *spans[-1], protected_nested_paths=protected_nested_paths)
    completed = require_path_checks(step["required_final_checksums"], reads, missing, "final post-apply")
    # finish() validates all directories after the complete file set (including
    # peer reads). Directory walks within file reads cannot replace this pass.
    _, absent, directories = path_checks_in_window([step["wire_calls"][0]], completed, spans[-1][1],
                                                  require_fast_directories=bool(protected_nested_paths))
    expected = {path: True if step["command"] == "publish" else existed
                for path, existed in original_directories.items()}
    require_directory_checks(expected, absent, directories, "final post-apply", completed)


def verify_control_removal(calls, removal, expected_digest, boundary):
    # A complete guarded read must immediately precede remove_file's guarded
    # leaf and parent checks. Earlier reads cannot authorize this removal.
    path = removal["metadata_paths"][0]
    index = calls.index(removal)
    immediate = calls[max(0, index - 16):index]
    require(len(immediate) == 16 and immediate[6]["operation"] == "read" and immediate[6]["path"] == path
            and all(event["phase"] == removal["phase"] and not event["interval"][2] for event in immediate)
            and file_guard_matches(immediate[-5:-2], path, removal, present=True)
            and directory_guard_matches(immediate[-2:], metadata_parent(path), removal),
            f"Missing fresh SFTP {boundary} verification before removal")
    reads, missing, _ = path_checks_in_window([calls], immediate[0]["interval"][0], immediate[10]["interval"][1])
    require_path_checks({path: expected_digest}, reads, missing, f"{boundary} before removal")


def verify_retention_registry(calls, mutation, digest, staged_read_back):
    # The isolated CSS-change fixture starts without a registry. Verify the
    # independent absence check after staging, before the rename's own leaf
    # checks, then read the installed registry before continuing finalization.
    index = calls.index(mutation)
    before = calls[max(0, index - 13):index - 10]
    require(len(before) == 3 and file_guard_matches(before, deploy.CSS_RETENTION, mutation, present=False)
            and before[-1]["interval"][2] and before[0]["interval"][0] >= staged_read_back,
            "Missing fresh SFTP stylesheet registry absence verification before rename")
    after = calls[index + 1:index + 12]
    require(len(after) == 11 and after[6]["operation"] == "read" and after[6]["path"] == deploy.CSS_RETENTION
            and all(event["phase"] == mutation["phase"] and not event["interval"][2] for event in after),
            "Missing fresh SFTP stylesheet registry read-back after rename")
    reads, missing, _ = path_checks_in_window([calls], after[0]["interval"][0], after[-1]["interval"][1])
    require_path_checks({deploy.CSS_RETENTION: digest}, reads, missing, "stylesheet registry read-back after rename")


def verify_retention_transition(step, sample, calls, pending_removal, protected_nested_paths):
    spans = sorted((start, end) for phase, start, end in step["phase_intervals"] if phase == "finalization")
    require(spans, "Missing SFTP stylesheet retirement boundary")
    start, end = spans[0]
    index = calls.index(pending_removal)
    require(index >= 16, "Missing SFTP stylesheet retirement boundary")
    end = min(end, calls[index - 16]["interval"][0])
    # The initial registry lookup and retiring stylesheet read precede any
    # registry staging, and cannot borrow its later pre-rename absence check.
    creations = [call["interval"][0] for call in calls if call["operation"] == "mkdir"
                 and call["phase"] == "finalization"]
    if creations:
        end = min(end, *creations)
    start = verify_primary_check(step, deploy.CSS_RETENTION, None, start, end, "stylesheet retirement registry")
    state = "before" if step["command"] == "restore" else "after"
    retired = {path: stylesheet.path_digest(path) for path, states in sample["affected_checksums"].items()
               if states[state] is None and stylesheet.path_digest(path) is not None}
    if retired:
        reads, missing, _ = path_checks_in_window([calls], start, end, protected_nested_paths=protected_nested_paths)
        require_path_checks(retired, reads, missing, "stylesheet retirement checksum")


def verify_cleanup_authorization(step, sample, calls, pending_removal, lock_removal, lock_digest, registry_digest):
    # Cleanup runs after completing the transaction, under the same lock.
    # Its fresh checks cannot borrow the later lock-removal ownership read.
    index = calls.index(lock_removal)
    require(index >= 16, "Missing SFTP cleanup authorization boundary")
    start = pending_removal["interval"][1]
    end = calls[index - 16]["interval"][0]
    start = verify_primary_check(step, deploy.OPERATION_LOCK, lock_digest, start, end, "cleanup lock ownership")
    start = verify_primary_check(step, deploy.PENDING, None, start, end, "cleanup pending marker absence")
    manifest = sample["manifest_before_sha256"] if step["command"] == "restore" else sample["manifest_after_sha256"]
    start = verify_primary_check(step, deploy.MANIFEST, manifest, start, end, "cleanup active manifest")
    verify_primary_check(step, deploy.CSS_RETENTION, registry_digest, start, end, "cleanup stylesheet registry")


def verify_mutation_lifecycle(step, sample, original_directories, staged, protected_nested_paths):
    """Require the verified staging, marker, live mutation and cleanup lifecycle."""
    calls = sorted(step["wire_calls"][0], key=lambda call: call["interval"][0])
    command, interrupted = step["command"], step["interrupted"]
    affected = sample["affected_checksums"]
    pre_apply_window = None
    expected_live = expected_live_mutations(affected, command, interrupted)
    mutations = [call for call in calls if call["operation"] in {"mkdir", "rmdir", "remove", "rename", "posix_rename"}]
    live = [call for call in mutations if call["metadata_paths"][-1] in set(affected) | {deploy.MANIFEST}]
    require([(call["operation"], call["metadata_paths"][-1]) for call in live] == expected_live
            and all(call["phase"] == "staging_publish" for call in live),
            "SFTP live mutations differ from the ordered verified release delta")

    renames = [call for call in mutations if call["operation"] in {"rename", "posix_rename"}]
    sources = [call["metadata_paths"][0] for call in renames]
    require(len(sources) == len(set(sources)), "SFTP staged rename source was consumed twice")
    control = {role: [call for call in renames if staged[call["metadata_paths"][0]]["role"] == role]
               for role in ("probe", "pending", "retention")}
    require(len(control["probe"]) == int(command != "prepare")
            and len(control["pending"]) == int(command == "publish")
            and len(control["retention"]) == sum(event["role"] == "retention" for event in staged.values()),
            "SFTP transaction control mutations differ from the verified command")

    # Track actual, completed staged-file read-backs before consuming the file.
    opened_at, writes, read_backs = {}, {}, {}
    modes = iter(step["observed_sftp_open_modes"][0])
    mode = None
    for call in calls:
        if call["operation"] == "open":
            mode = next(modes)
            if mode == "xb+":
                opened_at[call["path"]] = call["interval"][0]
        elif call["operation"] == "close" and call["path"] in staged:
            path, finished = call["path"], call["interval"][1]
            if mode == "xb+":
                require(path not in writes, "SFTP staged file was created twice")
                writes[path] = finished
            elif path in writes:
                read_backs.setdefault(path, finished)
    require(staged.keys() == opened_at.keys() == writes.keys() == read_backs.keys(), "Missing completed SFTP staged-file read-back")
    require(all(read_backs[path] <= call["interval"][0] for call, path in zip(renames, sources, strict=True)),
            "SFTP rename precedes completed staged-file read-back")

    if control["probe"]:
        probe = control["probe"][0]
        main_uploads = [path for path, event in staged.items() if event["role"] in {"content", "manifest", "probe", "replacement"}]
        require(probe["phase"] == "staging_publish" and all(read_backs[path] <= probe["interval"][0] for path in main_uploads)
                and all(probe["interval"][1] <= call["interval"][0] for call in live + control["pending"]),
                "SFTP live mutation or marker precedes the verified atomic overwrite probe")
        main_paths = [path for path, event in staged.items() if event["role"] != "retention"]
        require(all(max(read_backs[path] for path in main_paths) <= call["interval"][0] for call in live + control["pending"]),
                "SFTP mutation precedes completion of private staging")
    if control["pending"]:
        marker = control["pending"][0]
        require(marker["phase"] == "staging_publish" and all(marker["interval"][1] <= call["interval"][0] for call in live),
                "SFTP live mutation precedes the durable transaction marker")
    if command != "prepare":
        pending = next(path for path, event in staged.items() if event["role"] == "pending")
        # The pending marker is the last private staged file. The next live
        # mutation (or marker install) must follow the complete pre-apply check.
        close_index = next(index for index, call in enumerate(calls) if call["operation"] == "close"
                           and call["path"] == pending and call["interval"][1] == read_backs[pending])
        start = calls[close_index + 3]["interval"][1]
        live_directories = [call for call in mutations if call["operation"] in {"mkdir", "rmdir"}
                            and call["metadata_paths"][0] in original_directories]
        end = min(call["interval"][0] for call in live + control["pending"] + live_directories)
        pre_apply_window = (start, end)
    require(all(call["phase"] == "finalization" and call["operation"] == "rename" for call in control["retention"]),
            "SFTP stylesheet registry mutation is outside finalization")
    for call in control["retention"]:
        source = call["metadata_paths"][0]
        verify_retention_registry(calls, call, staged[source]["sha256"], read_backs[source])

    removals = [call for call in mutations if call["operation"] == "remove"]
    expected_removals = (set(staged) - set(sources)) | {path for name, path in expected_live if name == "remove"}
    if command != "prepare" and not interrupted:
        expected_removals.add(deploy.PENDING)
    require(Counter(call["metadata_paths"][0] for call in removals) == Counter(expected_removals),
            "SFTP removals differ from verified cleanup and release delta")
    for call in removals:
        path = call["metadata_paths"][0]
        if path in staged:
            phase = "preparation_backup" if command == "prepare" else "other" if path == deploy.OPERATION_LOCK else "staging_publish"
            require(call["phase"] == phase and read_backs[path] <= call["interval"][0]
                    and all(item["interval"][1] <= call["interval"][0] for item in live),
                    "SFTP staged cleanup or operation-lock release is out of order")
        elif path == deploy.PENDING:
            require(call["phase"] == "finalization" and all(item["interval"][1] <= call["interval"][0]
                    for item in live + control["retention"]), "SFTP pending marker removed before finalization")
            verify_control_removal(calls, call, sample["transaction_marker_sha256"], "pending marker checksum")
    require(mutations[-1]["metadata_paths"] == [deploy.OPERATION_LOCK] and mutations[-1]["operation"] == "remove"
            and all(read_backs[deploy.OPERATION_LOCK] <= call["interval"][0] for call in mutations),
            "SFTP operation lock does not bracket the mutation lifecycle")
    lock_digest = staged[deploy.OPERATION_LOCK]["sha256"]
    verify_control_removal(calls, mutations[-1], lock_digest, "operation-lock ownership")
    if command != "prepare" and not interrupted:
        marker_removal = next(call for call in removals if call["metadata_paths"] == [deploy.PENDING])
        verify_retention_transition(step, sample, calls, marker_removal, protected_nested_paths)
        registry_digest = next((event["sha256"] for event in staged.values() if event["role"] == "retention"), None)
        verify_cleanup_authorization(step, sample, calls, marker_removal, mutations[-1], lock_digest, registry_digest)

    staging_dirs = {metadata_parent(path): event["role"] for path, event in staged.items() if event["role"] != "lock"}
    public_dirs = {path for path in deploy.parent_directories(path for name, path in expected_live if name != "remove")
                   if original_directories.get(path) is False}
    removed_dirs = set()
    if command == "restore":
        removed_dirs = {path for path in deploy.parent_directories(path for name, path in expected_live_mutations(affected, "publish", True)
                        if name != "remove") if original_directories.get(path) is False}
    mkdirs = [call for call in mutations if call["operation"] == "mkdir"]
    rmdirs = [call for call in mutations if call["operation"] == "rmdir"]
    require(Counter(call["metadata_paths"][0] for call in mkdirs) == Counter(set(staging_dirs) | public_dirs)
            and Counter(call["metadata_paths"][0] for call in rmdirs) == Counter(set(staging_dirs) | removed_dirs),
            "SFTP directory mutations differ from the verified directory inventory")
    for directory, role in staging_dirs.items():
        creation = next(call for call in mkdirs if call["metadata_paths"] == [directory])
        cleanup = next(call for call in rmdirs if call["metadata_paths"] == [directory])
        phase = "finalization" if role == "retention" else "staging_publish"
        paths = {path for path in staged if metadata_parent(path) == directory}
        require(creation["phase"] == cleanup["phase"] == phase and all(creation["interval"][1] <= opened_at[path]
                for path in paths) and all(call["interval"][1] <= cleanup["interval"][0]
                for call in removals + renames if call["metadata_paths"][0] in paths),
                "SFTP private staging directory lifecycle differs from its verified files")
    for call in mkdirs + rmdirs:
        path = call["metadata_paths"][0]
        if path not in staging_dirs:
            require(call["phase"] == "staging_publish" and (command == "restore" or control["pending"][0]["interval"][1] <= call["interval"][0]),
                    "SFTP live directory mutation precedes the transaction marker")
            if call["operation"] == "mkdir":
                require(all(call["interval"][1] <= item["interval"][0] for item in live
                            if path in deploy.parent_directories([item["metadata_paths"][-1]])),
                        "SFTP live file mutation precedes its directory creation")
            else:
                require(all(item["interval"][1] <= call["interval"][0] for item in live),
                        "SFTP live directory cleanup precedes recovery mutations")
    return pre_apply_window


def verify_wire_evidence(step, sample, original_directories, protected_nested_paths):
    """Reconcile completed protocol requests with native calls, file handles and payloads."""
    affected = sample["affected_checksums"]
    channels = step["observed_sftp_channels"]
    calls_by_channel = step.get("wire_calls")
    require(isinstance(calls_by_channel, list) and len(calls_by_channel) == len(channels),
            "Missing per-channel SFTP protocol evidence")
    single = {"lstat": ("lstat", "attrs"), "normalize": ("realpath", "name"), "open": ("open", "handle"),
              "close": ("close", "status"), "chmod": ("fsetstat", "status"), "mkdir": ("mkdir", "status"),
              "rmdir": ("rmdir", "status"), "remove": ("remove", "status"), "rename": ("rename", "status"),
              "posix_rename": ("extended", "status")}
    requests, uploads, downloads = Counter(), Counter(), Counter()
    staged = {event["path"]: event for event in step["verified_uploads"]}
    private_dirs = {metadata_parent(path) for path in staged if path != deploy.OPERATION_LOCK}
    created_dirs = {call["metadata_paths"][0] for channel in calls_by_channel for call in channel
                    if call["operation"] == "mkdir"}
    files = set(affected) | set(staged) | {deploy.MANIFEST, deploy.PENDING, deploy.OPERATION_LOCK, deploy.CSS_RETENTION}
    directories = deploy.parent_directories(files) | {"$root"}
    verification_spans = sorted((start, end) for phase, start, end in step["phase_intervals"] if phase == "verification")
    opened = set()
    final_reads, absences = Counter(), Counter()
    probe_renames = 0
    for channel_index, (channel, calls, modes) in enumerate(zip(channels, calls_by_channel, step["observed_sftp_open_modes"], strict=True)):
        native = Counter((phase, name, *event) for phase, operations in channel.items()
                         for name, events in operations.items() for event in events)
        observed = Counter()
        handle, mode = None, None
        handle_operations = Counter()
        mode_index, request_id = 0, 0
        for call in sorted(calls, key=lambda entry: entry["interval"][0]):
            phase, name, scope, path = (call[key] for key in ("phase", "operation", "scope", "path"))
            start, end, failed = call["interval"]
            observed[phase, name, start, end, failed] += 1
            number = call["verification_pass"]
            require(type(number) is int and (1 <= number <= step["verification_pass"] if phase == "verification" else number == 0),
                    "Invalid SFTP protocol verification pass")
            if number:
                left, right = verification_spans[number - 1]
                require(left - 1e-8 <= start and end <= right + 1e-8, "SFTP protocol call is outside its verification pass")
            metadata_paths = call.get("metadata_paths", [])
            if name in {"open", "close", "read", "write", "chmod"}:
                require(not metadata_paths and path in step["expected_downloads"] and scope == step["expected_downloads"][path]["scope"],
                        "SFTP protocol file path or scope differs from the verified workload")
                if name == "open":
                    require(handle is None and not failed and mode_index < len(modes), "Unexpected SFTP file open")
                    mode = modes[mode_index]
                    mode_index += 1
                    handle = path
                    handle_operations.clear()
                    opened.add(path)
                else:
                    require(handle == path and (name == "close" or mode == ("rb" if name == "read" else "xb+")),
                            "SFTP protocol call differs from the open file handle")
                    if name == "close":
                        expected = {"read": 1} if mode == "rb" else {"write": 1, "chmod": 1}
                        require(handle_operations == Counter(expected), "Incomplete SFTP file-handle operation sequence")
                        handle, mode = None, None
                    else:
                        handle_operations[name] += 1
            else:
                require(path is None and scope == "metadata" and name in SFTP_METADATA_CALL_PATHS
                        and isinstance(metadata_paths, list) and len(metadata_paths) == SFTP_METADATA_CALL_PATHS[name]
                        and all(isinstance(item, str) and (item in files or item in directories
                                or (item == "$home" and name == "normalize")) for item in metadata_paths),
                        "Invalid or unrelated SFTP metadata paths for the verified workload")
            packets = call["packets"]
            payload = 0
            previous_end = start
            for packet in packets:
                request_id += 1
                first, last = packet["started"], packet["completed"]
                size = packet["bytes"]
                require(type(packet["id"]) is int and packet["id"] == request_id and packet["scope"] == scope
                        and type(first) in {int, float} and type(last) in {int, float} and previous_end <= first < last <= end
                        and type(size) is int and 0 <= size <= SFTP_WRITE_CHUNK,
                        "Invalid or out-of-sequence SFTP protocol request evidence")
                previous_end = last
                require(packet["response"] != "status" or (type(packet.get("status")) is int and packet["status"] >= 0),
                        "Invalid SFTP protocol response status")
                require(packet.get("path") == path, "SFTP protocol packet uses a different file path or handle")
                require(packet.get("metadata_paths", []) == metadata_paths,
                        "SFTP protocol metadata paths differ from the native call")
                if name in {"read", "write"}:
                    requested = packet.get("requested_bytes")
                    require(type(packet.get("offset")) is int and packet["offset"] == payload and type(requested) is int
                            and (requested == SFTP_READ_CHUNK if name == "read" else requested == size),
                            "SFTP protocol transfer offset or request size differs from the native call")
                requests[scope + ":" + packet["name"]] += 1
                payload += size
            if name in single:
                request, response = single[name]
                require(len(packets) == 1 and packets[0]["name"] == request and payload == 0,
                        "SFTP protocol packet count differs from the native call")
                packet = packets[0]
                if failed:
                    require(name in {"lstat", "normalize"} and call.get("errno") == errno.ENOENT
                            and packet["response"] == "status" and packet.get("status") == SFTP_NO_SUCH_FILE,
                            "SFTP protocol failure cannot establish absence or a successful mutation")
                    if name == "lstat" and number:
                        absences[channel_index, metadata_paths[0], number, start, end] += 1
                else:
                    require("errno" not in call and packet["response"] == response and (response != "status" or packet["status"] == 0),
                            "SFTP protocol response differs from the native call")
                    if name == "normalize":
                        require(call.get("canonical_path") == packet.get("canonical_path") == metadata_paths[0],
                                "SFTP REALPATH differs from the validated directory identity")
                    elif name == "lstat":
                        mode_value = call.get("attributes_mode")
                        require(type(mode_value) is int and packet.get("attributes_mode") == mode_value
                                and (stat.S_ISDIR(mode_value) if metadata_paths[0] in directories else stat.S_ISREG(mode_value)),
                                "SFTP LSTAT type differs from the verified file or real directory")
                        target = metadata_paths[0]
                        if target in private_dirs:
                            require(stat.S_IMODE(mode_value) == 0o700, f"Unexpected SFTP private staging directory permissions: {target}")
                        elif target in staged:
                            require(stat.S_IMODE(mode_value) == 0o644, f"Unexpected SFTP staged file permissions: {target}")
                        elif target in created_dirs:
                            require(stat.S_IMODE(mode_value) == 0o755, f"Unexpected SFTP created public directory permissions: {target}")
                    elif name in {"mkdir", "rmdir"}:
                        require(metadata_paths[0] in directories - {"$root"}, "SFTP directory mutation escapes the workload")
                    elif name == "remove":
                        require(metadata_paths[0] in files - {deploy.MANIFEST}, "SFTP removal is outside the verified workload")
                    elif name in {"rename", "posix_rename"}:
                        probe_renames += verify_metadata_rename(name, metadata_paths, packet, staged, affected, step["command"])
            elif name == "read":
                require(not failed and packets and all(packet["name"] == "read" for packet in packets)
                        and all(packet["response"] == "data" and packet["bytes"] > 0 for packet in packets[:-1])
                        and packets[-1]["response"] == "status" and packets[-1]["status"] == 1 and packets[-1]["bytes"] == 0,
                        "Incomplete SFTP read request or EOF evidence")
                require([packet["bytes"] for packet in packets] == [min(SFTP_READ_CHUNK, payload - offset)
                        for offset in range(0, payload, SFTP_READ_CHUNK)] + [0], "SFTP read packet sizes differ from the transferred file")
                digest = call.get("sha256")
                require(isinstance(digest, str) and deploy.DIGEST.fullmatch(digest), "Missing native SFTP read checksum")
                downloads[path, scope, number, payload, digest] += 1
                if number:
                    final_reads[channel_index, path, number, start, end, payload, digest] += 1
            elif name == "write":
                require(not failed and all(packet["name"] == "write" and packet["response"] == "status"
                        and packet["status"] == 0 and packet["bytes"] > 0 for packet in packets),
                        "Invalid SFTP write request evidence")
                require([packet["bytes"] for packet in packets] == [min(SFTP_WRITE_CHUNK, payload - offset)
                        for offset in range(0, payload, SFTP_WRITE_CHUNK)], "SFTP write packet sizes differ from the transferred file")
                uploads[path, scope, payload] += 1
            else:
                require(name == "listdir" and not failed and payload == 0 and len(packets) >= 3
                        and metadata_paths[0] in directories and packets[0]["name"] == "opendir" and packets[0]["response"] == "handle"
                        and all(packet["name"] == "readdir" and packet["response"] == "name" for packet in packets[1:-2])
                        and packets[-2]["name"] == "readdir" and packets[-2]["response"] == "status" and packets[-2]["status"] == SFTP_EOF
                        and packets[-1]["name"] == "close" and packets[-1]["response"] == "status" and packets[-1]["status"] == 0,
                        "Unexpected SFTP protocol operation")
        require(observed == native and handle is None and mode_index == len(modes),
                "SFTP protocol calls differ from independently observed native calls")
    require(requests and requests == step["wire_requests"], "SFTP protocol request counts differ from packet evidence")
    require(uploads == Counter((event["path"], event["scope"], event["bytes"]) for event in step["verified_uploads"])
            and downloads == Counter((event["path"], event["scope"], event["verification_pass"], event["bytes"], event["sha256"])
                                     for event in step["verified_downloads"]) and opened == set(step["opened"]),
            "SFTP protocol transfers differ from verified file evidence")
    require(final_reads == Counter((event["channel"], event["path"], event["verification_pass"],
                                    *event["interval"][:2], event["bytes"], event["sha256"]) for event in step["sftp_verification_evidence"]
                                   if event["operation"] == "read"),
            "SFTP protocol reads differ from timestamped verification evidence")
    require(absences == Counter((event["channel"], event["path"], event["verification_pass"], *event["interval"][:2])
                                 for event in step["sftp_verification_evidence"] if event["operation"] == "lstat"),
            "SFTP NO_SUCH_FILE paths differ from timestamped absence evidence")
    require(probe_renames == int(step["command"] != "prepare"), "Missing successful SFTP atomic overwrite probe")
    pre_apply_window = verify_mutation_lifecycle(step, sample, original_directories, staged, protected_nested_paths)
    for calls, modes in zip(calls_by_channel, step["observed_sftp_open_modes"], strict=True):
        verify_directory_guards(sorted(calls, key=lambda call: call["interval"][0]), modes, directories, protected_nested_paths)
    return pre_apply_window


def verify_sftp_file_state(sample, original_directories):
    """Reconcile each completed native operation with the authenticated chronological file state."""
    affected = sample["affected_checksums"]
    contents = {path: states["before"] for path, states in affected.items() if states["before"] is not None}
    contents[deploy.MANIFEST] = sample["manifest_before_sha256"]
    directories = {"$root"} | {path for path, existed in original_directories.items() if existed}
    directories.update(deploy.parent_directories(contents))
    known_files = set(affected) | {deploy.MANIFEST, deploy.PENDING, deploy.OPERATION_LOCK, deploy.CSS_RETENTION}
    empty_digest = deploy.digest(b"")
    for step in sample["steps"]:
        uploads = {event["path"]: event["sha256"] for event in step["verified_uploads"]}
        known_files.update(uploads)
        events = []
        for index, (calls, modes) in enumerate(zip(step["wire_calls"], step["observed_sftp_open_modes"], strict=True)):
            open_modes = iter(modes)
            for call in sorted(calls, key=lambda entry: entry["interval"][0]):
                events.append((call["interval"][1], index, call, next(open_modes) if call["operation"] == "open" else None))

        handles = {}
        for _, channel, call, mode in sorted(events, key=lambda event: event[:2]):
            name, path = call["operation"], call["path"]
            paths = call.get("metadata_paths", [])
            if name == "lstat":
                target = paths[0]
                present = target in contents if target in known_files else target in directories
                require(present == (not call["interval"][2]), f"SFTP LSTAT status contradicts chronological path state: {target}")
            elif name == "open":
                require(metadata_parent(path) in directories, f"SFTP file open has no existing parent: {path}")
                if mode == "xb+":
                    require(path not in contents, f"SFTP exclusive create contradicts chronological file state: {path}")
                    contents[path] = empty_digest
                else:
                    require(path in contents, f"SFTP read open contradicts chronological file state: {path}")
                handles[channel] = path
            elif name == "read":
                require(path in contents and call["sha256"] == contents[path],
                        f"SFTP read checksum contradicts chronological file state: {path}")
            elif name == "write":
                require(path in contents and path in uploads, f"SFTP write contradicts chronological staged-file state: {path}")
                contents[path] = uploads[path]
            elif name == "close":
                require(path in contents and handles.pop(channel) == path, f"SFTP close contradicts chronological file state: {path}")
            elif name == "chmod":
                require(path in contents, f"SFTP chmod contradicts chronological file state: {path}")
            elif name in {"rename", "posix_rename"}:
                source, destination = paths
                require(source in contents and source not in handles.values() and destination not in handles.values()
                        and metadata_parent(source) in directories and metadata_parent(destination) in directories
                        and (name == "posix_rename" or destination not in contents),
                        "SFTP rename contradicts chronological file state")
                contents[destination] = contents.pop(source)
            elif name == "remove":
                target = paths[0]
                require(target in contents and target not in handles.values(), f"SFTP remove contradicts chronological file state: {target}")
                del contents[target]
            elif name == "mkdir":
                target = paths[0]
                require(target not in directories and metadata_parent(target) in directories,
                        f"SFTP mkdir contradicts chronological directory state: {target}")
                directories.add(target)
            elif name == "rmdir":
                target = paths[0]
                require(target in directories and not any(metadata_parent(item) == target for item in contents.keys() | directories),
                        f"SFTP rmdir contradicts chronological directory state: {target}")
                directories.remove(target)
            elif name == "listdir":
                require(paths[0] in directories, "SFTP directory listing contradicts chronological directory state")

        require(not handles and deploy.OPERATION_LOCK not in contents
                and not any(path.startswith(".world-illustrated-stage-") for path in contents.keys() | directories),
                "Chronological SFTP state retains open handles, staging or operation lock")
        state = "before" if step["command"] in {"prepare", "restore"} else "after"
        if step["interrupted"]:
            require(contents.get(deploy.MANIFEST) == sample["manifest_before_sha256"]
                    and contents.get(deploy.PENDING) == sample["transaction_marker_sha256"],
                    "Interrupted chronological SFTP state differs from the durable transaction")
        else:
            expected = {path: states[state] for path, states in affected.items()}
            if state == "after":
                expected.update({path: states["before"] for path, states in affected.items()
                                 if states["after"] is None and stylesheet.path_digest(path) is not None})
            require(deploy.PENDING not in contents and contents.get(deploy.MANIFEST) == sample[f"manifest_{state}_sha256"]
                    and all(contents.get(path) == digest for path, digest in expected.items()),
                    "Final chronological SFTP file state differs from the verified release")


def verify_sample_wire_evidence(sample, original_directories):
    protected_nested_paths = {path for path in sample["affected_checksums"] if "/" in path}
    if checksum(Path(deploy.__file__)) == PRE_OPTIMIZATION_DEPLOY_SHA256:
        protected_nested_paths.clear()
    windows = [verify_wire_evidence(step, sample, original_directories, protected_nested_paths) for step in sample["steps"]]
    verify_sftp_file_state(sample, original_directories)
    for step, window in zip(sample["steps"], windows, strict=True):
        verify_pre_staging_checks(step, sample, original_directories, protected_nested_paths)
        if window is not None:
            completed = verify_expected_state_checks(step, sample, original_directories, *window,
                                                     protected_nested_paths, "post-staging pre-mutation")
            verify_live_apply_checks(step, sample, completed, protected_nested_paths)
        verify_post_apply_checks(step, sample, original_directories, protected_nested_paths)


def verify_sftp_channels(step, channels, tolerance):
    """Match measured calls to native calls on the same serial SFTP channel."""
    instrumented = step.get("instrumented_sftp_channels", [])
    modes = step.get("observed_sftp_open_modes", [])
    require(len(channels) == len(instrumented) == len(modes), "Missing per-channel SFTP timing or open-mode evidence")
    read_operations = {"lstat", "normalize", "open", "read", "close"}
    for native, measured in zip(channels, instrumented, strict=True):
        require(native.keys() == measured.keys(), "SFTP channel timing phases differ")
        for phase, operations in native.items():
            require(operations.keys() == measured[phase].keys(), "SFTP channel operation names differ")
            for name, events in operations.items():
                recorded = measured[phase][name]
                require(len(events) == len(recorded) and all(
                    outer[0] - tolerance <= inner[0] and inner[1] <= outer[1] + tolerance and outer[2] == inner[2]
                    for outer, inner in zip(sorted(recorded), sorted(events), strict=True)),
                    "SFTP channel measured call differs from independently observed call")

    for view in (channels, instrumented):
        primary_mutations, peer_events = [], []
        for index, channel in enumerate(view):
            serial_events, opens = [], []
            for operations in channel.values():
                for name, events in operations.items():
                    serial_events.extend(events)
                    if index:
                        require(name in read_operations, "Unexpected operation on a read-only SFTP channel")
                        peer_events.extend(events)
                    elif name not in read_operations:
                        primary_mutations.extend(events)
                    if name == "open":
                        opens.extend(events)
            require(len(modes[index]) == len(opens) and all(mode in {"rb", "xb+"} for mode in modes[index]),
                    "Invalid SFTP channel open-mode evidence")
            if index:
                require(all(mode == "rb" for mode in modes[index]), "Unexpected write open on a read-only SFTP channel")
            else:
                primary_mutations.extend(event for event, mode in zip(sorted(opens), modes[index], strict=True)
                                         if mode != "rb")
            require(math.isclose(interval_union(serial_events),
                                 math.fsum(end - start for start, end, _ in serial_events),
                                 abs_tol=tolerance, rel_tol=0), "Overlapping operations on one SFTP channel")
        require(all(end <= start2 + tolerance or end2 <= start + tolerance
                    for start, end, _ in peer_events for start2, end2, _ in primary_mutations),
                "SFTP verification overlaps a primary mutation")

    require(sftp_events(channels) == sftp_events([step["observed_client_intervals_by_phase"]]),
            "SFTP channel intervals differ from independently observed calls")
    recorded = {phase: subsystems["sftp"] for phase, subsystems in step["operation_intervals"].items() if "sftp" in subsystems}
    require(sftp_events(instrumented) == sftp_events([recorded]),
            "SFTP channel intervals differ from measured calls")


def verify_sftp_verification_order(step, channels, tolerance):
    """Bind read/absence evidence and HTTP requests to consecutive verification spans."""
    spans = sorted((start, end) for phase, start, end in step["phase_intervals"] if phase == "verification")
    require(len(spans) == step["verification_pass"] and all(left[1] <= right[0] + tolerance
            for left, right in zip(spans, spans[1:])), "Invalid chronological verification passes")

    def in_pass(event, number):
        return (type(number) is int and 1 <= number <= len(spans)
                and spans[number - 1][0] - tolerance <= event[0] and event[1] <= spans[number - 1][1] + tolerance)

    native = Counter((index, name, *event) for index, channel in enumerate(channels)
                     for name, events in channel.get("verification", {}).items()
                     for event in events if name == "read" or (name == "lstat" and event[2]))
    reads, missing, observed = Counter(), set(), Counter()
    require(isinstance(step.get("sftp_verification_evidence"), list), "Missing chronological SFTP verification evidence")
    for item in step["sftp_verification_evidence"]:
        name, number, event = item["operation"], item["verification_pass"], item["interval"]
        require(in_pass(event, number), "SFTP verification evidence is outside its chronological pass")
        observed[item["channel"], name, *event] += 1
        if name == "read":
            require(not event[2], "Failed SFTP read cannot verify content")
            reads[item["path"], item["sha256"], item["bytes"], number] += 1
        else:
            require(name == "lstat" and event[2], "Invalid SFTP absence evidence")
            missing.add((item["path"], number))
    require(observed == native, "SFTP verification evidence differs from native calls")
    downloads = Counter((item["path"], item["sha256"], item["bytes"], item["verification_pass"])
                        for item in step.get("verified_downloads", []) if item["verification_pass"])
    require(reads == downloads, "SFTP verification reads differ from timestamped native evidence")
    require(missing == {(item["path"], item["verification_pass"]) for item in step["missing_paths"]},
            "SFTP absence evidence differs from timestamped native calls")
    if step["http_responses"]:
        http_events = step["operation_intervals"]["verification"]["https"]["GET"]
        number = len(spans) - 1
        require(number > 0 and all(in_pass(event, number) for event in http_events)
                and all(in_pass((response["observed_started_seconds"], response["observed_completed_seconds"]),
                                response["verification_pass"]) and response["verification_pass"] == number
                        for response in step["http_responses"]),
                "Public HTTPS checks must finish before the final SFTP verification pass")
        finalization = [(start, end) for phase, start, end in step["phase_intervals"] if phase == "finalization"]
        require(finalization and all(spans[-1][1] <= start + tolerance for start, _ in finalization),
                "Finalization must follow the final SFTP verification pass")


def exclusive_phase_windows(step, tolerance):
    """Turn the recorded nested phase spans into disjoint innermost windows."""
    active = step["active_seconds"]
    phases = step["phase_seconds"]
    spans = step["phase_intervals"]
    for phase, start, end in spans:
        require(phase in phases and math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= active,
                "Invalid recorded phase interval")
    stack = []
    for phase, start, end in sorted(spans, key=lambda span: (span[1], -span[2])):
        while stack and start >= stack[-1][2]:
            stack.pop()
        require(not stack or end <= stack[-1][2], "Crossing phase intervals")
        stack.append((phase, start, end))

    points = sorted({0.0, active, *(point for _, start, end in spans for point in (start, end))})
    windows = defaultdict(list)
    for start, end in zip(points, points[1:]):
        enclosing = [span for span in spans if span[1] <= start and end <= span[2]]
        phase = min(enclosing, key=lambda span: span[2] - span[1])[0] if enclosing else "other"
        if windows[phase] and windows[phase][-1][1] == start:
            windows[phase][-1] = (windows[phase][-1][0], end)
        else:
            windows[phase].append((start, end))
    for phase, seconds in phases.items():
        observed = math.fsum(end - start for start, end in windows[phase])
        require(math.isclose(observed, seconds, rel_tol=0, abs_tol=tolerance), "Recorded phase intervals differ from phase duration")
    return windows


def verify_timing_intervals(step, *, active_css):
    """Independently recompute distribution statistics and operation chronology."""
    tolerance = 1e-8
    active = step["active_seconds"]
    windows = exclusive_phase_windows(step, tolerance)
    timings = step["operation_timings"]
    raw = step["operation_intervals"]
    channels = step.get("observed_sftp_channels", [])
    require(raw.keys() == timings.keys(), "Missing recorded operation intervals")
    independent = defaultdict(dict)
    for phase, operations in step["observed_client_intervals_by_phase"].items():
        independent[phase]["sftp"] = operations
    independent["other"]["ssh"] = step["observed_ssh_intervals"]
    responses = step["http_responses"]
    if responses:
        independent["verification"]["https"] = {"GET": [
            [r["observed_started_seconds"], r["observed_completed_seconds"], False] for r in responses]}
    require(independent.keys() == raw.keys(), "Missing independent operation intervals")

    def valid(events, phase):
        require(events, "Missing recorded operation intervals")
        for start, end, failed in events:
            require(type(failed) is bool and type(start) in {int, float} and type(end) in {int, float}
                    and math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= active
                    and any(left - tolerance <= start and end <= right + tolerance for left, right in windows[phase]),
                    "Operation interval is outside its measured phase")

    def contains(outer, inner):
        return outer[0] - tolerance <= inner[0] and inner[1] <= outer[1] + tolerance and outer[2] == inner[2]

    def match_intervals(events, observed, concurrent):
        require(len(events) == len(observed), "Recorded intervals differ from independently observed call count")
        if not concurrent:
            require(all(contains(outer, inner) for outer, inner in zip(sorted(events), sorted(observed))),
                    "Serial operation interval differs from independently observed call")
            return
        # A concurrent worker can be descheduled between its timing start and
        # the native I/O call. Match containment, not identical start order.
        remaining = list(events)
        for inner in sorted(observed):
            matches = [outer for outer in remaining if contains(outer, inner)]
            require(matches, "Concurrent timing interval differs from independently observed response")
            remaining.remove(min(matches, key=lambda event: event[1]))

    def match_http_stages(events):
        response_groups = http_verification_groups(responses, active_css)
        observed_groups = [[[response["observed_started_seconds"], response["observed_completed_seconds"], False]
                            for response in group] for group in response_groups]
        verify_http_stage_order(observed_groups, "Observed HTTP intervals")
        # The successful protocol has disjoint stages with known call counts.
        # Partition the measured intervals by chronological start and match
        # containment within each stage. A global match alone could hide a
        # measured affected-path call overlapping the gate or a manifest.
        ordered = sorted(events)
        recorded_groups = []
        offset = 0
        for group in observed_groups:
            recorded_groups.append(ordered[offset:offset + len(group)])
            offset += len(group)
        require(offset == len(ordered), "Recorded intervals differ from independently observed call count")
        verify_http_stage_order(recorded_groups, "Instrumented HTTP intervals")
        for recorded_group, observed_group in zip(recorded_groups, observed_groups, strict=True):
            match_intervals(recorded_group, observed_group, concurrent=True)

    for phase, subsystems in raw.items():
        require(subsystems.keys() == timings[phase].keys() == independent[phase].keys(), "Unexpected operation interval subsystem")
        phase_events = []
        subsystem_wall = []
        for subsystem, operations in subsystems.items():
            serial = subsystem == "ssh" or (subsystem == "sftp" and len(channels) == 1)
            group = timings[phase][subsystem]
            require(operations.keys() == group["operations"].keys() == independent[phase][subsystem].keys(),
                    "Unexpected operation interval names")
            subsystem_events = []
            for name, events in operations.items():
                native = independent[phase][subsystem][name]
                valid(events, phase)
                valid(native, phase)
                if subsystem == "https":
                    match_http_stages(events)
                else:
                    match_intervals(events, native, concurrent=not serial)
                durations = sorted(end - start for start, end, _ in events)
                stats = group["operations"][name]
                expected = {"count": len(events), "exceptions": sum(failed for _, _, failed in events),
                            "min_seconds": durations[0], "median_seconds": statistics.median(durations),
                            "p95_seconds": durations[math.ceil(0.95 * len(durations)) - 1], "max_seconds": durations[-1],
                            "sum_seconds": math.fsum(durations), "elapsed_seconds": interval_union(events)}
                require(all(math.isclose(stats[key], value, rel_tol=0, abs_tol=tolerance) for key, value in expected.items()),
                        "Operation statistics differ from recorded individual intervals")
                native_seconds = math.fsum(end - start for start, end, _ in native)
                if subsystem == "sftp":
                    observed_seconds = step["observed_client_seconds_by_phase"][phase][name]
                elif subsystem == "ssh":
                    observed_seconds = step["observed_ssh_seconds"][name]
                else:
                    observed_seconds = native_seconds
                require(math.isclose(native_seconds, observed_seconds, rel_tol=0, abs_tol=tolerance),
                        "Independent duration totals differ from recorded intervals")
                subsystem_events.extend(events)
            wall = interval_union(subsystem_events)
            require(math.isclose(wall, group["elapsed_seconds"], rel_tol=0, abs_tol=tolerance),
                    "Subsystem elapsed time differs from recorded intervals")
            if serial:
                require(math.isclose(wall, math.fsum(end - start for start, end, _ in subsystem_events),
                                     rel_tol=0, abs_tol=tolerance), "Overlapping serial operation intervals")
            phase_events.extend(subsystem_events)
            subsystem_wall.append(wall)
        require(math.isclose(interval_union(phase_events), math.fsum(subsystem_wall), rel_tol=0, abs_tol=tolerance),
                "SFTP, SSH and HTTP subsystem intervals overlap")

    # Phase membership and non-overlap alone allow two consistently shifted
    # sets of intervals to describe operations before the connection existed.
    # One authenticated SSH transport opens every SFTP channel before any of
    # its SFTP operations. Each channel observes its own serial calls.
    ssh = raw["other"]["ssh"]
    connect, sessions = ssh["connect"][0], ssh["open_sftp"]
    require(len(channels) == len(sessions) <= SFTP_CHANNELS,
            "SFTP channel count differs from observed session setup")
    require(len(channels) == 1 or (step["command"] == "publish" and "observed_sftp_open_modes" in step),
            "Unexpected multi-channel SFTP operation or missing open-mode evidence")
    require(not connect[2] and all(not session[2] and connect[1] <= session[0] + tolerance for session in sessions),
            "SSH connection must succeed before opening the SFTP session")
    require(all(max(session[1] for session in sessions) <= event[0] + tolerance for subsystems in raw.values()
                for subsystem, operations in subsystems.items() if subsystem != "ssh"
                for events in operations.values() for event in events),
            "SFTP session must be open before SFTP and HTTPS operations")
    verify_sftp_channels(step, channels, tolerance)
    verify_sftp_verification_order(step, channels, tolerance)

    if responses:
        http_events = raw["verification"]["https"]["GET"]
        verify_http_concurrency(((start, end) for start, end, _ in http_events), "Instrumented HTTP intervals")
        http_start = min(event[0] for event in http_events)
        staging_calls = [event for phase in ("preparation_backup", "staging_publish")
                         for events in raw.get(phase, {}).get("sftp", {}).values() for event in events]
        require(staging_calls and max(event[1] for event in staging_calls) <= http_start + tolerance,
                "Preparation and staging SFTP operations must precede public HTTPS verification")


def scenario_commit(commit, size, scenario, number):
    return sha1(f"benchmark:{commit}:{size}:{scenario}:{number}".encode()).hexdigest()


def sample(ssh, base, target, before, after, commit, scenario, size, number, backup, archive_path):
    root = ssh.home / deploy.DOCUMENT_ROOT
    if root.exists():
        shutil.rmtree(root)
    clone_tree(base, root)
    manifest = deploy.release_manifest(before, commit)
    (root / deploy.MANIFEST).write_bytes(manifest)
    (root / ".htaccess").write_bytes(b"benchmark host config")
    records = LocalRecords(commit, manifest)
    # Check the physically seeded release before starting either timer.
    verify_release(root, before, before, commit, records)
    target_commit = scenario_commit(commit, size, scenario, number)
    target_manifest = deploy.release_manifest(after, target_commit)
    digest = deploy.digest(target_manifest)
    with public_server(root) as http:
        prepared = measure(ssh, http, "prepare", lambda remote: integrity.prepare_release(
            records, remote, target, backup, target_commit, digest, "100", "1"))
        verify_uploads(prepared, before, before)
        verify_downloads(prepared, before, after, [manifest])
        backup_metrics = verify_backup(backup, before, after)
        saved, handoff = archive_handoff(backup)
        require(verify_backup(saved, before, after) == backup_metrics, "Saved recovery artifact differs")
        # Retain exactly the archive passed to the recovery handoff. Copying
        # review evidence is outside the measured archive and command intervals.
        with archive_path.open("xb") as output, backup.with_suffix(".zip").open("rb") as source:
            shutil.copyfileobj(source, output)
        plan, _ = deploy.load_backup(saved)
        marker = deploy.transaction_marker(plan)
        fail_at = f"en/{GUIDE}/{GUIDE}.en.pdf" if scenario == "interrupted" else None
        published = measure(ssh, http, "publish", lambda remote: integrity.publish_release(
            records, remote, target, saved, target_commit, digest), fail_at=fail_at)
        steps = [prepared, published]
        retention = (root / deploy.CSS_RETENTION).read_bytes() if scenario == "css" else None
        verify_uploads(published, before, after, manifest=target_manifest, marker=marker, retention=retention)
        verify_downloads(published, before, after, [manifest, target_manifest], marker=marker, retention=retention)
        verify_opened(steps, before, after)
        publication = combine(steps)
        publication["script_seconds"] = publication["active_seconds"]
        publication["active_seconds"] += handoff["seconds"]
        outcome = {"scenario": scenario, "materials": size, "repeat": number,
                   "target_commit": target_commit, "backup": backup_metrics,
                   "public_files_before": len(before), "public_files_after": len(after),
                   "public_bytes_before": sum((base / path).stat().st_size for path in before),
                   "public_bytes_after": sum((target / path).stat().st_size for path in after),
                   "manifest_before_bytes": len(manifest), "manifest_after_bytes": len(target_manifest),
                   "manifest_before_sha256": deploy.digest(manifest), "manifest_after_sha256": digest,
                   "transaction_marker_sha256": deploy.digest(marker),
                   "active_stylesheets": sorted({stylesheet.active_path(before), stylesheet.active_path(after)}),
                   "affected_checksums": affected_checksums(before, after),
                   "canonical_checksums": canonical_checksums(before, after),
                   "steps": steps, "publication": publication, "local_artifact_handoff": handoff}
        if fail_at is not None:
            require((root / deploy.PENDING).read_bytes() == deploy.transaction_marker(plan), "Missing pending marker")
            require(deploy.digest((root / fail_at).read_bytes()) == after[fail_at], "No live mutation before interruption")
            require((root / deploy.MANIFEST).read_bytes() == manifest, "Manifest changed before interruption")
            require(records.latest_status(records.record["id"]) is None, "Interrupted release marked successful")
            restored = measure(ssh, http, "restore", lambda remote: integrity.restore_release(records, remote, saved))
            verify_uploads(restored, after, before, manifest=manifest, marker=marker)
            verify_downloads(restored, after, before, [target_manifest, manifest], marker=marker)
            verify_opened([restored], before, after)
            outcome["verified_release"] = verify_release(root, before, after, commit, records)
            outcome["rollback"] = combine([restored])
            outcome["steps"].append(restored)
        else:
            outcome["verified_release"] = verify_release(root, after, before, target_commit, records)
    verify_publication_evidence(outcome)
    verify_sample_operation_timings(outcome)
    verify_sample_wire_evidence(outcome, plan["directories"])
    outcome["verified"] = True
    shutil.rmtree(saved)
    backup.with_suffix(".zip").unlink()
    return outcome


def scenarios(base, directory, size, selected):
    if "repeat" in selected:
        yield "repeat", base, base, size
    for name in ("single-file", "single-nested-file", "guide-update", "guide-update-large", "guide-add", "css"):
        if name in {"guide-add", "css"} and size != 15:
            continue
        needed_for_recovery = size == 15 and name == "guide-update" and "interrupted" in selected
        needed_for_delete = size == 15 and name == "guide-add" and "guide-delete" in selected
        if name not in selected and not needed_for_recovery and not needed_for_delete:
            continue
        target = directory / name
        clone_tree(base, target)
        if name == "single-file":
            path = target / "robots.txt"
            replace_file(path, path.read_bytes() + b"\n# benchmark\n")
        elif name == "single-nested-file":
            path = target / NESTED_FILE
            comment = b"\n<!-- " + b"benchmark nested-file update".ljust(NESTED_GROWTH_BYTES - 11) + b" -->\n"
            replace_file(path, path.read_bytes() + comment)
        elif name == "guide-update":
            update_guide(target, GUIDE)
        elif name == "guide-update-large":
            update_guide(target, LARGE_GUIDE)
        elif name == "guide-add":
            add_guides(target, [(ADDED_GUIDE, GUIDE)])
        else:
            change_css(target)
        if name in selected:
            yield name, base, target, size
        if size == 15 and name == "guide-add" and "guide-delete" in selected:
            yield "guide-delete", target, base, size + 1
        if size == 15 and name == "guide-update" and "interrupted" in selected:
            yield "interrupted", base, target, size
        shutil.rmtree(target)


def expected_release_sample(before_site, after_site, before, after, before_fixture, after_fixture,
                            commit, scenario, size, number, delta):
    """Derive release and recovery identities from verified local fixture files."""
    target_commit = scenario_commit(commit, size, scenario, number)
    previous_manifest = deploy.release_manifest(before, commit)
    target_manifest = deploy.release_manifest(after, target_commit)
    previous_hash, target_hash = map(deploy.digest, (previous_manifest, target_manifest))
    paths = before.keys() | after.keys()
    schema = deploy.RETAINED_CSS_SCHEMA if any(stylesheet.path_digest(path) is not None for path in paths) else deploy.DELTA_SCHEMA
    plan = {"schema": schema, "commit": target_commit, "run_id": "100", "run_attempt": "1",
            "before": {path: before.get(path) for path in paths} | {deploy.MANIFEST: previous_hash},
            "after": {path: after.get(path) for path in paths} | {deploy.MANIFEST: target_hash}}
    plan["directories"] = {path: (before_site / path).is_dir()
                           for path in deploy.parent_directories(deploy.affected_paths(plan))}
    backup_paths = delta["changed"] + delta["removed"]
    marker = deploy.transaction_marker(plan)
    lengths = {digest: (site / path).stat().st_size
               for site, inventory in ((before_site, before), (after_site, after)) for path, digest in inventory.items()}
    for data in (previous_manifest, target_manifest, marker, b""):
        lengths[deploy.digest(data)] = len(data)
    expected = {"target_commit": target_commit, "manifest_before_sha256": previous_hash, "manifest_after_sha256": target_hash,
            "manifest_before_bytes": len(previous_manifest), "manifest_after_bytes": len(target_manifest),
            "transaction_marker_sha256": deploy.digest(marker),
            "canonical_checksums": canonical_checksums(before, after), "affected_checksums": affected_checksums(before, after),
            "active_stylesheets": sorted({stylesheet.active_path(before), stylesheet.active_path(after)}),
            "expected_delta": delta,
            "expected_content_uploaded": sum((after_site / path).stat().st_size for path in delta["added"] + delta["changed"]),
            "public_files_before": len(before), "public_files_after": len(after),
            "public_bytes_before": before_fixture["bytes"], "public_bytes_after": after_fixture["bytes"],
            "fixture_before": before_fixture, "fixture_after": after_fixture,
            "backup": {"files": len(backup_paths) + 1,
                       "content_bytes": sum((before_site / path).stat().st_size for path in backup_paths),
                       "metadata_bytes": len(previous_manifest) + len(target_manifest) + len(deploy.json_bytes(plan))}}
    backup_files = {f"files/{path}": (before[path], (before_site / path).stat().st_size) for path in backup_paths}
    for path, data in ((f"files/{deploy.MANIFEST}", previous_manifest), ("manifest-after.json", target_manifest),
                       ("plan.json", deploy.json_bytes(plan))):
        backup_files[path] = (deploy.digest(data), len(data))
    return expected, lengths, backup_files


def verify_source_workloads(report, args, source, inventory, templates):
    """Rebuild each requested fixture on the host without trusting worker manifests."""
    source_fixture = verified_fixture_size(source, inventory)
    source_guide_bytes = {slug: sum(path.stat().st_size for path in guide_paths(source, slug)) for slug in templates}
    require(report.get("source_fixture") == source_fixture and report.get("source_guide_bytes") == source_guide_bytes,
            "Worker source fixture inventory differs from authenticated inputs")
    samples = {(sample["materials"], sample["scenario"], sample["repeat"]): sample for sample in report["samples"]}
    archives = recovery_archive_directory(args.output, report["benchmark_run_id"])
    require(archives.is_dir() and not archives.is_symlink()
            and {entry.name for entry in archives.iterdir()} == {recovery_archive_name(*key) for key in samples},
            "Recovery handoff archive directory differs from the benchmark matrix")
    payload_sizes = {}
    selected = args.scenarios if args.scenarios is not None else ALL_SCENARIOS
    for size in args.sizes:
        # Only one collection and one scenario clone need to exist at a time.
        # The host also applies the independent fixture verifiers used by the
        # worker, so generator mistakes cannot silently become expectations.
        with tempfile.TemporaryDirectory(prefix="expected-fixture-", dir=source.parent) as temporary:
            directory = Path(temporary)
            base = directory / "base"
            clone_tree(source, base)
            additions = [(f"benchmark-{index:04d}", templates[index % len(templates)]) for index in range(size - len(templates))]
            if additions:
                add_guides(base, additions)
            slugs = set(templates) | {slug for slug, _ in additions}
            base_inventory = checksum_inventory(base)
            verify_scaled_collection(source, base, inventory, base_inventory, templates, size)
            inventories = {base: base_inventory}
            fixtures = {base: verified_fixture_size(base, base_inventory)}
            for scenario, before_site, after_site, count in scenarios(base, directory, size, selected):
                for site in (before_site, after_site):
                    if site not in inventories:
                        inventories[site] = checksum_inventory(site)
                        fixtures[site] = verified_fixture_size(site, inventories[site])
                before, after = inventories[before_site], inventories[after_site]
                delta = verify_scenario(before_site, after_site, before, after, scenario, slugs)
                for number in range(1, args.repeats + 1):
                    expected, lengths, backup_files = expected_release_sample(before_site, after_site, before, after, fixtures[before_site],
                                                                fixtures[after_site], args.commit, scenario, count, number, delta)
                    key = (count, scenario, number)
                    observed = samples.pop(key)
                    for field, value in expected.items():
                        require(observed.get(field) == value,
                                f"Worker {field} differs from authenticated fixture: {count} {scenario} repeat {number}")
                    verify_recovery_archive(archives / recovery_archive_name(*key), observed["local_artifact_handoff"], backup_files)
                    if "rollback" in observed:
                        recovery_bytes = sum((before_site / path).stat().st_size for path in delta["removed"] + delta["changed"])
                        require(observed["rollback"]["sftp_bytes"]["content_uploaded"] == recovery_bytes,
                                "Worker recovery upload differs from authenticated fixture")
                    retained = {path for path in before.keys() - after.keys() if stylesheet.path_digest(path) is not None}
                    # The recovery plan snapshots parents of changed paths.
                    # An unchanged active stylesheet still needs its checksum
                    # checked but does not add a directory to that plan.
                    directories = {path: (before_site / path).is_dir() for path in
                                   deploy.parent_directories(delta["added"] + delta["changed"] + delta["removed"])}
                    payload_sizes[key] = (lengths, retained, directories)
    require(not samples, "Worker samples differ from reconstructed fixture matrix")
    return payload_sizes


def verify_sample_payload_sizes(sample, lengths, retained_paths):
    """Reconcile every completed payload with its independently established hash and length."""
    for step in sample["steps"]:
        dynamic = step.get("dynamic_control_payloads")
        expected_roles = {"lock", "retention"} if retained_paths and step["command"] == "publish" else {"lock"}
        require(isinstance(dynamic, dict) and dynamic.keys() == expected_roles,
                "Missing or unexpected dynamic control payloads")
        step_lengths = dict(lengths)
        for role, text in dynamic.items():
            require(isinstance(text, str), "Invalid dynamic control payload")
            data = text.encode("utf-8")
            if role == "lock":
                verify_lock_payload(data)
            else:
                entries = json.loads(data, object_pairs_hook=deploy.unique_object)
                verify_retention_entries(entries, retained_paths)
                require(data == deploy.json_bytes(entries), "Invalid canonical retention registry payload")
            digest = deploy.digest(data)
            uploaded = [event for event in step["verified_uploads"] if event["role"] == role]
            require(len(uploaded) == 1 and uploaded[0]["sha256"] == digest,
                    f"Dynamic control payload differs from SFTP upload: {role}")
            step_lengths[digest] = len(data)

        events = [*step["verified_uploads"], *step["verified_downloads"],
                  *(event for event in step["sftp_verification_evidence"] if event["operation"] == "read"),
                  *(event for event in step["http_responses"] if event["status"] == 200)]
        for event in events:
            digest, size = event["sha256"], event["bytes"]
            require(digest in step_lengths and type(size) is int and size == step_lengths[digest],
                    f"Measured payload length differs from verified bytes: {event['path']}")


def latency(ssh):
    window_start = time.monotonic()
    reading_intervals = []
    with ssh.connect(ObservedMetrics()) as remote:
        for _ in range(CALIBRATION_SAMPLES):
            started = time.monotonic()
            remote.sftp.lstat(str(remote.root))
            reading_intervals.append([started, time.monotonic()])
        # Separately probe sustained SFTP file payload transfer in each direction.
        probe = remote.root / ".benchmark-network-probe"
        data = bytes(CALIBRATION_BYTES)
        try:
            started = time.monotonic()
            with remote.sftp.open(str(probe), "wb") as handle:
                handle.write(data)
            upload_interval = [started, time.monotonic()]
            started = time.monotonic()
            with remote.sftp.open(str(probe), "rb") as handle:
                observed = handle.read()
            download_interval = [started, time.monotonic()]
            require(observed == data, "SFTP calibration payload differs")
            uploaded = remote.sftp.wire_write_bytes
            downloaded = sum(remote.sftp.wire_reads.values())
            require(uploaded == downloaded == CALIBRATION_BYTES and not remote.sftp.read_requests,
                    "SFTP calibration wire payload sizes differ")
        finally:
            remote.sftp.remove(str(probe))
    window_end = time.monotonic()
    readings = [end - start for start, end in reading_intervals]
    return {"samples": len(readings), "readings_seconds": readings, "median_seconds": statistics.median(readings),
            "measurement_window": [window_start, window_end], "reading_intervals": reading_intervals,
            "upload_interval": upload_interval, "download_interval": download_interval,
            "probe_bytes": len(data), "upload_seconds": upload_interval[1] - upload_interval[0],
            "download_seconds": download_interval[1] - download_interval[0],
            "wire_uploaded_bytes": uploaded, "wire_downloaded_bytes": downloaded, "probe_sha256": deploy.digest(observed),
            "min_seconds": min(readings), "max_seconds": max(readings)}


def measurement_window(value):
    require(isinstance(value, list) and len(value) == 2
            and all(type(moment) in {int, float} and math.isfinite(moment) for moment in value)
            and 0 <= value[0] < value[1], "Invalid monotonic measurement window")
    return value


def queue_totals(stats):
    totals = [stats[0].get(key) for key in ("bytes", "packets")]
    require(all(type(total) is int and total >= 0 for total in totals), "Missing or invalid network queue counters")
    return totals


def verify_calibration(calibration, requested, profile):
    require(isinstance(calibration, dict), "Missing SFTP network calibration")
    readings = calibration.get("readings_seconds", [])
    require(isinstance(readings, list) and len(readings) == calibration.get("samples") == CALIBRATION_SAMPLES
            and all(type(value) in {int, float} and math.isfinite(value) and value > 0 for value in readings),
            "Invalid SFTP calibration observations")
    require(all(calibration.get(key) == value for key, value in
                (("min_seconds", min(readings)), ("median_seconds", statistics.median(readings)), ("max_seconds", max(readings)))),
            "SFTP calibration statistics differ from individual observations")
    require(all(type(calibration.get(key)) in {int, float} and math.isfinite(calibration[key]) and calibration[key] > 0
                for key in ("upload_seconds", "download_seconds")) and
            all(calibration.get(key) == CALIBRATION_BYTES for key in ("probe_bytes", "wire_uploaded_bytes", "wire_downloaded_bytes"))
            and calibration.get("probe_sha256") == deploy.digest(bytes(CALIBRATION_BYTES)),
            "Invalid SFTP calibration payload or transfer timings")
    window = measurement_window(calibration.get("measurement_window"))
    intervals = calibration.get("reading_intervals", [])
    require(isinstance(intervals, list) and len(intervals) == CALIBRATION_SAMPLES,
            "Missing individual SFTP calibration intervals")
    intervals = [measurement_window(interval) for interval in intervals +
                 [calibration.get("upload_interval"), calibration.get("download_interval")]]
    require(window[0] <= intervals[0][0] and intervals[-1][1] <= window[1]
            and all(left[1] <= right[0] for left, right in zip(intervals, intervals[1:])),
            "SFTP calibration intervals are out of sequence or outside the measurement window")
    durations = [end - start for start, end in intervals]
    require(all(math.isclose(actual, recorded, rel_tol=0, abs_tol=1e-8) for actual, recorded in
                zip(durations, readings + [calibration["upload_seconds"], calibration["download_seconds"]], strict=True)),
            "SFTP calibration durations differ from their measured intervals")
    for key in ("qdisc_before", "qdisc_after"):
        require(key in calibration, "Missing SFTP calibration queue evidence")
        verify_qdisc(requested, profile, calibration[key])
    before_bytes, before_packets = queue_totals(calibration["qdisc_before"])
    after_bytes, after_packets = queue_totals(calibration["qdisc_after"])
    if requested != "loopback":
        delay, rate = NETWORK_PROFILES[requested]
        # Allow one millisecond for timer granularity; neither a round trip
        # nor the actual probe payload can bypass the configured shaping.
        require(min(readings) >= 2 * delay / 1000 - 0.001
                and min(durations[-2:]) >= CALIBRATION_BYTES * 8 / (rate * 1_000_000) - 0.001,
                "SFTP calibration contradicts the configured latency or transfer rate")
        require(after_bytes - before_bytes >= 2 * CALIBRATION_BYTES and after_packets > before_packets,
                "SFTP calibration queue counters did not account for both probe transfers")


def verify_shared_transfer_rate(transfers, rate):
    """Check every enclosing window of overlapping payloads on one shaped queue."""
    groups = []
    right = -1.0
    for event in sorted(transfers):
        start, end, _ = event
        if start > right:
            groups.append([])
            right = end
        else:
            right = max(right, end)
        groups[-1].append(event)
    bytes_per_second = rate * 1_000_000 / 8
    for group in groups:
        if len(group) < 2:
            continue
        # A long overlapping component can contain a shorter overloaded
        # window. For each possible left edge, accumulate only transfers
        # entirely contained by each successive right edge. Disjoint groups
        # cannot introduce a tighter bound than their individual windows.
        by_end = sorted(group, key=lambda event: event[1])
        for left in {event[0] for event in group}:
            payload, count = 0, 0
            for start, end, size in by_end:
                if start < left:
                    continue
                payload += size
                count += 1
                if count > 1:
                    require(end - left >= payload / bytes_per_second - 0.001,
                            f"Concurrent SFTP/HTTP transfers contradict the configured shared transfer rate: "
                            f"{payload} B in {end - left:.6f}s")


def verify_sample_measurement(sample, window, requested):
    steps = sample["steps"]
    # Measured work excludes local fixture/audit gaps. Bind each deployment
    # command and the archive handoff to their own absolute monotonic interval
    # rather than permitting an arbitrary shorter sum inside the sample window.
    previous_end = window[0]
    for measurement, duration_key in ((steps[0], "active_seconds"), (sample["local_artifact_handoff"], "seconds"),
                                      *((step, "active_seconds") for step in steps[1:])):
        started, finished = measurement_window(measurement.get("measurement_window"))
        require(previous_end <= started and finished <= window[1],
                "Deployment command or artifact handoff is outside its chronological sample window")
        require(math.isclose(finished - started, measurement[duration_key], rel_tol=0, abs_tol=1e-8),
                "Measured duration differs from the absolute command or handoff interval")
        previous_end = finished

    if requested == "loopback":
        return
    delay, rate = NETWORK_PROFILES[requested]
    minimum_round_trip = 2 * delay / 1000 - 0.001
    # These SFTP operations each perform a synchronous protocol request. A
    # buffered read/write may do local work, so it has no per-call RTT floor.
    synchronous = {"lstat", "normalize", "open", "close", "chmod", "mkdir", "rmdir", "rename", "posix_rename", "remove"}
    for step in steps:
        transfers = []
        for operations in step["observed_client_intervals_by_phase"].values():
            for name in synchronous.intersection(operations):
                require(all(end - start >= minimum_round_trip for start, end, _ in operations[name]),
                        f"Measured synchronous SFTP {name} contradicts the configured round-trip latency")
        for name, events in step["observed_ssh_intervals"].items():
            require(all(end - start >= minimum_round_trip for start, end, _ in events),
                    f"Measured SSH {name} contradicts the configured round-trip latency")
        require(all(response["observed_completed_seconds"] - response["observed_started_seconds"] >= minimum_round_trip
                    for response in step["http_responses"]), "Measured public HTTP request contradicts the configured round-trip latency")
        for channel in step["wire_calls"]:
            for call in channel:
                for packet in call["packets"]:
                    lower_bound = max(minimum_round_trip, packet["bytes"] * 8 / (rate * 1_000_000) - 0.001)
                    require(packet["completed"] - packet["started"] >= lower_bound,
                            f"Measured SFTP protocol {packet['name']} contradicts the configured latency or transfer rate")
                    if packet["bytes"]:
                        transfers.append((packet["started"], packet["completed"], packet["bytes"]))
        require(all(response["observed_completed_seconds"] - response["observed_started_seconds"]
                    >= response["bytes"] * 8 / (rate * 1_000_000) - 0.001 for response in step["http_responses"]),
                "Measured public HTTP response contradicts the configured transfer rate")
        transfers.extend((response["observed_started_seconds"], response["observed_completed_seconds"], response["bytes"])
                         for response in step["http_responses"] if response["bytes"])
        payload = sum(step["sftp_bytes"].values()) + sum(response["bytes"] for response in step["http_responses"])
        require(step["active_seconds"] >= payload * 8 / (rate * 1_000_000) - 0.001,
                "Measured deployment command contradicts the configured transfer rate")
        verify_shared_transfer_rate(transfers, rate)


def verify_network_evidence(report, requested):
    profile, environment = report["network_profile"], report["environment"]
    start, end = measurement_window(profile.get("measurement_window"))
    for key in ("qdisc_before", "qdisc_after"):
        verify_qdisc(requested, profile, profile[key])
    first, last = (environment.get(key) for key in ("sftp_lstat_latency", "sftp_lstat_latency_after"))
    for calibration in (first, last):
        verify_calibration(calibration, requested, profile)

    windows = [(first["measurement_window"], first["qdisc_before"], first["qdisc_after"])]
    for sample in report["samples"]:
        window = measurement_window(sample.get("measurement_window"))
        for key in ("network_qdisc_before", "network_qdisc_after"):
            verify_qdisc(requested, profile, sample[key])
        measured = sample["publication"]["active_seconds"] + sample.get("rollback", {}).get("active_seconds", 0)
        require(window[1] - window[0] + 1e-8 >= measured, "Sample duration exceeds its monotonic measurement window")
        if requested != "loopback":
            before_bytes, before_packets = queue_totals(sample["network_qdisc_before"])
            after_bytes, after_packets = queue_totals(sample["network_qdisc_after"])
            # The shaped loopback queue carries both directions, including
            # all completed SFTP and public HTTP payload transfers.
            payload = sum(sample["publication"]["sftp_bytes"].values()) + sum(sample.get("rollback", {}).get("sftp_bytes", {}).values())
            payload += sum(response["bytes"] for step in sample["steps"] for response in step["http_responses"])
            require(after_bytes - before_bytes >= payload and after_packets > before_packets,
                    "Sample network queue counters did not account for measured payload transfers")
        verify_sample_measurement(sample, window, requested)
        windows.append((window, sample["network_qdisc_before"], sample["network_qdisc_after"]))
    windows.append((last["measurement_window"], last["qdisc_before"], last["qdisc_after"]))
    previous_end, previous_totals = start, queue_totals(profile["qdisc_before"])
    for window, before, after in windows:
        require(previous_end <= window[0] and window[1] <= end,
                "Calibration and sample measurement windows are not chronological")
        before_totals, after_totals = queue_totals(before), queue_totals(after)
        require(all(previous <= current <= following for previous, current, following in
                    zip(previous_totals, before_totals, after_totals, strict=True)),
                "Network queue counters decreased across calibration or sample boundaries")
        previous_end, previous_totals = window[1], after_totals
    require(all(previous <= final for previous, final in zip(previous_totals, queue_totals(profile["qdisc_after"]), strict=True)),
            "Final network queue counters decreased")


def verify_scalability(samples):
    result = {}
    for scenario in SCALE_SCENARIOS:
        matching = [entry for entry in samples if entry["scenario"] == scenario]
        if not matching:
            continue
        baseline = matching[0]["publication"]
        expected = {key: value for key, value in baseline["sftp_bytes"].items() if key.startswith("content_")}
        requests = {key: value for key, value in baseline["wire_requests"].items() if not key.startswith("control:")}
        for entry in matching:
            observed = entry["publication"]
            require(observed["sftp_operations"] == baseline["sftp_operations"], f"Client operations grew: {scenario}")
            require({key: value for key, value in observed["sftp_bytes"].items() if key.startswith("content_")} == expected,
                    f"Content transfer grew: {scenario}")
            require({key: value for key, value in observed["wire_requests"].items() if not key.startswith("control:")} == requests,
                    f"Content or metadata-path requests grew: {scenario}")
        result[scenario] = {"sizes": sorted({entry["materials"] for entry in matching}),
                            "client_operations": sum(baseline["sftp_operations"].values()),
                            "content_bytes": expected, "non_control_wire_requests": sum(requests.values())}
    return result


def environment():
    import paramiko
    require(source_only_python(), "Run the benchmark worker with isolated Python and an unused bytecode cache")
    build_image = Path("build-env/image.lock").read_text().strip()
    require(os.environ.get("BENCHMARK_BUILD_ENV_IMAGE") == build_image,
            "Container base image identity differs from the reference image lock")
    code = [Path(__file__), Path(deploy.__file__), Path(integrity.__file__), Path(github_api_transport.__file__),
            Path(stylesheet.__file__), Path(material_count.__code__.co_filename), Path(require.__code__.co_filename)]
    require({path.name for path in code} == set(CODE_FILES), "Worker code identity inventory differs from launcher")
    return {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version(),
            "source_only_python": source_only_python(),
            "paramiko": paramiko.__version__, "openssh": subprocess.run(
                ["/usr/sbin/sshd", "-V"], capture_output=True, text=True, check=True).stderr.strip(),
            "cpu_count": os.cpu_count(), "network": "TCP loopback, real SSH and HTTP; optional netem shaping",
            "build_image": build_image,
            "dockerfile_sha256": checksum(Path("scripts/benchmark.Dockerfile")),
            "code_sha256": {path.name: checksum(path) for path in code}}


def source_only_python():
    return bool(sys.flags.isolated and sys.dont_write_bytecode and sys.pycache_prefix
                and not Path(sys.pycache_prefix).exists())


def require_isolated():
    require(os.getuid() == 0 and Path("/.dockerenv").exists()
            and {name for _, name in socket.if_nameindex()
                 if int((Path("/sys/class/net") / name / "flags").read_text(), 16) & 1} == {"lo"},
            "Run the benchmark in a disposable Docker container with --network none")
    require(not any(name in os.environ for name in ("SFTP_PRIVATE_KEY", "SFTP_USERNAME", "GH_TOKEN", "GITHUB_RUN_ID")),
            "Benchmark requires an isolated environment without production credentials")


def network_profile(name):
    # Shape both directions over the real loopback TCP path (SSH and HTTP).
    # The disposable container is isolated before this operation is authorized.
    delay, rate = NETWORK_PROFILES[name]
    if delay:
        subprocess.run(["tc", "qdisc", "replace", "dev", "lo", "root", "netem",
                        "delay", f"{delay}ms", "rate", f"{rate}mbit", "limit", "10000"], check=True)
    profile = {"name": name, "one_way_delay_ms": delay, "rate_mbit_s": rate or None,
               "qdisc_before": qdisc_stats()}
    verify_qdisc(name, profile, profile["qdisc_before"])
    return profile


def verify_qdisc(requested, profile, stats):
    delay, rate = NETWORK_PROFILES[requested]
    require(profile["name"] == requested and profile["one_way_delay_ms"] == delay
            and profile["rate_mbit_s"] == (rate or None),
            "Actual network profile differs from the requested profile")
    require(len(stats) == 1 and stats[0].get("root"), "Unexpected loopback queue configuration")
    entry = stats[0]
    if requested == "loopback":
        require(entry["kind"] == "noqueue" and entry.get("options") == {},
                "Loopback profile requires an unshaped interface")
    else:
        # The locked iproute2 version reports defaults and an optional random
        # seed. Reject additional impairments, rate overhead and queue changes.
        options = dict(entry.get("options", {}))
        seed = options.pop("seed", None)
        expected = {"limit": 10000, "delay": {"delay": delay / 1000, "jitter": 0, "correlation": 0},
                    "rate": {"rate": rate * 125000, "packetoverhead": 0, "cellsize": 0, "celloverhead": 0},
                    "ecn": False, "gap": 0}
        require(entry["kind"] == "netem" and options == expected
                and (seed is None or (type(seed) is int and seed >= 0)),
                "Actual netem parameters differ from the requested profile")
    original = profile["qdisc_before"][0]
    require(all(entry.get(key) == original.get(key) for key in ("kind", "handle", "options")),
            "Loopback network profile changed during measurement")
    require(entry.get("drops") == original.get("drops") == 0, "Packet loss in a lossless profile")


def qdisc_stats():
    result = subprocess.run(["tc", "-s", "-j", "qdisc", "show", "dev", "lo"],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def verified_source(args, destination):
    artifact_bytes, run_bytes = args.artifact_metadata.read_bytes(), args.run_metadata.read_bytes()
    artifact, run = json.loads(artifact_bytes), json.loads(run_bytes)
    workflow = artifact["workflow_run"]
    require(artifact["name"] == f"site-{args.commit}" and workflow["head_sha"] == args.commit
            and workflow["repository_id"] == REPOSITORY_ID and workflow["head_repository_id"] == REPOSITORY_ID,
            "The artifact metadata does not identify this source commit and repository")
    require(run["id"] == workflow["id"] and run["head_sha"] == args.commit
            and run["status"] == "completed" and run["conclusion"] == "success"
            and run["repository"]["id"] == REPOSITORY_ID and run["repository"]["full_name"] == REPOSITORY_NAME
            and run["head_repository"]["id"] == REPOSITORY_ID
            and run["head_branch"] == workflow["head_branch"]
            and run["workflow_id"] == BUILD_WORKFLOW_ID and run["path"] == ".github/workflows/build.yml",
            "The artifact does not belong to the successful source CI run")
    require(artifact["archive_download_url"] ==
            f"https://api.github.com/repos/zhunkoff/world-illustrated/actions/artifacts/{artifact['id']}/zip",
            "Unexpected source archive identity")
    archive = args.artifact.read_bytes()
    digest = deploy.digest(archive)
    require(artifact["digest"] == f"sha256:{digest}", "Source ZIP differs from trusted GitHub artifact digest")
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        names = set()
        for item in zipped.infolist():
            if item.is_dir():
                continue
            name = deploy.site_path(item.filename)
            require(name not in names and (item.external_attr >> 16 & 0o170000) != 0o120000,
                    f"Invalid duplicate or symlink in source ZIP: {name}")
            names.add(name)
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipped.open(item) as source, path.open("xb") as output:
                shutil.copyfileobj(source, output)
    inventory = checksum_inventory(destination)
    manifest = deploy.release_manifest(inventory, args.commit)
    slugs = collection_slugs(inventory)
    require(len(slugs) == 15, "Expected the 15-material bilingual site")
    return inventory, sorted(slugs), {"artifact_id": artifact["id"], "run_id": run["id"],
            "archive_sha256": digest, "source_manifest_sha256": deploy.digest(manifest),
            "artifact_metadata_sha256": deploy.digest(artifact_bytes), "run_metadata_sha256": deploy.digest(run_bytes)}


def main():
    args = parse_args()
    with output_session(args) as log_path:
        report = initial_report(args)
        write_report(args.output, report)
        write_atomic(log_path, b"")
        run_worker(args, report, log_path)


def run_worker(args, report, log_path):
    try:
        require(deploy.SHA.fullmatch(args.commit), "Invalid source SHA")
        plan = benchmark_plan(args.sizes, args.scenarios, args.repeats)
        report["expected_matrix"] = plan
        require_isolated()
        report["environment"] = environment()
        profile_start = time.monotonic()
        report["network_profile"] = network_profile(args.profile)
        verify_qdisc(args.profile, report["network_profile"], report["network_profile"]["qdisc_before"])
        run_benchmark(args, report, log_path)
        report["network_profile"]["qdisc_after"] = qdisc_stats()
        report["network_profile"]["measurement_window"] = [profile_start, time.monotonic()]
        verify_matrix(report["samples"], plan)
        verify_network_evidence(report, args.profile)
        report["scalability"] = verify_scalability(report["samples"])
        # Only the host launcher may certify completion after inspecting the
        # actual container image through Docker. The isolated worker has no
        # Docker socket and does not accept a caller-declared runtime image ID.
        report["worker_complete"] = True
    except BaseException as error:
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_report(args.output, report)
    for size in args.sizes:
        for scenario in TARGET_SECONDS:
            times = [entry["publication"]["active_seconds"] for entry in report["samples"]
                     if entry["materials"] == size and entry["scenario"] == scenario]
            if times:
                print(f"{size} {scenario}: median {statistics.median(times):.3f}s, "
                      f"range {min(times):.3f}–{max(times):.3f}s (target {TARGET_SECONDS[scenario]}s)")


def run_benchmark(args, report, log_path):
    archives = recovery_archive_directory(args.output, report["benchmark_run_id"])
    archives.mkdir()
    with tempfile.TemporaryDirectory(prefix="deployment-benchmark-") as temporary:
        work = Path(temporary)
        source = work / "source"
        source.mkdir()
        source_inventory, templates, provenance = verified_source(args, source)
        report.update({"source_commit": args.commit, "source": provenance,
                       "source_fixture": verified_fixture_size(source, source_inventory),
                       "source_guide_bytes": {slug: sum(path.stat().st_size for path in guide_paths(source, slug))
                                              for slug in templates}})
        sizes = sorted(report["source_guide_bytes"].values())
        require(report["source_guide_bytes"][GUIDE] == statistics.median(sizes)
                and report["source_guide_bytes"][LARGE_GUIDE] == max(sizes),
                "Selected guide workloads no longer match the median and maximum source sizes")
        home = work / "home"
        home.mkdir()
        (home / deploy.DOCUMENT_ROOT).mkdir(parents=True)
        ssh = OpenSSH(work, home)
        with ssh.server():
            def calibrate():
                queue_before = qdisc_stats()
                result = latency(ssh)
                result.update(qdisc_before=queue_before, qdisc_after=qdisc_stats())
                verify_calibration(result, args.profile, report["network_profile"])
                return result

            report["environment"]["sftp_lstat_latency"] = calibrate()
            for size in args.sizes:
                directory = work / f"size-{size}"
                directory.mkdir()
                base = directory / "base"
                clone_tree(source, base)
                if size > 15:
                    add_guides(base, [(f"benchmark-{index:04d}", templates[index % len(templates)])
                                      for index in range(size - 15)])
                slugs = set(templates) | {f"benchmark-{index:04d}" for index in range(size - 15)}
                base_inventory = checksum_inventory(base)
                verify_scaled_collection(source, base, source_inventory, base_inventory, templates, size)
                inventories = {base: base_inventory}
                fixture_stats = {base: verified_fixture_size(base, base_inventory)}
                selected = args.scenarios if args.scenarios is not None else ALL_SCENARIOS
                for name, before_site, after_site, count in scenarios(base, directory, size, selected):
                    for site in (before_site, after_site):
                        if site not in inventories:
                            inventories[site] = checksum_inventory(site)
                            fixture_stats[site] = verified_fixture_size(site, inventories[site])
                    before, after = inventories[before_site], inventories[after_site]
                    delta = verify_scenario(before_site, after_site, before, after, name, slugs)
                    expected_counts = {**{key: len(paths) for key, paths in delta.items()},
                                       "unchanged": len(before) - len(delta["changed"]) - len(delta["removed"])}
                    expected_upload = sum((after_site / path).stat().st_size
                                          for path in delta["added"] + delta["changed"])
                    for number in range(1, args.repeats + 1):
                        print(f"Measuring {count} materials: {name} ({number}/{args.repeats})", flush=True)
                        backup = directory / "backup"
                        measurement_start = time.monotonic()
                        queue_before = qdisc_stats()
                        verify_qdisc(args.profile, report["network_profile"], queue_before)
                        with log_path.open("a") as log, redirect_stdout(log):
                            print(f"Measuring {count} materials: {name} ({number}/{args.repeats})", flush=True)
                            result = sample(ssh, before_site, after_site, inventories[before_site],
                                            inventories[after_site], args.commit, name, count, number, backup,
                                            archives / recovery_archive_name(count, name, number))
                        require(result["publication"]["files"] == expected_counts, "Measured delta differs from the scenario")
                        require(result["publication"]["sftp_bytes"]["content_uploaded"] == expected_upload,
                                "Measured content upload differs from the verified workload")
                        if "rollback" in result:
                            recovery_upload = sum((before_site / path).stat().st_size
                                                  for path in delta["removed"] + delta["changed"])
                            require(result["rollback"]["sftp_bytes"]["content_uploaded"] == recovery_upload,
                                    "Measured recovery upload differs from the verified workload")
                        result["expected_delta"] = delta
                        result["expected_content_uploaded"] = expected_upload
                        result["network_qdisc_before"] = queue_before
                        result["network_qdisc_after"] = qdisc_stats()
                        result["measurement_window"] = [measurement_start, time.monotonic()]
                        verify_qdisc(args.profile, report["network_profile"], result["network_qdisc_after"])
                        result["fixture_before"] = fixture_stats[before_site]
                        result["fixture_after"] = fixture_stats[after_site]
                        verify_sample_metrics(result)
                        report["samples"].append(result)
                        write_report(args.output, report)
                        shutil.rmtree(backup)
                shutil.rmtree(directory)
            report["environment"]["sftp_lstat_latency_after"] = calibrate()
        require(report["samples"], "Requested sizes and scenarios produced no samples")


if __name__ == "__main__":
    main()
