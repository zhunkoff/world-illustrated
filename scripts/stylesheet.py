"""Identify the immutable stylesheet shared by the generated pages."""

import re


LEGACY_PATH = "assets/site.css"
VERSIONED_PATH = re.compile(r"assets/site\.([0-9a-f]{64})\.css")


def versioned_path(checksum: str) -> str:
    return f"assets/site.{checksum}.css"


def path_digest(path: str) -> str | None:
    match = VERSIONED_PATH.fullmatch(path)
    return match[1] if match else None


def active_path(paths, *, allow_legacy=False) -> str:
    # Reserve the stylesheet name regardless of case, then require its exact
    # canonical spelling. Otherwise an additional version can look like an
    # unrelated managed asset and bypass the immutability rules.
    candidates = [path for path in paths if path.lower() == LEGACY_PATH or (
        path.lower().startswith("assets/site.") and path.lower().endswith(".css") and path.count("/") == 1
    )]
    if len(candidates) != 1:
        raise ValueError("Expected exactly one active content-addressed stylesheet")
    path = candidates[0]
    if path_digest(path) is None and not (allow_legacy and path == LEGACY_PATH):
        raise ValueError(f"Invalid content-addressed stylesheet filename: {path}")
    return path
