#!/usr/bin/env python3
"""Build and validate the bilingual site for The World, Illustrated."""

import argparse
from base64 import b64encode
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import fcntl
from hashlib import sha256, sha384, sha512
from html import escape
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
from urllib.parse import urlsplit
from uuid import RFC_4122, UUID, uuid5
from xml.etree import ElementTree

import html5lib
from PIL import Image

if __package__:
    from . import stylesheet
    from .section_catalog import material_count, title_key
else:
    import stylesheet
    from section_catalog import material_count, title_key


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
PUBLIC_SITE_URL = "https://world-illustrated.com/"
METRICA_COUNTER_ID = 116318392
HTML_WHITESPACE = " \t\n\r\f"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
CC_BY_URL = "https://creativecommons.org/licenses/by/4.0/"
# An invariant compiler clock, independent of the checkout and publication dates.
SOURCE_DATE_EPOCH = "946684800"
LANGUAGES = {
    "en": {
        "name": "English",
        "brand": "The World, Illustrated",
        "switcher": "Language",
        "sections": "Sections",
        "home": "Home",
        "breadcrumbs": "Breadcrumbs",
        "catalog": "Guides by topic",
        "recently_published": "Recently published",
        "catalog_description": "An open educational collection of illustrated guides across disciplines in English. Browse by topic, read online or download printable A4 PDFs.",
        "catalog_preview_alt": "Examples of illustrated guides from The World, Illustrated",
        "og_locale": "en_US",
        "section_preview_alt": "Examples of illustrated guides in the section",
        "pdf": "Download PDF (A4)",
        "svg": "Open SVG",
        "sources": "Sources",
        "related": "See also",
        "license_scope": "Guides, SVGs and PDFs are licensed under",
    },
    "ru": {
        "name": "Русский",
        "brand": "Мир в иллюстрациях",
        "switcher": "Язык",
        "sections": "Разделы",
        "home": "Главная",
        "breadcrumbs": "Хлебные крошки",
        "catalog": "Справочники по темам",
        "recently_published": "Новые материалы",
        "catalog_description": "Открытая образовательная коллекция визуальных справочников по разным областям знаний на русском языке. Выбирайте раздел, изучайте материалы онлайн или скачивайте PDF формата A4 для печати.",
        "catalog_preview_alt": "Примеры справочников проекта «Мир в иллюстрациях»",
        "og_locale": "ru_RU",
        "section_preview_alt": "Примеры справочников из раздела",
        "pdf": "Скачать PDF (A4)",
        "svg": "Открыть SVG",
        "sources": "Источники",
        "related": "См. также",
        "license_scope": "Материалы, SVG и PDF распространяются на условиях",
    },
}
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
OTHER_SECTION = "other"


@dataclass(frozen=True)
class Section:
    slug: str
    names: dict[str, str]
    descriptions: dict[str, str]
    icon: Path

    def route(self, language: str) -> str:
        return f"{language}/sections/{self.slug}/"

    @property
    def icon_route(self) -> str:
        return f"assets/section-icons/{self.slug}.svg"

    @property
    def catalog_anchor(self) -> str:
        return "uncategorized" if self.slug == OTHER_SECTION else f"section-{self.slug}"


@dataclass(frozen=True)
class Guide:
    directory: Path
    text: dict[str, dict[str, str]]
    sources: list[dict[str, str]]
    document_ids: dict[str, UUID]
    section: Section | None = None
    related: str | None = None
    landscape: bool = False
    publication_date: date | None = None
    update_date: date | None = None

    @property
    def slug(self) -> str:
        return self.directory.name

    def route(self, language: str) -> str:
        return f"{language}/{self.slug}/"

    def filename(self, language: str, extension: str) -> str:
        return f"{self.slug}.{language}.{extension}"


def public_url(route: str) -> str:
    return PUBLIC_SITE_URL + route


def page_route(language: str, target: Guide | Section | None = None) -> str:
    return target.route(language) if target else f"{language}/"


def preview_route(language: str, target: Guide | Section | None = None) -> str:
    if target is None:
        return f"{language}/catalog.png"
    filename = target.filename(language, "png") if isinstance(target, Guide) else "section.png"
    return target.route(language) + filename


def stylesheet_url(site: Path, base: str) -> str:
    assets = site / "assets"
    path = stylesheet.active_path(path.relative_to(site).as_posix() for path in assets.glob("*") if path.is_file())
    if (site / path).is_symlink():
        raise ValueError(f"{site / path}: stylesheet must be a regular file")
    if sha256((site / path).read_bytes()).hexdigest() != stylesheet.path_digest(path):
        raise ValueError(f"{site / path}: stylesheet SHA-256 does not match its filename")
    return f"{base}/{path}"


def html_tokens(value: str) -> list[str]:
    # HTML space-separated tokens use only ASCII whitespace, never NBSP or
    # other Unicode whitespace recognized by Python's default split().
    return re.findall(r"[^ \t\n\r\f]+", value)


def matching_stylesheet_integrity(value: str, data: bytes) -> bool:
    # Subresource Integrity checks the strongest supported algorithm present.
    # A correct SHA-256 token cannot compensate for a wrong SHA-512 token.
    for algorithm in (sha512, sha384, sha256):
        checksum = algorithm(data)
        prefix = checksum.name + "-"
        candidates = [token for token in html_tokens(value) if token.startswith(prefix)]
        if candidates:
            expected = prefix + b64encode(checksum.digest()).decode("ascii")
            return expected in candidates
    return False


@dataclass(frozen=True)
class PageMetadata:
    title: str
    description: str
    canonical: str
    alternates: dict[str, str]
    open_graph: dict[str, str]


def page_copy(language: str, target: Guide | Section | None) -> dict[str, str]:
    labels = LANGUAGES[language]
    if isinstance(target, Guide):
        return target.text[language]
    if isinstance(target, Section):
        name = target.names[language]
        return {
            "title": name,
            "description": target.descriptions[language],
            "alt": f'{labels["section_preview_alt"]}: {name}',
        }
    return {
        "title": labels["catalog"],
        "description": labels["catalog_description"],
        "alt": labels["catalog_preview_alt"],
    }


def page_metadata(language: str, target: Guide | Section | None = None) -> PageMetadata:
    labels = LANGUAGES[language]
    copy = page_copy(language, target)
    title = f'{copy["title"]} · {labels["brand"]}'
    alternates = {lang: public_url(page_route(lang, target)) for lang in LANGUAGES}
    canonical = alternates[language]
    other = "ru" if language == "en" else "en"
    open_graph = {
        "og:title": title,
        "og:type": "article" if isinstance(target, Guide) else "website",
        "og:description": copy["description"],
        "og:url": canonical,
        "og:site_name": labels["brand"],
        "og:locale": labels["og_locale"],
        "og:locale:alternate": LANGUAGES[other]["og_locale"],
        "og:image": public_url(preview_route(language, target)),
        "og:image:type": "image/png",
        "og:image:alt": copy["alt"],
    }
    return PageMetadata(title, copy["description"], canonical, alternates, open_graph)


def seo_head(metadata: PageMetadata, *, redirect: bool = False) -> str:
    tags = [f'  <link rel="canonical" href="{escape(metadata.canonical)}">']
    if not redirect:
        tags.append(f'  <meta name="description" content="{escape(metadata.description)}">')
        tags.extend(
            f'  <link rel="alternate" hreflang="{language}" href="{escape(url)}">'
            for language, url in metadata.alternates.items()
        )
        tags.extend(
            f'  <meta property="{key}" content="{escape(value)}">'
            for key, value in metadata.open_graph.items()
        )
    return "\n".join(tags)


def require_text(fields, key: str, path: Path) -> str:
    value = fields.get(key) if isinstance(fields, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path}: missing or empty {key}")
    return value


def optional_date(fields: dict, key: str, path: Path) -> date | None:
    if key not in fields:
        return None
    value = fields[key]
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError(f"{path}: {key} must be a valid YYYY-MM-DD date")


def read_section(path: Path) -> Section:
    slug = path.parent.name
    if not SLUG.fullmatch(slug):
        raise ValueError(f"{path}: use a lowercase hyphenated directory name")
    icon = path.with_name("icon.tex")
    if not icon.is_file():
        raise ValueError(f"{path}: icon.tex is missing")
    with path.open("rb") as metadata:
        data = tomllib.load(metadata)
    names = {language: require_text(data.get(language), "name", path).strip()
             for language in LANGUAGES}
    descriptions = {language: require_text(data.get(language), "description", path).strip()
                    for language in LANGUAGES}
    return Section(slug, names, descriptions, icon)


def read_sections() -> dict[str, Section]:
    sections = [read_section(path) for path in sorted((ROOT / "sections").glob("*/section.toml"))]
    return {section.slug: section for section in sections}


def read_guides() -> list[Guide]:
    sections = read_sections()
    guides = []
    document_owners: dict[UUID, str] = {}
    for path in sorted((ROOT / "materials").glob("*/guide.toml")):
        if not SLUG.fullmatch(path.parent.name):
            raise ValueError(f"{path}: use a lowercase hyphenated directory name")
        if path.parent.name == "sections":
            raise ValueError(f"{path}: material slug 'sections' is reserved for section pages")
        if not (path.parent / "guide.tex").is_file():
            raise ValueError(f"{path}: guide.tex is missing")

        with path.open("rb") as metadata:
            data = tomllib.load(metadata)

        section = None
        if "section" in data:
            slug = require_text(data, "section", path)
            if slug == OTHER_SECTION:
                raise ValueError(f"{path}: section {slug!r} is reserved for guides without a section")
            section = sections.get(slug)
            if section is None:
                raise ValueError(f"{path}: unknown section {slug!r}")

        translations = {}
        document_ids = {}
        for language in LANGUAGES:
            fields = data.get(language)
            translations[language] = {
                key: require_text(fields, key, path) for key in ("title", "description", "alt")
            }
            value = require_text(fields, "pdf_document_id", path)
            owner = f"{path} [{language}]"
            try:
                document = UUID(value)
            except ValueError as error:
                raise ValueError(f"{owner}: pdf_document_id must be a UUID") from error
            if document.variant != RFC_4122 or str(document) != value:
                raise ValueError(f"{owner}: pdf_document_id must be a canonical UUID")
            if document in document_owners:
                raise ValueError(f"{owner}: duplicate pdf_document_id already used by {document_owners[document]}")
            document_owners[document] = owner
            document_ids[language] = document

        sources = data.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValueError(f"{path}: add at least one [[sources]] entry")
        for source in sources:
            url = urlsplit(require_text(source, "url", path))
            if url.scheme not in {"https", "http"} or not url.netloc:
                raise ValueError(f"{path}: source URL must be an absolute HTTP(S) URL")
            for language in LANGUAGES:
                require_text(source, language, path)

        related = require_text(data, "related", path) if "related" in data else None
        landscape = data.get("landscape", False)
        if not isinstance(landscape, bool):
            raise ValueError(f"{path}: landscape must be a boolean")
        publication_date = optional_date(data, "publication_date", path)
        if publication_date is None:
            raise ValueError(f"{path}: publication_date is required")
        update_date = optional_date(data, "update_date", path)
        if update_date and update_date < publication_date:
            raise ValueError(f"{path}: update_date must be on or after publication_date")
        guides.append(Guide(path.parent, translations, sources, document_ids, section, related,
                            landscape, publication_date, update_date))

    if not guides:
        raise ValueError("No guides found under materials/*/guide.toml")
    slugs = {guide.slug for guide in guides}
    for guide in guides:
        if guide.related is not None and (guide.related == guide.slug or guide.related not in slugs):
            raise ValueError(f"{guide.directory / 'guide.toml'}: invalid related guide {guide.related!r}")
    return guides


def published_sections(guides: list[Guide]) -> list[tuple[Section, list[Guide]]]:
    groups: dict[str, tuple[Section, list[Guide]]] = {}
    for guide in guides:
        if guide.section is None:
            if OTHER_SECTION not in groups:
                other = read_section(ROOT / "sections" / OTHER_SECTION / "section.toml")
                groups[OTHER_SECTION] = (other, [])
            group = groups[OTHER_SECTION]
        else:
            group = groups.setdefault(guide.section.slug, (guide.section, []))
        group[1].append(guide)
    return list(groups.values())


def section_sort_key(section: Section, language: str) -> tuple[bool, tuple[str, str]]:
    return section.slug == OTHER_SECTION, title_key(language, section.names[language], section.slug)


def current_section(target: Guide | Section | None, sections: list[Section]) -> Section | None:
    if target is None:
        return None
    if isinstance(target, Section):
        return target
    slug = target.section.slug if target.section else OTHER_SECTION
    return next(section for section in sections if section.slug == slug)


def sorted_section_guides(guides: list[Guide], language: str) -> list[Guide]:
    return sorted(guides, key=lambda guide: title_key(language, guide.text[language]["title"], guide.slug))


def recently_published_guides(guides: list[Guide]) -> list[Guide]:
    def sort_key(guide: Guide) -> tuple[int, str]:
        if guide.publication_date is None:
            raise ValueError(f"{guide.directory / 'guide.toml'}: publication_date is required")
        return -guide.publication_date.toordinal(), guide.slug

    return sorted(guides, key=sort_key)[:4]


def redirect_script(redirect: str) -> str:
    # The root is deliberately untracked. Pass the original campaign tags and
    # referring origin to Metrica on the first real pageview of the catalog.
    return f"""
    (() => {{
      const target = new URL({json.dumps(redirect)}, location.href);
      target.search = location.search;
      target.hash = location.hash;
      if (document.referrer && !target.searchParams.has("utm_referrer")) {{
        const source = new URL(document.referrer);
        if (source.protocol === "https:" || source.protocol === "http:") {{
          target.searchParams.set("utm_referrer", source.origin);
        }}
      }}
      location.replace(target.href);
    }})();
  """


def metrica_script(language: str, base: str, target: Guide | Section | None, *, redirect: bool) -> str:
    if base or redirect:
        return ""

    origin = PUBLIC_SITE_URL.rstrip("/")
    route = "/" + page_route(language, target)
    if target is None:
        params = {"catalog_page": language}
    elif isinstance(target, Section):
        section = "uncategorized" if target.slug == OTHER_SECTION else target.slug
        params = {"section_page": {section: language}}
    else:
        section = target.section.slug if target.section else "uncategorized"
        params = {"material_page": {section: {target.slug: language}}}
    settings = {
        "ssr": True,
        "webvisor": False,
        "clickmap": False,
        "trackLinks": True,
        "accurateTrackBounce": True,
        "params": params,
    }
    # The origin and route check runs before loading any external resource.
    # A root-path artifact is also used for local previews and might be served
    # under an alternate path on the production host.
    return f"""
    (() => {{
      const route = {json.dumps(route)};
      if (location.origin !== {json.dumps(origin)} ||
          (location.pathname !== route && location.pathname !== route + "index.html")) {{
        return;
      }}
      window.ym = window.ym || function () {{
        (window.ym.a = window.ym.a || []).push(arguments);
      }};
      window.ym.l = Date.now();
      window.ym({METRICA_COUNTER_ID}, "init", {json.dumps(settings)});
      window.ym({METRICA_COUNTER_ID}, "addFileExtension", "svg");
      const script = document.createElement("script");
      script.async = true;
      script.src = "https://mc.yandex.ru/metrika/tag.js?id={METRICA_COUNTER_ID}";
      document.head.appendChild(script);
    }})();
  """


def section_menu_script() -> str:
    return """
    (() => {
      const menu = document.querySelector(".section-menu");
      const summary = menu.querySelector("summary");
      const dismissOutside = event => {
        if (!menu.contains(event.target)) menu.open = false;
      };
      document.addEventListener("click", dismissOutside);
      document.addEventListener("focusin", dismissOutside);
      menu.addEventListener("keydown", event => {
        if (event.key === "Escape" && menu.open) {
          event.preventDefault();
          menu.open = false;
          summary.focus();
        }
      });
    })();
  """


def section_menu(language: str, base: str, sections: list[Section], target: Guide | Section | None) -> str:
    label = LANGUAGES[language]["sections"]
    active = current_section(target, sections)
    items = []
    for section in sorted(sections, key=lambda section: section_sort_key(section, language)):
        current = ""
        if active and active.slug == section.slug:
            current = ' aria-current="page"' if isinstance(target, Section) else ' aria-current="location"'
        items.append(f'          <li><a href="{base}/{section.route(language)}"{current}>'
                     f'{escape(section.names[language])}</a></li>')
    listing = "\n".join(items)
    return f"""    <nav class="section-navigation" aria-label="{label}">
      <details class="section-menu">
        <summary>{label}</summary>
        <ul>
{listing}
        </ul>
      </details>
    </nav>"""


def breadcrumb_trail(language: str, sections: list[Section], target: Guide | Section) -> list[tuple[str, str | None]]:
    trail: list[tuple[str, str | None]] = [(LANGUAGES[language]["home"], page_route(language))]
    section = current_section(target, sections)
    if isinstance(target, Guide):
        trail.append((section.names[language], section.route(language)))
    trail.append((page_copy(language, target)["title"], None))
    return trail


def breadcrumbs(language: str, base: str, sections: list[Section], target: Guide | Section | None) -> str:
    if target is None:
        return ""
    items = []
    for title, route in breadcrumb_trail(language, sections, target):
        if route is None:
            item = f'<span aria-current="page">{escape(title)}</span>'
        else:
            item = f'<a href="{base}/{route}">{escape(title)}</a>'
        items.append(f"        <li>{item}</li>")
    listing = "\n".join(items)
    return f"""    <nav class="breadcrumbs" aria-label="{LANGUAGES[language]['breadcrumbs']}">
      <ol>
{listing}
      </ol>
    </nav>
"""


def page(
    body: str, language: str, base: str, target: Guide | Section | None = None,
    *, stylesheet: str, sections: list[Section], redirect: str | None = None,
) -> str:
    labels = LANGUAGES[language]
    brand = escape(labels["brand"])
    other = "ru" if language == "en" else "en"
    other_path = page_route(other, target)
    metadata = page_metadata(language, target)
    refresh = ""
    if redirect:
        refresh = (
            # Prevent the intermediate redirect URL from becoming the referrer
            # of the catalog, including when the original visit was direct.
            '  <meta name="referrer" content="no-referrer">\n'
            f'  <script id="catalog-redirect">{redirect_script(redirect)}</script>\n'
            f'  <meta http-equiv="refresh" content="0; url={redirect}">\n'
        )
    analytics = metrica_script(language, base, target, redirect=redirect is not None)
    analytics_tag = f'  <script id="yandex-metrica">{analytics}</script>\n' if analytics else ""
    return f"""<!doctype html>
<html lang="{language}" prefix="og: https://ogp.me/ns#">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}  <title>{escape(metadata.title)}</title>
{seo_head(metadata, redirect=redirect is not None)}
  <link rel="stylesheet" href="{stylesheet}">
{analytics_tag}</head>
<body>
  <header class="site-header frame">
    <a class="brand" href="{base}/{language}/">{brand}</a>
    <div class="header-navigation">
{section_menu(language, base, sections, target)}
      <nav class="language-switcher" aria-label="{labels["switcher"]}">
        <a href="{base}/{other_path}" lang="{other}" hreflang="{other}">{LANGUAGES[other]["name"]}</a>
      </nav>
    </div>
  </header>
  <script id="section-menu-behavior">{section_menu_script()}</script>
  <main class="frame">
{breadcrumbs(language, base, sections, target)}{body}
  </main>
  <footer class="site-footer frame">
    <p>Sergey Zhunkov · {labels["license_scope"]} <a rel="license" href="{CC_BY_URL}">CC BY 4.0</a>.</p>
  </footer>
</body>
</html>
"""


def catalog_page(groups: list[tuple[Section, list[Guide]]], language: str, base: str, *, stylesheet: str) -> str:
    labels = LANGUAGES[language]
    cards = []
    for section, members in sorted(groups, key=lambda item: section_sort_key(item[0], language)):
        cards.append(f"""      <li>
        <a class="section-card" href="{base}/{section.route(language)}">
          <img src="{base}/{section.icon_route}" width="48" height="48" alt="">
          <div>
            <h2 id="{section.catalog_anchor}">{escape(section.names[language])}</h2>
            <p class="section-card-count">{material_count(language, len(members))}</p>
          </div>
        </a>
      </li>""")
    listing = "\n".join(cards)
    recent = recently_published_guides([guide for _, members in groups for guide in members])
    recent_cards = guide_cards(recent, language, base, heading="h3")
    body = f"""    <div class="catalog-intro">
      <h1>{escape(labels["catalog"])}</h1>
      <p>{escape(labels["catalog_description"])}</p>
    </div>
    <ul class="section-catalog">
{listing}
    </ul>
    <section class="recently-published">
      <h2>{escape(labels["recently_published"])}</h2>
      <ul class="section-guide-list">
{recent_cards}
      </ul>
    </section>"""
    return page(body, language, base, stylesheet=stylesheet, sections=[section for section, _ in groups])


def guide_card_preview_size(guide: Guide) -> tuple[int, int]:
    # Reserve the A4 aspect ratio before the lazy SVG loads. CSS sets the displayed width.
    return (297, 210) if guide.landscape else (210, 297)


def guide_cards(guides: list[Guide], language: str, base: str, *, heading: str) -> str:
    cards = []
    for guide in guides:
        copy = guide.text[language]
        route = f"{base}/{guide.route(language)}"
        svg = guide.filename(language, "svg")
        width, height = guide_card_preview_size(guide)
        cards.append(f"""      <li>
        <a class="section-guide-card" href="{route}">
          <img src="{route}{svg}" width="{width}" height="{height}" alt="" loading="lazy">
          <div>
            <{heading}>{escape(copy["title"])}</{heading}>
            <p>{escape(copy["description"])}</p>
          </div>
        </a>
      </li>""")
    return "\n".join(cards)


def section_page(
    section: Section, guides: list[Guide], language: str, base: str, *, stylesheet: str, sections: list[Section],
) -> str:
    listing = guide_cards(sorted_section_guides(guides, language), language, base, heading="h2")
    body = f"""    <div class="section-intro">
      <img class="section-icon" src="{base}/{section.icon_route}" width="88" height="88" alt="">
      <div>
        <h1>{escape(section.names[language])}</h1>
        <p>{escape(section.descriptions[language])}</p>
        <p class="section-count">{material_count(language, len(guides))}</p>
      </div>
    </div>
    <ul class="section-guide-list">
{listing}
    </ul>"""
    return page(body, language, base, section, stylesheet=stylesheet, sections=sections)


def guide_page(
    guide: Guide, language: str, base: str, related: Guide | None = None, *, stylesheet: str, sections: list[Section],
) -> str:
    labels = LANGUAGES[language]
    copy = guide.text[language]
    route = f"{base}/{guide.route(language)}"
    svg = route + guide.filename(language, "svg")
    pdf = route + guide.filename(language, "pdf")
    sources = "\n".join(
        f'          <li><a href="{escape(source["url"])}">{escape(source[language])}</a></li>'
        for source in guide.sources
    )
    related_html = ""
    if related is not None:
        related_title = escape(related.text[language]["title"])
        related_html = (
            f'\n        <p>{labels["related"]} '
            f'<a href="{base}/{related.route(language)}">{related_title}</a>.</p>'
        )
    guide_class = "guide guide-landscape" if guide.landscape else "guide"
    body = f"""    <article class="{guide_class}">
      <div class="guide-intro">
        <h1>{escape(copy["title"])}</h1>
        <p>{escape(copy["description"])}</p>
        <div class="actions">
          <a class="download" href="{pdf}" download>{labels["pdf"]}</a>
          <a href="{svg}">{labels["svg"]}</a>
        </div>
      </div>
      <figure class="guide-preview">
        <img src="{svg}" alt="{escape(copy["alt"])}">
      </figure>
      <div class="guide-details">
        <h2>{labels["sources"]}</h2>
        <ul class="sources">
{sources}
        </ul>{related_html}
      </div>
    </article>"""
    return page(body, language, base, guide, stylesheet=stylesheet, sections=sections)


def command(args: list[str], **kwargs) -> str:
    result = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", **kwargs,
    )
    if result.returncode:
        raise ValueError(f"{args[0]} failed\n{result.stdout[-4000:].strip()}")
    return result.stdout


def tex_text(text: str) -> str:
    return " ".join(text.splitlines()).translate(str.maketrans({
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "#": r"\#",
        "$": r"\$",
        "%": r"\%",
        "&": r"\&",
        "_": r"\_",
        "^": r"\textasciicircum{}",
        "~": r"\textasciitilde{}",
    }))


def render_png(pdf: Path, png: Path) -> None:
    command(["pdftocairo", "-png", "-singlefile", "-scale-to", "1200", str(pdf), str(png.with_suffix(""))])


def document_id(guide: Guide, language: str) -> UUID:
    return guide.document_ids[language]


def pdf_date(value: date | None) -> str | None:
    return "D:" + value.isoformat().replace("-", "") if value else None


def compile_guide(
    guide: Guide, setup: list[str], output: Path, env, document: UUID, instance: UUID,
) -> Path:
    output.mkdir(parents=True)
    metadata = [f"pdfdocumentid={{uuid:{document}}}", f"pdfinstanceid={{uuid:{instance}}}"]
    publication = pdf_date(guide.publication_date)
    updated = pdf_date(guide.update_date)
    if publication:
        metadata.extend([f"pdfcreationdate={{{publication}}}", f"pdfdate={{{publication}}}"])
    if updated:
        metadata.extend([f"pdfmoddate={{{updated}}}", f"pdfmetadate={{{updated}}}"])
    source = output / "source.tex"
    source.write_text("\n".join([
        *setup,
        rf"\pdfvariable trailerid {{[<{document.hex}> <{instance.hex}>]}}",
        r"\AddToHook{package/hyperref/after}{",
        r"  \input{../../latex/guide-pdf-metadata.tex}",
        rf"  \hypersetup{{{','.join(metadata)}}}",
        r"}",
        r"\input{guide.tex}", "",
    ]), encoding="utf-8")
    command(
        ["lualatex", "-halt-on-error", "-interaction=nonstopmode", "-no-shell-escape",
         "-jobname=guide", f"-output-directory={output}", str(source)],
        cwd=guide.directory, env=env,
    )
    return output / "guide.pdf"


def build_artwork(guide: Guide, language: str, work: Path, destination: Path, env) -> None:
    print(f"Building {guide.slug} ({language})", flush=True)
    output = work / "tex" / guide.slug / language
    setup = []
    if language == "ru":
        setup.append(r"\def\GuideRussian{1}")
    if guide.section is not None:
        name = tex_text(guide.section.names[language])
        icon = os.path.relpath(guide.section.icon, guide.directory)
        setup.append(rf"\def\GuideSectionName{{{name}}}")
        setup.append(rf"\def\GuideSectionIcon{{{icon}}}")
    document = document_id(guide, language)
    # Hash an independently compiled PDF with provisional identifiers. This
    # covers exactly the rendered document, including its transitive inputs
    # and metadata, without hashing unrelated repository files or paths.
    provisional = compile_guide(guide, setup, output / "provisional", env, document, document)
    instance = uuid5(document, sha256(provisional.read_bytes()).hexdigest())
    compiled = compile_guide(guide, setup, output / "final", env, document, instance)
    pdf = destination / guide.filename(language, "pdf")
    shutil.copyfile(compiled, pdf)
    command(["pdftocairo", "-svg", str(pdf), str(destination / guide.filename(language, "svg"))])
    render_png(pdf, destination / guide.filename(language, "png"))


def catalog_preview_guides(guides: list[Guide]) -> list[Guide]:
    return guides[:3]


def build_catalog_preview(
    guides: list[Guide], language: str, work: Path, destination: Path, env, *, section: Section | None = None,
) -> None:
    labels = LANGUAGES[language]
    title = section.names[language] if section else labels["catalog"]
    output = (work / "section-preview" / section.slug / language
              if section else work / "catalog-preview" / language)
    output.mkdir(parents=True)
    if section:
        guides = sorted_section_guides(guides, language)
    prefix = "../../" if section else ""
    samples = r"\hspace{3mm}".join(
        rf"\includegraphics[width=32mm,height=37mm,keepaspectratio]{{{prefix}{guide.slug}/{guide.filename(language, 'pdf')}}}"
        for guide in catalog_preview_guides(guides)
    )
    source = output / "source.tex"
    layout = (ROOT / "site" / "catalog-preview.tex").read_text(encoding="utf-8")
    source.write_text(
        f'\\newcommand{{\\CatalogBrand}}{{{tex_text(labels["brand"])}}}\n'
        f'\\newcommand{{\\CatalogTitle}}{{{tex_text(title)}}}\n'
        f"\\newcommand{{\\CatalogSamples}}{{{samples}}}\n" + layout,
        encoding="utf-8",
    )
    command(
        ["lualatex", "-halt-on-error", "-interaction=nonstopmode", "-no-shell-escape",
         "-jobname=preview", f"-output-directory={output}", str(source)],
        cwd=destination, env=env,
    )
    pdf = output / "preview.pdf"
    info = command(["pdfinfo", str(pdf)], env=env | {"LC_ALL": "C"})
    if not re.search(r"^Pages:\s*1\s*$", info, re.MULTILINE):
        raise ValueError(f"{pdf}: expected a single-page share preview")
    filename = "section.png" if section else "catalog.png"
    render_png(pdf, destination / filename)


def build_section_icon(section: Section, work: Path, destination: Path, env) -> None:
    output = work / "section-icon" / section.slug
    output.mkdir(parents=True)
    source = output / "source.tex"
    icon = section.icon.relative_to(ROOT).as_posix()
    source.write_text(rf"\def\SectionIconSource{{{icon}}}" + "\n"
                      + (ROOT / "site" / "section-icon.tex").read_text(encoding="utf-8"),
                      encoding="utf-8")
    command(
        ["lualatex", "-halt-on-error", "-interaction=nonstopmode", "-no-shell-escape",
         "-jobname=icon", f"-output-directory={output}", str(source)],
        cwd=ROOT, env=env,
    )
    command(["pdftocairo", "-svg", str(output / "icon.pdf"), str(destination)])


def published_routes(guides: list[Guide]) -> list[str]:
    if any(guide.slug == "sections" for guide in guides):
        raise ValueError("material slug 'sections' is reserved for section pages")
    sections = [section for section, _ in published_sections(guides)]
    routes = [page_route(language, target) for language in LANGUAGES for target in [None, *guides, *sections]]
    if len(set(routes)) != len(routes):
        raise ValueError("colliding published page routes")
    return routes


def robots_txt() -> str:
    return f"User-agent: *\nDisallow:\n\nSitemap: {public_url('sitemap.xml')}\n"


def write_crawl_files(site: Path, guides: list[Guide]) -> None:
    sitemap = ElementTree.Element("urlset", xmlns=SITEMAP_NS)
    for route in published_routes(guides):
        entry = ElementTree.SubElement(sitemap, "url")
        ElementTree.SubElement(entry, "loc").text = public_url(route)
    ElementTree.indent(sitemap, space="  ")
    ElementTree.ElementTree(sitemap).write(site / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (site / "robots.txt").write_text(robots_txt(), encoding="utf-8")


def build(guides: list[Guide], base: str) -> None:
    published_routes(guides)
    groups = published_sections(guides)
    sections = [section for section, _ in groups]
    cache = BUILD / "texmf-cache"
    cache.mkdir(exist_ok=True)
    env = os.environ | {
        "TEXMFVAR": str(cache), "TEXMFCACHE": str(cache),
        "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH, "FORCE_SOURCE_DATE": "1", "TZ": "UTC",
    }
    by_slug = {guide.slug: guide for guide in guides}

    with tempfile.TemporaryDirectory(prefix="site-", dir=BUILD) as directory:
        work = Path(directory)
        site = work / "dist"
        (site / "assets").mkdir(parents=True)
        css = (ROOT / "site" / "site.css").read_bytes()
        css_path = stylesheet.versioned_path(sha256(css).hexdigest())
        (site / css_path).write_bytes(css)
        stylesheet_href = stylesheet_url(site, base)
        (site / "assets" / "section-icons").mkdir()
        for section in sections:
            build_section_icon(section, work, site / section.icon_route, env)

        for language in LANGUAGES:
            catalog = site / language / "index.html"
            catalog.parent.mkdir()
            catalog.write_text(catalog_page(groups, language, base, stylesheet=stylesheet_href), encoding="utf-8")
            for guide in guides:
                destination = site / guide.route(language)
                destination.mkdir()
                build_artwork(guide, language, work, destination, env)
                related = by_slug[guide.related] if guide.related is not None else None
                html = guide_page(guide, language, base, related, stylesheet=stylesheet_href, sections=sections)
                (destination / "index.html").write_text(html, encoding="utf-8")
            build_catalog_preview(guides, language, work, catalog.parent, env)
            for section, members in groups:
                destination = site / section.route(language)
                destination.mkdir(parents=True)
                html = section_page(section, members, language, base, stylesheet=stylesheet_href, sections=sections)
                (destination / "index.html").write_text(html, encoding="utf-8")
                build_catalog_preview(members, language, work, destination, env, section=section)
        english_catalog = f"{base}/en/"
        root = page(
            f'    <p><a href="{english_catalog}">Continue to the English catalog</a></p>',
            "en", base, stylesheet=stylesheet_href, sections=sections, redirect=english_catalog,
        )
        (site / "index.html").write_text(root, encoding="utf-8")
        write_crawl_files(site, guides)
        validate(site, guides, base)

        # Keep the previous output available if generating or replacing the site fails.
        previous = work / "previous"
        if DIST.is_symlink() or (DIST.exists() and not DIST.is_dir()):
            raise ValueError("dist must be a directory")
        if DIST.exists():
            DIST.rename(previous)
        try:
            site.rename(DIST)
        except BaseException:
            if previous.exists():
                previous.rename(DIST)
            raise


def active_elements(element):
    # Template contents are inert; scripting-enabled parsing treats noscript as text.
    if element.tag in {"template", "noscript"}:
        return
    yield element
    for child in element:
        yield from active_elements(child)


class PageLinks:
    def __init__(self, html: str, path: Path):
        parser = html5lib.HTMLParser(strict=True, namespaceHTMLElements=False)
        try:
            document = parser.parse(html, scripting=True)
        except html5lib.html5parser.ParseError as error:
            raise ValueError(f"{path}: invalid HTML: {error}") from error

        self.language = document.get("lang")
        self.document = document
        self.body = document.find("body")
        self.header = document.find("body/header")
        self.main = document.find("body/main")
        self.footer = document.find("body/footer")
        self.hrefs = set()
        self.images = set()
        self.refreshes = []
        self.language_switches = []
        self.descriptions = []
        self.canonicals = []
        self.alternates = []
        self.open_graph = []
        self.robots = []
        self.stylesheets = []
        self.conditional_stylesheets = []
        self.stylesheet_integrities = []
        self.metrica_scripts = []
        self.redirect_scripts = []
        self.section_menu_scripts = []
        self.referrer_policies = []
        self.metrica_fallback = any(
            "mc.yandex.ru" in "".join(element.itertext())
            for element in document.iter("noscript")
        )
        self.has_base_href = False

        # Only metadata in the parsed document head can describe the page.
        head = document.find("head")
        self.titles = ["".join(title.itertext()) for title in head.findall("title")]
        for element in head:
            if element.tag == "meta":
                name = (element.get("name") or "").lower()
                content = element.get("content")
                property_name = element.get("property") or ""
                if name == "referrer":
                    self.referrer_policies.append(content)
                if name == "description":
                    self.descriptions.append(content)
                if property_name.startswith("og:"):
                    self.open_graph.append((property_name, content))
            if element.tag == "link":
                rel = html_tokens((element.get("rel") or "").lower())
                if "canonical" in rel:
                    self.canonicals.append(element.get("href"))
                if "alternate" in rel and "hreflang" in element.attrib:
                    self.alternates.append((element.get("hreflang"), element.get("href")))

        for element in active_elements(document):
            if element.tag == "script":
                script_text = element.text or ""
                if element.get("id") == "catalog-redirect":
                    self.redirect_scripts.append((element.attrib, script_text))
                if element.get("id") == "section-menu-behavior":
                    self.section_menu_scripts.append((element.attrib, script_text))
                if (element.get("id") == "yandex-metrica" or "mc.yandex.ru" in script_text
                        or "mc.yandex.ru" in (element.get("src") or "")):
                    self.metrica_scripts.append((element.attrib, script_text))
            if element.tag == "meta":
                if (element.get("http-equiv") or "").lower() == "refresh":
                    self.refreshes.append(element.get("content"))
                # Search engines may honor robots directives outside the head.
                if (element.get("name") or "").strip().lower() in {"robots", "googlebot", "bingbot"}:
                    self.robots.append(element.get("content") or "")
            if element.tag == "a" and "hreflang" in element.attrib:
                self.language_switches.append((element.get("hreflang"), element.get("href")))
            if element.tag == "base" and "href" in element.attrib:
                self.has_base_href = True
            if element.tag == "link":
                rel = html_tokens((element.get("rel") or "").lower())
                if "stylesheet" in rel:
                    href = element.get("href")
                    self.stylesheets.append(href)
                    media = (element.get("media") or "").strip(HTML_WHITESPACE).lower()
                    content_type = (element.get("type") or "").strip(HTML_WHITESPACE).lower()
                    if "integrity" in element.attrib:
                        self.stylesheet_integrities.append(element.get("integrity"))
                    if ("alternate" in rel or "disabled" in element.attrib
                            or any(name.startswith("on") for name in element.attrib)
                            or media not in {"", "all"} or content_type not in {"", "text/css"}):
                        self.conditional_stylesheets.append(href)
            if href := element.get("href"):
                self.hrefs.add(href)
            if src := element.get("src"):
                self.images.add(src)


def check_indexability(path: Path, directives: list[str]) -> None:
    now = datetime.now(timezone.utc)
    for content in directives:
        if {"noindex", "none"} & set(re.split(r"[,\s]+", content.lower())):
            raise ValueError(f"{path}: a canonical page must be indexable")
        for match in re.finditer(r"(?:^|[,\s])unavailable_after\s*:\s*", content, flags=re.IGNORECASE):
            # A date can contain a comma (e.g. an RFC 822 weekday); split only
            # at the comma preceding another robots directive.
            date = re.split(
                r",\s*(?=[a-z][a-z0-9_-]*(?:\s*[:,]|\s*$))", content[match.end():],
                maxsplit=1, flags=re.IGNORECASE,
            )[0].strip()
            try:
                expires = datetime.fromisoformat(date)
            except ValueError:
                try:
                    expires = parsedate_to_datetime(date)
                except (ValueError, TypeError, OverflowError) as error:
                    raise ValueError(f"{path}: invalid or unsupported unavailable_after date {date!r}") from error
            if expires.tzinfo is None:
                # Interpret dates without an explicit time zone in UTC.
                expires = expires.replace(tzinfo=timezone.utc)
            if expires <= now:
                raise ValueError(f"{path}: a canonical page must be indexable (unavailable_after expired: {date})")


def check_png(path: Path) -> None:
    try:
        with Image.open(path, formats=["PNG"]) as image:
            width, height = image.size
            if not (0 < width <= 1200 and 0 < height <= 1200):
                raise ValueError(f"{path}: invalid PNG preview dimensions {width}x{height}")
            image.load()
        # Decode the pixel data and separately verify the PNG chunk structure.
        with Image.open(path, formats=["PNG"]) as image:
            image.verify()
        with path.open("rb") as file:
            file.seek(-12, os.SEEK_END)
            if file.read() != b"\x00\x00\x00\x00IEND\xaeB`\x82":
                raise ValueError(f"{path}: incomplete PNG preview")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(f"{path}: invalid PNG preview: {error}") from error


def check_seo(
    site: Path, path: Path, links: PageLinks, language: str, target: Guide | Section | None, *, redirect: bool,
) -> None:
    labels = LANGUAGES[language]
    copy = page_copy(language, target)
    title = copy["title"]
    title = f'{title} · {labels["brand"]}'
    if links.titles != [title]:
        raise ValueError(f"{path}: expected localized document title {title!r}")

    # Derive the canonical and the language pair from the output path itself.
    route = f"{language}/" if redirect else path.parent.relative_to(site).as_posix() + "/"
    if not route.startswith(f"{language}/"):
        raise ValueError(f"{path}: expected a route under /{language}/")
    canonical = PUBLIC_SITE_URL + route
    if links.canonicals != [canonical]:
        raise ValueError(f"{path}: expected canonical URL {canonical}")
    if redirect:
        if links.descriptions or links.alternates or links.open_graph:
            raise ValueError(f"{path}: unexpected SEO metadata on redirect page")
        return

    description = copy["description"]
    if links.descriptions != [description]:
        raise ValueError(f"{path}: invalid localized meta description")
    suffix = route.split("/", 1)[1]
    alternates = [(lang, f"{PUBLIC_SITE_URL}{lang}/{suffix}") for lang in LANGUAGES]
    if Counter(links.alternates) != Counter(alternates):
        raise ValueError(f"{path}: invalid alternate language URLs")
    other = "ru" if language == "en" else "en"
    preview = Path(preview_route(language, target)).name
    open_graph = {
        "og:title": title,
        "og:type": "article" if isinstance(target, Guide) else "website",
        "og:description": description,
        "og:url": canonical,
        "og:site_name": labels["brand"],
        "og:locale": labels["og_locale"],
        "og:locale:alternate": LANGUAGES[other]["og_locale"],
        "og:image": canonical + preview,
        "og:image:type": "image/png",
        "og:image:alt": copy["alt"],
    }
    if Counter(links.open_graph) != Counter(open_graph.items()):
        raise ValueError(f"{path}: invalid localized Open Graph metadata")
    check_indexability(path, links.robots)
    image = path.parent / preview
    if not image.resolve().is_relative_to(site.resolve()) or not image.is_file():
        raise ValueError(f"{path}: Open Graph image must be a file inside the generated site: {image}")
    check_png(image)


def check_page(
    site: Path, relative_path: str, language: str, base: str, hrefs: set[str], images: set[str],
    *, stylesheet: str, language_switch_href: str, sections: list[Section], target: Guide | Section | None = None,
    redirect: str | None = None,
) -> PageLinks:
    path = site / relative_path
    links = PageLinks(path.read_text(encoding="utf-8"), path)
    if links.language != language:
        raise ValueError(f"{path}: expected lang={language}")
    expected_refreshes = [f"0; url={redirect}"] if redirect else []
    if links.refreshes != expected_refreshes:
        raise ValueError(f"{path}: invalid meta refresh, expected {expected_refreshes}")
    check_seo(site, path, links, language, target, redirect=redirect is not None)
    check_navigation(path, links, language, base, sections, target)
    expected_redirect_scripts = [({"id": "catalog-redirect"}, redirect_script(redirect))] if redirect else []
    if links.redirect_scripts != expected_redirect_scripts or (redirect and links.referrer_policies != ["no-referrer"]):
        raise ValueError(f"{path}: invalid catalog redirect attribution")
    analytics = metrica_script(language, base, target, redirect=redirect is not None)
    expected_scripts = [({"id": "yandex-metrica"}, analytics)] if analytics else []
    if links.metrica_scripts != expected_scripts or links.metrica_fallback:
        raise ValueError(f"{path}: unexpected or missing Yandex Metrica integration")
    other = "ru" if language == "en" else "en"
    if links.language_switches != [(other, language_switch_href)]:
        raise ValueError(f"{path}: expected language switch hreflang={other} to {language_switch_href}")
    if links.has_base_href:
        raise ValueError(f"{path}: unexpected base href; local URLs must resolve against the page origin")
    if links.stylesheets != [stylesheet] or links.conditional_stylesheets:
        raise ValueError(f"{path}: expected exactly one unconditional stylesheet link to {stylesheet}")
    if links.stylesheet_integrities:
        css_bytes = (site / stylesheet.removeprefix(f"{base}/")).read_bytes()
        if not matching_stylesheet_integrity(links.stylesheet_integrities[0], css_bytes):
            raise ValueError(f"{path}: expected stylesheet integrity matching the published bytes")
    missing = (hrefs - links.hrefs) | (images - links.images)
    if missing:
        raise ValueError(f"{path}: missing links {', '.join(sorted(missing))}")

    prefix = f"{base}/"
    for link in sorted(links.hrefs | links.images):
        url = urlsplit(link)
        if url.scheme in {"http", "https"} and url.netloc:
            continue
        if url.scheme or url.netloc or not url.path.startswith(prefix):
            raise ValueError(f"{path}: link outside the site base path: {link}")
        target = site / url.path.removeprefix(prefix)
        if url.path.endswith("/"):
            target /= "index.html"
        if not target.resolve().is_relative_to(site) or not target.is_file():
            raise ValueError(f"{path}: broken link: {link}")
    return links


def pdf_trailer_ids(pdf: Path) -> tuple[UUID, UUID]:
    data = pdf.read_bytes()
    start = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", data)
    trailer = data[int(start[1]):].split(b"stream", 1)[0] if start else b""
    ids = re.search(rb"/ID\s*\[\s*<([0-9a-fA-F]{32})>\s*<([0-9a-fA-F]{32})>\s*\]", trailer)
    if not ids:
        raise ValueError(f"{pdf}: missing PDF trailer IDs")
    return UUID(ids[1].decode()), UUID(ids[2].decode())


def pdf_fields(pdf: Path) -> tuple[str | None, str | None, str | None]:
    """Read the actual Catalog language and raw Info dates with LuaTeX's PDF parser."""
    try:
        output = command(["texlua", str(ROOT / "scripts" / "pdf-fields.lua"), str(pdf)])
        language, created, modified = output.splitlines()
        values = []
        for field in (language, created, modified):
            if field == "-":
                values.append(None)
            else:
                value = bytes.fromhex(field)
                encoding = "utf-16" if value.startswith((b"\xfe\xff", b"\xff\xfe")) else "ascii"
                values.append(value.decode(encoding))
        return values[0], values[1], values[2]
    except ValueError as error:
        raise ValueError(f"{pdf}: invalid PDF Catalog or Info fields ({error})") from error


def check_pdf_dates(pdf: Path, guide: Guide, created: str | None, modified: str | None,
                    metadata: ElementTree.Element, namespaces: dict[str, str]) -> None:
    if (created, modified) != (pdf_date(guide.publication_date), pdf_date(guide.update_date)):
        raise ValueError(f"{pdf}: PDF Info dates must match declared material dates")
    publication = guide.publication_date.isoformat() if guide.publication_date else None
    updated = guide.update_date.isoformat() if guide.update_date else None
    for name, expected in (("CreateDate", publication), ("ModifyDate", updated), ("MetadataDate", updated)):
        tag = f"{{{namespaces['xmp']}}}{name}"
        values = [element.text for element in metadata.iter(tag)]
        values.extend(element.attrib[tag] for element in metadata.iter() if tag in element.attrib)
        if values != ([expected] if expected else []):
            raise ValueError(f"{pdf}: XMP {name} must match declared material dates")
    dc_date = f"{{{namespaces['dc']}}}date"
    dates = metadata.findall(".//dc:date", namespaces)
    values = metadata.findall(".//dc:date/rdf:Seq/rdf:li", namespaces)
    if (len(dates) != (1 if publication else 0)
            or [value.text for value in values] != ([publication] if publication else [])
            or any(dc_date in element.attrib for element in metadata.iter())):
        raise ValueError(f"{pdf}: XMP dc:date must match declared publication date")


def check_pdf_metadata(pdf: Path, info: str, guide: Guide, language: str) -> None:
    namespaces = {
        "dc": "http://purl.org/dc/elements/1.1/",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "xmp": "http://ns.adobe.com/xap/1.0/",
        "xmpMM": "http://ns.adobe.com/xap/1.0/mm/",
        "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
    }
    try:
        metadata = ElementTree.fromstring(command(["pdfinfo", "-meta", str(pdf)]))
    except ElementTree.ParseError as error:
        raise ValueError(f"{pdf}: invalid XMP metadata ({error})") from error
    title = re.search(r"^Title:[ \t]*(\S[^\n]*)$", info, re.MULTILINE)
    if (not title or metadata.findtext(".//dc:title/rdf:Alt/rdf:li", namespaces=namespaces) != title[1]
            or not re.search(r"^Author:[ \t]*Sergey Zhunkov$", info, re.MULTILINE)
            or metadata.findtext(".//dc:creator/rdf:Seq/rdf:li", namespaces=namespaces) != "Sergey Zhunkov"
            or metadata.findtext(".//dc:rights/rdf:Alt/rdf:li", namespaces=namespaces) != "Sergey Zhunkov. CC BY 4.0."
            or metadata.findtext(".//xmpRights:WebStatement", namespaces=namespaces) != CC_BY_URL
            or metadata.findtext(".//dc:language/rdf:Bag/rdf:li", namespaces=namespaces) != language):
        raise ValueError(f"{pdf}: invalid title, author, copyright, license or language metadata")
    catalog_language, created, modified = pdf_fields(pdf)
    if catalog_language != language:
        raise ValueError(f"{pdf}: PDF Catalog language must be {language}")
    check_pdf_dates(pdf, guide, created, modified, metadata, namespaces)

    document = document_id(guide, language)
    document_value = metadata.findtext(".//xmpMM:DocumentID", namespaces=namespaces)
    instance_value = metadata.findtext(".//xmpMM:InstanceID", namespaces=namespaces) or ""
    if document_value != f"uuid:{document}" or not instance_value.startswith("uuid:"):
        raise ValueError(f"{pdf}: missing or invalid document or instance ID")
    try:
        instance = UUID(instance_value.removeprefix("uuid:"))
    except ValueError as error:
        raise ValueError(f"{pdf}: invalid instance ID") from error
    if instance.version != 5 or instance == document:
        raise ValueError(f"{pdf}: invalid instance ID")
    if pdf_trailer_ids(pdf) != (document, instance):
        raise ValueError(f"{pdf}: trailer IDs must match document and instance metadata")


def svg_absolute_length(value: str) -> float:
    # SVG intrinsic lengths use CSS absolute units. Unitless values are pixels.
    length = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(px|pt|pc|in|cm|mm|q)?",
                          value.strip(), re.IGNORECASE)
    if length is None:
        raise ValueError("expected an absolute SVG length")
    scales = {"px": 1, "pt": 96 / 72, "pc": 16, "in": 96, "cm": 96 / 2.54,
              "mm": 96 / 25.4, "q": 96 / 101.6}
    pixels = float(length[1]) * scales[(length[2] or "px").lower()]
    if not math.isfinite(pixels) or pixels <= 0:
        raise ValueError("expected a positive, finite SVG length")
    return pixels


def check_artwork(pdf: Path, svg: Path, guide: Guide, language: str) -> None:
    info = command(["pdfinfo", "-enc", "UTF-8", str(pdf)], env=os.environ | {"LC_ALL": "C"})
    size = re.search(r"^Page size:\s*([\d.]+) x ([\d.]+) pts", info, re.MULTILINE)
    width, height = map(float, size.groups()) if size else (0, 0)
    short, long = sorted((width, height))
    a4 = abs(short - 595.28) < 0.5 and abs(long - 841.89) < 0.5
    if not a4 or not re.search(r"^Pages:\s*1\s*$", info, re.MULTILINE):
        raise ValueError(f"{pdf}: expected a single A4 page")
    rotation = re.search(r"^Page rot:[ \t]*([+-]?\d+)[ \t]*$", info, re.MULTILINE)
    if rotation is None or int(rotation[1]) % 90:
        raise ValueError(f"{pdf}: expected a page rotation in multiples of 90 degrees")
    if int(rotation[1]) % 180:
        width, height = height, width
    if (width > height) != guide.landscape:
        raise ValueError(f"{pdf}: A4 orientation must match landscape in guide.toml")
    check_pdf_metadata(pdf, info, guide, language)
    image = ElementTree.parse(svg).getroot()
    if image.tag != "{http://www.w3.org/2000/svg}svg" or not len(image):
        raise ValueError(f"{svg}: expected a nonempty SVG")
    try:
        image_width = svg_absolute_length(image.get("width", ""))
        image_height = svg_absolute_length(image.get("height", ""))
    except ValueError as error:
        raise ValueError(f"{svg}: invalid SVG intrinsic dimensions") from error
    preview_width, preview_height = guide_card_preview_size(guide)
    if not math.isclose(image_width / image_height, preview_width / preview_height, rel_tol=0.002):
        raise ValueError(f"{svg}: SVG aspect ratio must match the A4 card preview")


def check_section_icon(path: Path) -> None:
    image = ElementTree.parse(path).getroot()
    namespace = "{http://www.w3.org/2000/svg}"
    if image.tag != namespace + "svg":
        raise ValueError(f"{path}: expected an SVG section icon")
    try:
        x, y, width, height = map(float, image.get("viewBox", "").replace(",", " ").split())
    except ValueError as error:
        raise ValueError(f"{path}: invalid section icon viewBox") from error
    if not all(map(math.isfinite, (x, y, width, height))) or width <= 0 or height <= 0:
        raise ValueError(f"{path}: invalid section icon viewBox")
    if not any(element.tag == namespace + "path" and element.get("d") for element in image.iter()):
        raise ValueError(f"{path}: expected a nonempty section icon")


def element_text(element: ElementTree.Element | None) -> str:
    return "".join(element.itertext()) if element is not None else ""


def check_navigation_accessibility(path: Path, *elements: ElementTree.Element) -> None:
    for element in elements:
        if ("hidden" in element.attrib or "inert" in element.attrib
                or (element.get("aria-hidden") or "").strip().lower() == "true"):
            raise ValueError(f"{path}: hidden or inert navigation element: {element.tag}")
        if element.tag in {"a", "summary"} and (
            element.get("tabindex", "0").strip() != "0"
            or (element.get("aria-disabled") or "").strip().lower() == "true"
        ):
            raise ValueError(f"{path}: navigation element is outside normal keyboard navigation: {element.tag}")


def check_navigation(
    path: Path, links: PageLinks, language: str, base: str, sections: list[Section], target: Guide | Section | None,
) -> None:
    labels = LANGUAGES[language]
    header = links.header
    brand = header.find("a[@class='brand']") if header is not None else None
    if brand is None or brand.get("href") != f"{base}/{language}/" or element_text(brand) != labels["brand"]:
        raise ValueError(f"{path}: invalid site brand link")
    controls = header.find("div[@class='header-navigation']")
    disclosure = controls.find("nav[@class='section-navigation']") if controls is not None else None
    menu = disclosure.find("details[@class='section-menu']") if disclosure is not None else None
    if (disclosure is None or disclosure.get("aria-label") != labels["sections"] or menu is None
            or "open" in menu.attrib or len(menu) != 2 or menu[0].tag != "summary"
            or "aria-expanded" in menu[0].attrib or menu[0].get("role", "button") != "button"
            or element_text(menu[0]) != labels["sections"] or menu[1].tag != "ul"):
        raise ValueError(f"{path}: invalid section menu disclosure")
    check_navigation_accessibility(path, links.document, links.body, header, brand, controls, disclosure,
                                   menu, menu[0], menu[1])
    if links.section_menu_scripts != [({"id": "section-menu-behavior"}, section_menu_script())]:
        raise ValueError(f"{path}: unexpected or missing section menu script")

    # Derive the expected section from the material metadata independently of
    # current_section(), which supplies the generator's menu and breadcrumbs.
    active_slug = None
    if isinstance(target, Guide):
        active_slug = target.section.slug if target.section else OTHER_SECTION
    elif isinstance(target, Section):
        active_slug = target.slug
    expected = []
    for section in sorted(sections, key=lambda section: section_sort_key(section, language)):
        current = None
        if section.slug == active_slug:
            current = "page" if isinstance(target, Section) else "location"
        expected.append((f"{base}/{section.route(language)}", section.names[language], current))
    items = []
    for item in menu[1]:
        link = item.find("a")
        if item.tag != "li" or len(item) != 1 or link is None:
            raise ValueError(f"{path}: invalid section menu item")
        check_navigation_accessibility(path, item, link)
        items.append((link.get("href"), element_text(link), link.get("aria-current")))
    if items != expected:
        raise ValueError(f"{path}: invalid section menu order, links or active section")

    switcher = controls.find("nav[@class='language-switcher']")
    other = "ru" if language == "en" else "en"
    switch = switcher.find("a") if switcher is not None else None
    if (switcher is None or switcher.get("aria-label") != labels["switcher"] or switch is None
            or switch.get("href") != f"{base}/{page_route(other, target)}"
            or switch.get("lang") != other or element_text(switch) != LANGUAGES[other]["name"]):
        raise ValueError(f"{path}: invalid localized header language switch")
    check_navigation_accessibility(path, switcher, switch)

    trails = links.main.findall("nav[@class='breadcrumbs']") if links.main is not None else []
    if target is None:
        if trails:
            raise ValueError(f"{path}: unexpected breadcrumbs")
    else:
        if len(trails) != 1 or trails[0].get("aria-label") != labels["breadcrumbs"]:
            raise ValueError(f"{path}: missing or invalid breadcrumb navigation")
        listing = trails[0].find("ol")
        # The validator derives the trail from the target and registry. A
        # defect in breadcrumb_trail() must not validate its own wrong output.
        expected_trail: list[tuple[str, str | None]] = [(labels["home"], f"{language}/")]
        if isinstance(target, Guide):
            section = next((section for section in sections if section.slug == active_slug), None)
            if section is None:
                raise ValueError(f"{path}: guide is missing its published section")
            expected_trail.append((section.names[language], section.route(language)))
            expected_trail.append((target.text[language]["title"], None))
        else:
            expected_trail.append((target.names[language], None))
        if listing is None or len(listing) != len(expected_trail):
            raise ValueError(f"{path}: invalid breadcrumb length")
        check_navigation_accessibility(path, links.main, trails[0], listing)
        for item, (title, route) in zip(listing, expected_trail):
            if item.tag != "li" or len(item) != 1 or element_text(item[0]) != title:
                raise ValueError(f"{path}: invalid breadcrumb label")
            crumb = item[0]
            check_navigation_accessibility(path, item, crumb)
            if route is None:
                if crumb.tag != "span" or crumb.get("aria-current") != "page":
                    raise ValueError(f"{path}: missing current breadcrumb")
            elif (crumb.tag != "a" or crumb.get("href") != f"{base}/{route}" or "aria-current" in crumb.attrib):
                raise ValueError(f"{path}: invalid breadcrumb link")

    attribution = links.footer.find("p") if links.footer is not None else None
    license_link = attribution.find("a[@rel='license']") if attribution is not None else None
    if (license_link is None or license_link.get("href") != CC_BY_URL
            or element_text(attribution) != f'Sergey Zhunkov · {labels["license_scope"]} CC BY 4.0.'):
        raise ValueError(f"{path}: invalid shared footer attribution")


def valid_guide_card_image(image: ElementTree.Element | None, guide: Guide, language: str, route: str) -> bool:
    width, height = guide_card_preview_size(guide)
    return image is not None and image.attrib == {
        "src": route + guide.filename(language, "svg"),
        "width": str(width),
        "height": str(height),
        "alt": "",
        "loading": "lazy",
    }


def check_catalog_content(
    path: Path, links: PageLinks, groups: list[tuple[Section, list[Guide]]], language: str, base: str,
) -> None:
    labels = LANGUAGES[language]
    main = links.main
    intro = main.find("div[@class='catalog-intro']") if main is not None else None
    listing = main.find("ul[@class='section-catalog']") if main is not None else None
    title = intro.find("h1") if intro is not None else None
    description = intro.find("p") if intro is not None else None
    recent = main.find("section[@class='recently-published']") if main is not None else None
    if (intro is None or listing is None or recent is None or list(main) != [intro, listing, recent]
            or list(intro) != [title, description] or element_text(title) != labels["catalog"]
            or element_text(description) != labels["catalog_description"]):
        raise ValueError(f"{path}: invalid localized catalog introduction or layout")
    check_navigation_accessibility(path, main, listing, *intro.iter())
    anchors = Counter(element.get("id") for element in links.document.iter() if element.get("id") is not None)
    ordered = sorted(groups, key=lambda item: section_sort_key(item[0], language))
    if len(listing) != len(ordered):
        raise ValueError(f"{path}: incorrect catalog section card count")
    for item, (section, members) in zip(listing, ordered):
        card = item.find("a[@class='section-card']")
        icon = card.find("img") if card is not None else None
        heading = card.find("div/h2") if card is not None else None
        count = card.find("div/p[@class='section-card-count']") if card is not None else None
        if (item.tag != "li" or len(item) != 1 or card is None or card.get("href") != f"{base}/{section.route(language)}"
                or icon is None or icon.attrib != {"src": f"{base}/{section.icon_route}", "width": "48", "height": "48", "alt": ""}
                or heading is None or element_text(heading) != section.names[language]
                or heading.get("id") != section.catalog_anchor or anchors[section.catalog_anchor] != 1
                or element_text(count) != material_count(language, len(members))):
            raise ValueError(f"{path}: invalid or out-of-order catalog section card for {section.slug}")
        check_navigation_accessibility(path, item, *card.iter())

    heading = recent.find("h2")
    recent_list = recent.find("ul[@class='section-guide-list']")
    expected = recently_published_guides([guide for _, members in groups for guide in members])
    if (heading is None or recent_list is None or list(recent) != [heading, recent_list]
            or element_text(heading) != labels["recently_published"] or len(recent_list) != len(expected)):
        raise ValueError(f"{path}: incorrect recently published block")
    check_navigation_accessibility(path, *recent.iter())
    for item, guide in zip(recent_list, expected):
        card = item.find("a[@class='section-guide-card']")
        route = f"{base}/{guide.route(language)}"
        copy = guide.text[language]
        if (item.tag != "li" or card is None or list(item) != [card]
                or card.get("href") != route):
            raise ValueError(f"{path}: invalid or out-of-order recently published card for {guide.slug}")
        image = card.find("img")
        content = card.find("div")
        title = content.find("h3") if content is not None else None
        description = content.find("p") if content is not None else None
        if (image is None or content is None or list(card) != [image, content]
                or list(content) != [title, description]
                or not valid_guide_card_image(image, guide, language, route)
                or element_text(title) != copy["title"] or element_text(description) != copy["description"]):
            raise ValueError(f"{path}: invalid recently published card content for {guide.slug}")


def check_section_content(
    path: Path, links: PageLinks, section: Section, guides: list[Guide], language: str, base: str,
) -> None:
    if links.main is None:
        raise ValueError(f"{path}: missing section main content")
    intro = links.main.find("div[@class='section-intro']")
    if (intro is None or intro.find("img[@class='section-icon']") is None
            or intro.find("img[@class='section-icon']").get("src") != f"{base}/{section.icon_route}"
            or element_text(intro.find("div/h1")) != section.names[language]
            or element_text(intro.find("div/p")) != section.descriptions[language]
            or element_text(intro.find("div/p[@class='section-count']")) != material_count(language, len(guides))):
        raise ValueError(f"{path}: invalid localized section header")
    listing = links.main.find("ul[@class='section-guide-list']")
    members = sorted_section_guides(guides, language)
    if listing is None or len(listing) != len(members):
        raise ValueError(f"{path}: incorrect section card count")
    for item, guide in zip(listing, members):
        card = item.find("a[@class='section-guide-card']")
        route = f"{base}/{guide.route(language)}"
        copy = guide.text[language]
        if (item.tag != "li" or len(item) != 1 or card is None or card.get("href") != route
                or not valid_guide_card_image(card.find("img"), guide, language, route)
                or element_text(card.find("div/h2")) != copy["title"]
                or element_text(card.find("div/p")) != copy["description"]):
            raise ValueError(f"{path}: invalid or out-of-order section card for {guide.slug}")


def check_crawl_files(site: Path, pages: dict[str, PageLinks]) -> None:
    path = site / "sitemap.xml"
    robots = site / "robots.txt"
    for crawl_file in (path, robots):
        if not crawl_file.resolve().is_relative_to(site.resolve()) or not crawl_file.is_file():
            raise ValueError(f"{crawl_file}: crawl file must be a file inside the generated site")
    sitemap = ElementTree.parse(path).getroot()
    if sitemap.tag != f"{{{SITEMAP_NS}}}urlset":
        raise ValueError(f"{path}: expected a sitemap urlset")
    urls = []
    for entry in sitemap:
        if entry.tag != f"{{{SITEMAP_NS}}}url" or len(entry) != 1:
            raise ValueError(f"{path}: invalid sitemap entry")
        location = entry[0]
        if location.tag != f"{{{SITEMAP_NS}}}loc" or not location.text or len(location):
            raise ValueError(f"{path}: missing or invalid loc")
        urls.append(location.text)
    canonical_urls = []
    for url, page in pages.items():
        if page.canonicals != [url]:
            raise ValueError(f"{path}: inconsistent canonical URL for {url}")
        target = site / url.removeprefix(PUBLIC_SITE_URL) / "index.html"
        if (not url.startswith(PUBLIC_SITE_URL) or not target.resolve().is_relative_to(site.resolve())
                or not target.is_file()):
            raise ValueError(f"{path}: sitemap URL has no generated page: {url}")
        canonical_urls.extend(page.canonicals)
        for language, alternate_url in page.alternates:
            alternate = pages.get(alternate_url)
            if (alternate is None or alternate.language != language
                    or Counter(alternate.alternates) != Counter(page.alternates)):
                raise ValueError(f"{path}: non-reciprocal alternate language URL for {url}: {alternate_url}")
    if Counter(urls) != Counter(canonical_urls):
        raise ValueError(f"{path}: expected exactly the canonical catalog, section and guide URLs")
    if robots.read_text(encoding="utf-8").splitlines() != [
        "User-agent: *", "Disallow:", "", f"Sitemap: {PUBLIC_SITE_URL}sitemap.xml",
    ]:
        raise ValueError(f"{robots}: invalid crawl directives or public sitemap URL")


def validate(site: Path, guides: list[Guide], base: str) -> None:
    if (site / ".nojekyll").exists():
        raise ValueError(f"{site}: unexpected .nojekyll")
    expected_pages = {"index.html", *(route + "index.html" for route in published_routes(guides))}
    actual_pages = {path.relative_to(site).as_posix() for path in site.rglob("*.html") if path.is_file()}
    unexpected_pages = actual_pages - expected_pages
    if unexpected_pages:
        raise ValueError(f"{site}: unexpected HTML pages: {', '.join(sorted(unexpected_pages))}")
    missing_pages = expected_pages - actual_pages
    if missing_pages:
        raise ValueError(f"{site}: missing HTML pages: {', '.join(sorted(missing_pages))}")
    groups = published_sections(guides)
    sections = [section for section, _ in groups]
    for section in sections:
        icon = site / section.icon_route
        if not icon.is_file() or not icon.resolve().is_relative_to(site.resolve()):
            raise ValueError(f"{icon}: missing or invalid section icon file")
        check_section_icon(icon)
    english_catalog = f"{base}/en/"
    stylesheet = stylesheet_url(site, base)
    check_page(
        site, "index.html", "en", base,
        {english_catalog, f"{base}/ru/"}, set(),
        stylesheet=stylesheet, language_switch_href=f"{base}/ru/", sections=sections, redirect=english_catalog,
    )
    pages = {}
    for language in LANGUAGES:
        other = "ru" if language == "en" else "en"
        catalog_links = {f"{base}/{language}/", f"{base}/{other}/"}
        catalog_previews = {f"{base}/{section.icon_route}" for section in sections}
        for guide in recently_published_guides(guides):
            route = guide.route(language)
            catalog_links.add(f"{base}/{route}")
            catalog_previews.add(f"{base}/{route}{guide.filename(language, 'svg')}")
        for guide in guides:
            route = guide.route(language)
            pdf = route + guide.filename(language, "pdf")
            svg = route + guide.filename(language, "svg")
            guide_links = {
                f"{base}/{language}/", f"{base}/{guide.route(other)}", f"{base}/{pdf}", f"{base}/{svg}",
            }
            if guide.related is not None:
                guide_links.add(f"{base}/{language}/{guide.related}/")
            pages[PUBLIC_SITE_URL + route] = check_page(
                site, f"{route}index.html", language, base,
                guide_links,
                {f"{base}/{svg}"},
                stylesheet=stylesheet,
                language_switch_href=f"{base}/{guide.route(other)}",
                target=guide, sections=sections,
            )
            check_artwork(site / pdf, site / svg, guide, language)
        for section, members in groups:
            route = section.route(language)
            catalog_links.add(f"{base}/{route}")
            section_links = {f"{base}/{language}/", f"{base}/{section.route(other)}"}
            section_links.update(f"{base}/{guide.route(language)}" for guide in members)
            section_previews = {f"{base}/{section.icon_route}"}
            section_previews.update(
                f"{base}/{guide.route(language)}{guide.filename(language, 'svg')}" for guide in members
            )
            path = f"{route}index.html"
            links = check_page(site, path, language, base, section_links, section_previews,
                               stylesheet=stylesheet, language_switch_href=f"{base}/{section.route(other)}",
                               target=section, sections=sections)
            check_section_content(site / path, links, section, members, language, base)
            pages[public_url(route)] = links
        pages[f"{PUBLIC_SITE_URL}{language}/"] = check_page(
            site, f"{language}/index.html", language, base,
            catalog_links, catalog_previews,
            stylesheet=stylesheet, language_switch_href=f"{base}/{other}/", sections=sections,
        )
        check_catalog_content(site / language / "index.html", pages[f"{PUBLIC_SITE_URL}{language}/"],
                              groups, language, base)
    check_crawl_files(site, pages)


def check(guides: list[Guide], base: str) -> None:
    validate(DIST, guides, base)
    print(f"Checked {len(guides)} guide(s) in both languages under {base}/")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "check"))
    args = parser.parse_args()
    base = os.environ.get("BASE_PATH", "/")
    if not re.fullmatch(r"(?:/[A-Za-z0-9][A-Za-z0-9._~-]*)*/?", base):
        parser.error("BASE_PATH must be an absolute URL path, such as / or /preview")
    action = build if args.command == "build" else check
    try:
        BUILD.mkdir(exist_ok=True)
        with (BUILD / "site.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            action(read_guides(), base.rstrip("/"))
    except (OSError, ValueError, ElementTree.ParseError) as error:
        parser.exit(1, f"{args.command}: {error}\n")


if __name__ == "__main__":
    main()
