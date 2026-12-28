"""Measure incremental publication against an isolated OpenSSH and HTTP server."""

from collections import Counter
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
import errno
from functools import partial, wraps
from hashlib import file_digest, sha1
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
from threading import Lock, Thread
import time
import zipfile
import zlib
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

from scripts import deploy_site as deploy, production_integrity as integrity, stylesheet
from scripts.run_deployment_benchmark import (ALL_SCENARIOS, CURRENT_SCENARIOS, NETWORK_PROFILES, SIZES, SCALE_SCENARIOS,
                                              initial_report, output_session, parse_args, require, write_atomic, write_report)

GUIDE = "unit-conversion"
LARGE_GUIDE = "us-presidents"
ADDED_GUIDE = "benchmark-added-guide"
LANGUAGES = ("en", "ru")
REPOSITORY_ID = 1489765577
BUILD_WORKFLOW_ID = 448573754
REPOSITORY_NAME = "zhunkoff/world-illustrated"
TARGET_SECONDS = {"repeat": 120, "single-file": 120, "guide-update": 300,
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


def verify_scaled_collection(source_site, scaled_site, source, scaled, templates, size):
    original_slugs = set(templates)
    additions = [(f"benchmark-{index:04d}", templates[index % len(templates)])
                 for index in range(size - len(templates))]
    expected_slugs = original_slugs | {slug for slug, _ in additions}
    verify_collection(scaled, expected_slugs)
    added = expected_slugs - original_slugs
    expected = {"added": {path for slug in added for path in guide_files(slug)},
                "changed": CATALOG_DELTA if added else set(), "removed": set()}
    require(fixture_delta(source, scaled) == expected, "Unexpected scaled fixture delta")
    if additions:
        verify_added_guides(source_site, scaled_site, additions)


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


def verify_added_guides(source, target, additions):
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

    sitemap = (source / "sitemap.xml").read_bytes()
    prefix, closing, suffix = sitemap.partition(b"</urlset>")
    require(closing and b"</urlset>" not in suffix, "Unexpected source sitemap ending")
    entries = [f"  <url>\n    <loc>https://{deploy.HOST}/{language}/{slug}/</loc>\n  </url>\n".encode()
               for slug, _ in additions for language in LANGUAGES]
    require((target / "sitemap.xml").read_bytes() == prefix + b"".join(entries) + closing + suffix,
            "Unexpected fixture sitemap")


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
    elif scenario in {"guide-update", "interrupted", "guide-update-large"}:
        changed = guide_files(LARGE_GUIDE if scenario == "guide-update-large" else GUIDE)
    elif scenario == "guide-add":
        added, changed = guide_files(ADDED_GUIDE), CATALOG_DELTA
        after_slugs = slugs | {ADDED_GUIDE}
    elif scenario == "guide-delete":
        removed, changed = guide_files(ADDED_GUIDE), CATALOG_DELTA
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
    actual = fixture_delta(before, after)
    expected = {"added": added, "removed": removed, "changed": changed}
    require(actual == expected, f"Unexpected {scenario} fixture delta: expected={expected}, observed={actual}")
    if scenario == "single-file":
        require((target / "robots.txt").read_bytes() == (base / "robots.txt").read_bytes() + b"\n# benchmark\n",
                "Unexpected single-file fixture payload")
    elif scenario in {"guide-update", "interrupted", "guide-update-large"}:
        for path in sorted(changed):
            verify_annotation((base / path).read_bytes(), target / path, "benchmark update")
    elif scenario == "guide-add":
        verify_added_guides(base, target, [(ADDED_GUIDE, GUIDE)])
    elif scenario == "guide-delete":
        verify_added_guides(target, base, [(ADDED_GUIDE, GUIDE)])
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
        for template, slugs in additions_by_template.items():
            card, = [card for card in cards if f'/{language}/{template}/' in card]
            html = html.replace(card, card + "\n" + "\n".join(card.replace(template, slug) for slug in slugs), 1)
        replace_file(catalog, html.encode())
    sitemap = site / "sitemap.xml"
    urls = "".join(f"  <url>\n    <loc>https://{deploy.HOST}/{language}/{slug}/</loc>\n  </url>\n"
                   for slug, _ in additions for language in LANGUAGES)
    replace_file(sitemap, sitemap.read_text().replace("</urlset>", urls + "</urlset>").encode())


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
            require(content_length is not None and content_length.isdecimal(), "Missing or invalid benchmark HTTP Content-Length")
            observation.responses.append({"target": target, "path": path, "exact": exact,
                                          "body_included": result.body is not None, "status": status,
                                          "sha256": digest, "bytes": body_bytes, "reported_bytes": result.size,
                                          "content_type": content_type, "content_length": int(content_length),
                                          "started": started, "completed": completed,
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

    def __init__(self):
        self.counts = Counter()
        self.active = False

    def instrument(self, target, names):
        for name in names:
            setattr(target, name, self.observe(name, getattr(target, name)))

    def observe(self, name, method):
        @wraps(method)
        def counted(*args, **kwargs):
            if self.active:
                return method(*args, **kwargs)
            self.counts[name] += 1
            self.active = True
            try:
                return method(*args, **kwargs)
            finally:
                self.active = False
        return counted


class ObservedMetrics(deploy.DeploymentMetrics):
    """Identify reads in the final verification pass without changing phase timing."""

    def __init__(self):
        super().__init__()
        self.phase_name = None
        self.verification_pass = 0

    @contextmanager
    def phase(self, name):
        previous = self.phase_name
        self.phase_name = name
        if name == "verification":
            self.verification_pass += 1
        try:
            with super().phase(name):
                yield
        finally:
            self.phase_name = previous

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
                        with socket.create_connection(("127.0.0.1", self.port), timeout=0.1):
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
    def connect(self, metrics, fail_at=None):
        import paramiko
        from paramiko.sftp import CMD_DATA, CMD_NAMES, CMD_READ, CMD_STATUS, CMD_WRITE

        class CountingSFTP(paramiko.SFTPClient):
            def __init__(self, channel):
                self.requests = Counter()
                self.scope = "metadata"
                self.opened = set()
                self.handles = {}
                self.uploads = []
                self.downloads = []
                self.wire_write_bytes = 0
                self.read_requests = {}
                self.wire_reads = Counter()
                self.missing_paths = set()
                self.client_operations = ClientOperations()
                super().__init__(channel)
                self.client_operations.instrument(self, (
                    "normalize", "lstat", "stat", "mkdir", "listdir", "listdir_attr", "open", "file",
                    "posix_rename", "rename", "remove", "unlink", "rmdir", "chmod", "chown", "truncate",
                    "readlink", "symlink", "utime", "get", "getfo", "put", "putfo",
                ))

            def _async_request(self, fileobj, request_type, *args):
                require(self.client_operations.active, f"Unobserved SFTP client operation: {CMD_NAMES[request_type]}")
                self.requests[f"{self.scope}:{CMD_NAMES[request_type]}"] += 1
                if request_type == CMD_WRITE:
                    self.wire_write_bytes += len(args[2])
                number = super()._async_request(fileobj, request_type, *args)
                if request_type == CMD_READ:
                    require(args[0] in self.handles, "SFTP read uses an unobserved file handle")
                    self.read_requests[number] = (self.handles[args[0]], self.scope, metrics.read_pass)
                return number

            def _read_packet(self):
                packet_type, payload = super()._read_packet()
                if packet_type == CMD_DATA:
                    require(len(payload) >= 8, "Invalid SFTP DATA response")
                    number, length = struct.unpack(">II", payload[:8])
                    require(number in self.read_requests and len(payload) == length + 8,
                            "SFTP DATA response differs from the observed read request")
                    self.wire_reads[self.read_requests.pop(number)] += length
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
                                                           "writelines", "flush"))
                return handle

            file = open

        with paramiko.SSHClient() as ssh:
            ssh.get_host_keys().add(f"[127.0.0.1]:{self.port}", self.host_key.get_name(), self.host_key)
            ssh.connect("127.0.0.1", port=self.port, username="root", pkey=self.key,
                        allow_agent=False, look_for_keys=False, timeout=10)
            with CountingSFTP.from_transport(ssh.get_transport()) as sftp:
                sftp.get_channel().settimeout(60)
                remote = ObservedRemote(sftp, metrics, fail_at)
                require(str(remote.root) == str(self.home / deploy.DOCUMENT_ROOT), "Unexpected SSH document root")
                yield remote


def observed_relative(path, root):
    path = Path(os.fsdecode(path))
    require(path.is_absolute() and ".." not in path.parts and path.is_relative_to(root) and path != root,
            f"Unexpected SFTP file path: {path}")
    return path.relative_to(root).as_posix()


def measure(ssh, http, command, operation, *, fail_at=None):
    metrics = ObservedMetrics()
    http.metrics = metrics
    with ssh.connect(metrics, fail_at) as remote:
        try:
            operation(remote)
        except InterruptedPublication:
            if fail_at is None:
                raise
            interrupted = True
        else:
            require(fail_at is None, "Planned interruption did not occur")
            interrupted = False
        requests = dict(remote.sftp.requests)
        client_operations = dict(remote.sftp.client_operations.counts)
        opened = remote.sftp.opened
        uploads = remote.sftp.uploads
        downloads = remote.sftp.downloads
        root = remote.root
        wire_write_bytes = remote.sftp.wire_write_bytes
        wire_reads = remote.sftp.wire_reads
        missing_paths = remote.sftp.missing_paths
        require(not remote.sftp.read_requests, "Outstanding SFTP read responses")
    result = metrics.snapshot(command)
    result.pop("started_monotonic")
    # Hash and classify completed writes independently after the timed operation.
    observed_uploads = [(observed_relative(path, root), data, scope) for path, data, scope in uploads]
    observed_downloads = [(observed_relative(path, root), data, scope, verification_pass)
                          for path, data, scope, verification_pass in downloads]
    wire_downloads = [{"path": observed_relative(path, root), "scope": scope, "verification_pass": verification_pass, "bytes": size}
                      for (path, scope, verification_pass), size in sorted(wire_reads.items())]
    missing = [{"path": observed_relative(path, root), "verification_pass": verification_pass}
               for path, verification_pass in sorted(missing_paths)]
    return {**result, **http.take(), "observed_client_operations": client_operations,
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
    require(roles == Counter(step["expected_upload_roles"]), "Unexpected staging upload roles")
    require(content == Counter(step["staged_content"]) == Counter(step["expected_staged_content"]),
            "Staged content does not match the delta")
    expected_hashes = step["expected_control_sha256"]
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
    uploads, numbered, main_dirs, retention_dirs = [], set(), set(), set()
    for path, data, scope in step.pop("observed_uploads"):
        if path == deploy.OPERATION_LOCK:
            lock = json.loads(data, object_pairs_hook=deploy.unique_object)
            require(isinstance(lock, dict) and lock.keys() == {"id", "run_id", "run_attempt"}
                    and isinstance(lock["id"], str) and re.fullmatch(r"[0-9a-f]{32}", lock["id"])
                    and lock["run_id"] is None and lock["run_attempt"] is None and data == deploy.json_bytes(lock),
                    "Invalid staged operation lock payload")
            role = "lock"
        else:
            match = re.fullmatch(r"(\.world-illustrated-stage-[0-9a-f]{32})/([^/]+)", path)
            require(match is not None, f"Unexpected SFTP upload path: {path}")
            directory, name = match.groups()
            if name == "retention":
                retention_dirs.add(directory)
                role = name
            else:
                main_dirs.add(directory)
                if re.fullmatch(r"0|[1-9][0-9]*", name):
                    numbered.add(int(name))
                    role = "manifest" if data == manifest else "content"
                else:
                    role = name
                require(role in {"content", "manifest", "pending", "probe", "replacement"},
                        f"Unexpected staging upload path: {path}")
            if role != "content":
                require(role in controls and data == controls[role], f"Unexpected staged control payload: {path}")
        uploads.append({"path": path, "role": role, "scope": scope, "bytes": len(data), "sha256": deploy.digest(data)})

    require(len(main_dirs) == int(manifest is not None) and len(retention_dirs) == int(retention is not None)
            and not main_dirs.intersection(retention_dirs), "Unexpected staging directory inventory")
    require(numbered == set(range(sum(expected.values()) + int(manifest is not None))),
            "Unexpected numbered staging files")
    step["verified_uploads"] = uploads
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


def verify_http_evidence(step, expected):
    requests = Counter((event["method"], event["target"], event["status"], event["verification_pass"])
                       for event in step["http_requests"])
    by_target = {event["target"]: event for event in step["http_requests"]}
    require(len(by_target) == len(step["http_requests"]), "Repeated HTTP server request target")
    order = set()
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
        verification_pass = event["verification_pass"]
        require(type(verification_pass) is int and verification_pass > 0 and verification_pass == step["verification_pass"] - 1,
                "HTTP response observed outside public verification pass")
        content_type = event["content_type"] if status == 200 and stylesheet.path_digest(path) is not None else None
        responses["GET", target, status, verification_pass] += 1
        observed[path, exact, event["body_included"], status, digest, content_type] += 1
    require(requests == responses, "Actual HTTP server requests differ from completed client responses")
    require(observed == expected, "HTTP response evidence differs from required public verification checks")
    if expected:
        manifests = sorted((event for event in step["http_responses"] if event["path"] == deploy.MANIFEST),
                           key=lambda event: event["started"])
        first, last = manifests
        require(all(event["started"] > first["completed"] for event in step["http_responses"] if event is not first)
                and all(event["completed"] < last["started"] for event in step["http_responses"] if event is not last),
                "HTTP manifest checks must bracket all other public verification requests")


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
        verify_http_evidence(step, expected)
    state = "before" if sample["scenario"] == "interrupted" else "after"
    retained = sorted(path for path, values in affected.items() if values[state] is None and stylesheet.path_digest(path) is not None)
    expected_audit = {"checked_public_files": sample[f"public_files_{state}"],
                      "retained_stylesheets": retained, "manifest_sha256": sample[f"manifest_{state}_sha256"]}
    require(sample.get("verified_release") == expected_audit, "Final release audit summary differs from verified workload")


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
    require(isinstance(entries, dict) and entries.keys() == retained.keys(),
            "Retired stylesheet registry differs from the expected retained paths")
    for path, timestamp in entries.items():
        require(isinstance(timestamp, str), f"Invalid stylesheet retirement time: {path}")
        moment = datetime.fromisoformat(timestamp)
        require(moment.utcoffset() == timedelta(0) and moment.isoformat() == timestamp,
                f"Invalid stylesheet retirement time: {path}")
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
    return saved, {"seconds": time.monotonic() - started, "archive_bytes": archive.stat().st_size,
                   "archive_sha256": checksum}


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


def sample(ssh, base, target, before, after, commit, scenario, size, number, backup):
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
    target_commit = sha1(f"benchmark:{commit}:{size}:{scenario}:{number}".encode()).hexdigest()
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
    outcome["verified"] = True
    shutil.rmtree(saved)
    backup.with_suffix(".zip").unlink()
    return outcome


def scenarios(base, directory, size, selected):
    if "repeat" in selected:
        yield "repeat", base, base, size
    for name in ("single-file", "guide-update", "guide-update-large", "guide-add", "css"):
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


def latency(ssh, count=20):
    readings = []
    with ssh.connect(ObservedMetrics()) as remote:
        for _ in range(count):
            started = time.monotonic()
            remote.sftp.lstat(str(remote.root))
            readings.append(time.monotonic() - started)
        # Separately probe sustained SFTP file payload transfer in each direction.
        probe = remote.root / ".benchmark-network-probe"
        data = bytes(1024 * 1024)
        try:
            started = time.monotonic()
            with remote.sftp.open(str(probe), "wb") as handle:
                handle.write(data)
            upload_seconds = time.monotonic() - started
            started = time.monotonic()
            with remote.sftp.open(str(probe), "rb") as handle:
                observed = handle.read()
            download_seconds = time.monotonic() - started
            require(observed == data, "SFTP calibration payload differs")
        finally:
            remote.sftp.remove(str(probe))
    return {"samples": count, "median_seconds": statistics.median(readings),
            "probe_bytes": len(data), "upload_seconds": upload_seconds, "download_seconds": download_seconds,
            "min_seconds": min(readings), "max_seconds": max(readings)}


def verify_scalability(samples):
    result = {}
    for scenario in ("repeat", "single-file", "guide-update", "guide-update-large"):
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
    code = [Path(__file__), Path(deploy.__file__), Path(integrity.__file__), Path(stylesheet.__file__),
            Path(require.__code__.co_filename)]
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
        report["network_profile"] = network_profile(args.profile)
        verify_qdisc(args.profile, report["network_profile"], report["network_profile"]["qdisc_before"])
        run_benchmark(args, report, log_path)
        report["network_profile"]["qdisc_after"] = qdisc_stats()
        verify_qdisc(args.profile, report["network_profile"], report["network_profile"]["qdisc_after"])
        verify_matrix(report["samples"], plan)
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
        ssh = OpenSSH(work, home)
        with ssh.server():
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
                        queue_before = qdisc_stats()
                        verify_qdisc(args.profile, report["network_profile"], queue_before)
                        with log_path.open("a") as log, redirect_stdout(log):
                            print(f"Measuring {count} materials: {name} ({number}/{args.repeats})", flush=True)
                            result = sample(ssh, before_site, after_site, inventories[before_site],
                                            inventories[after_site], args.commit, name, count, number, backup)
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
                        verify_qdisc(args.profile, report["network_profile"], result["network_qdisc_after"])
                        result["fixture_before"] = fixture_stats[before_site]
                        result["fixture_after"] = fixture_stats[after_site]
                        verify_sample_metrics(result)
                        report["samples"].append(result)
                        if "sftp_lstat_latency" not in report["environment"]:
                            report["environment"]["sftp_lstat_latency"] = latency(ssh)
                        write_report(args.output, report)
                        shutil.rmtree(backup)
                shutil.rmtree(directory)
        require(report["samples"], "Requested sizes and scenarios produced no samples")


if __name__ == "__main__":
    main()
