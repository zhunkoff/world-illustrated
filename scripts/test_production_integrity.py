"""Cover integrity checks, release records and concurrent publication."""

from dataclasses import replace
from contextlib import contextmanager, redirect_stdout, redirect_stderr
from email.message import Message
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Thread, Event
import time
from urllib.error import HTTPError
import zipfile
import unittest
from unittest.mock import MagicMock, Mock, patch

from scripts import deploy_site as deploy, stylesheet
from scripts import production_integrity as integrity
from scripts import github_api_transport as transport


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.files = {path: path.encode() for path in deploy.FIXED_FILES | {"assets/future.js"}}
        self.manifest = deploy.json_bytes({"commit": self.commit, "files": {
            path: deploy.digest(data) for path, data in self.files.items()
        }})
        self.github = Mock(spec=integrity.GitHub)
        self.github.repo = "zhunkoff/world-illustrated"
        self.production = {"id": 12}
        self.record = {"id": 34, "task": integrity.RECORD_TASK, "sha": self.commit,
                       "payload": {"schema": 1, "commit": self.commit,
                                   "manifest_sha256": deploy.digest(self.manifest),
                                   "production_deployment_id": self.production["id"]}}
        self.baseline_record = None
        self.github.latest_deployment.side_effect = lambda environment: {
            "production": self.production, integrity.RECORD_ENVIRONMENT: self.record,
            integrity.BASELINE_ENVIRONMENT: self.baseline_record,
        }[environment]
        self.github.latest_status.return_value = {"id": 56, "state": "success"}
        self.github.previous_production_attempts.side_effect = lambda anchor, latest: [latest]
        self.responses = {deploy.MANIFEST: self.response(self.manifest),
                          deploy.PENDING: integrity.Response(404),
                          deploy.OPERATION_LOCK: integrity.Response(404)}
        self.responses.update({path: self.response(data) for path, data in self.files.items()})
        self.fetch = Mock(side_effect=lambda path, **kwargs: self.responses.get(path, integrity.Response(404)))

    @staticmethod
    def response(data):
        return integrity.Response(200, sha256(data).hexdigest(), len(data), data)

    def audit(self):
        return integrity.audit(self.github, workers=2, fetch=self.fetch)

    def update_manifest(self, data):
        self.record["payload"]["manifest_sha256"] = deploy.digest(data)
        self.responses[deploy.MANIFEST] = self.response(data)

    def test_release_http_checks_retry_transient_failures(self):
        ok = integrity.Response(200, deploy.digest(b"file"), 4)
        metrics = deploy.DeploymentMetrics()
        with (patch.object(integrity, "fetch_public", side_effect=[integrity.Response(503),
                                                                   integrity.Response(None), ok]) as fetch,
              patch.object(integrity.time, "sleep") as sleep):
            self.assertEqual(integrity.fetch_release("assets/site.css", metrics=metrics), ok)
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual([call.args for call in sleep.call_args_list], [(1,), (2,)])
        timings = metrics.operation_timings()["other"]["https"]["operations"]
        self.assertEqual(timings["GET"]["count"], 3)
        self.assertEqual(timings["retry_wait"]["count"], 2)
        with (patch.object(integrity, "fetch_public", return_value=integrity.Response(404)) as fetch,
              patch.object(integrity.time, "sleep") as sleep):
            self.assertEqual(integrity.fetch_release("removed").status, 404)
            fetch.assert_called_once()
            sleep.assert_not_called()

    def test_production_api_reuses_connection_and_retries_only_get(self):
        metrics = deploy.DeploymentMetrics()
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.return_value = b'{"id": 42}'
        factory = Mock()
        connection = factory.return_value
        connection.getresponse.return_value = response
        connection.request.side_effect = [OSError("stale connection"), None, None, OSError("uncertain delivery")]
        client = transport.GitHubHTTP(metrics, "test-secret", factory)
        self.assertEqual(client.request("owner/repo", "deployments", None), {"id": 42})
        self.assertEqual(client.request("owner/repo", "deployments", {"ref": "main"}), {"id": 42})
        with self.assertRaisesRegex(OSError, "uncertain delivery"):
            client.request("owner/repo", "deployments", {"ref": "main"})
        factory.assert_called_once_with(metrics)
        self.assertEqual(connection.request.call_count, 4)
        self.assertEqual([call.args[0] for call in connection.request.call_args_list], ["GET", "GET", "POST", "POST"])
        self.assertEqual(connection.request.call_args_list[2].kwargs["headers"]["Cache-Control"], "no-cache")
        self.assertEqual(connection.request.call_args_list[2].kwargs["headers"]["Authorization"], "Bearer test-secret")
        self.assertEqual(connection.close.call_count, 2)
        timings = metrics.operation_timings()["other"]["github_api"]["operations"]
        self.assertEqual((timings["GET deployments"]["count"], timings["GET deployments"]["exceptions"]), (2, 1))
        self.assertEqual((timings["POST deployments"]["count"], timings["POST deployments"]["exceptions"]), (2, 1))
        self.assertNotIn("test-secret", str(metrics.operation_timings()))

    def test_production_api_rejects_redirect_without_replaying_mutation(self):
        factory = Mock()
        response = MagicMock(status=302)
        response.__enter__.return_value = response
        response.read.return_value = b"redirect"
        factory.return_value.getresponse.return_value = response
        client = transport.GitHubHTTP(deploy.DeploymentMetrics(), "test-secret", factory)
        with self.assertRaisesRegex(ValueError, "HTTP 302"):
            client.request("owner/repo", "deployments", {"ref": "main"})
        factory.return_value.request.assert_called_once()

    @contextmanager
    def worker_process(self, program, *arguments):
        # Use the actual supervised child and socket protocol. Only its network
        # endpoint/connection factory is replaced inside the child for testing.
        original = subprocess.Popen

        def spawn(command, **kwargs):
            self.assertNotIn("test-secret", " ".join(command))
            self.assertNotIn("SFTP_PRIVATE_KEY", kwargs["env"])
            fd = command[-1]
            return original([sys.executable, "-B", "-c", program, fd, *map(str, arguments)], **kwargs)

        with patch.object(transport.subprocess, "Popen", side_effect=spawn):
            yield

    @contextmanager
    def loopback_worker(self, port):
        program = """
import socket, sys
from http.client import HTTPConnection
from scripts import github_api_transport as transport
class Connection(HTTPConnection):
    def __init__(self, metrics):
        super().__init__('127.0.0.1', int(sys.argv[2]), timeout=5)
        self.metrics = metrics
    def connect(self):
        with self.metrics.timing('github_api', 'connect'):
            super().connect()
transport.serve_worker(socket.socket(fileno=int(sys.argv[1])), Connection)
"""
        with self.worker_process(program, port):
            yield

    def test_api_transport_keeps_connection_after_complete_response(self):
        peers = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                peers.append(self.client_address)
                body = b'{"id": 42}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                metrics = deploy.DeploymentMetrics()
                with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret", "SFTP_PRIVATE_KEY": "unused"}, clear=True), \
                        self.loopback_worker(server.server_port):
                    github = integrity.GitHub("owner/repo", metrics=metrics)
                    try:
                        self.assertEqual(github.api("deployments"), {"id": 42})
                        process = github.worker.process
                        self.assertEqual(github.api("deployments/42/statuses"), {"id": 42})
                        self.assertIs(github.worker.process, process)
                    finally:
                        github.close()
                self.assertEqual(len(peers), 2)
                self.assertEqual(peers[0], peers[1])
                timings = metrics.operation_timings()["other"]["github_api"]["operations"]
                self.assertEqual(timings["connect"]["count"], 1)
                self.assertEqual(timings["call"]["count"], 2)
                self.assertEqual(process.poll(), 0)
            finally:
                server.shutdown()
                worker.join()

    def test_api_connection_setup_is_timed_separately(self):
        metrics = deploy.DeploymentMetrics()
        connection = transport.GitHubConnection(metrics)
        with patch.object(transport.HTTPSConnection, "connect") as connect:
            connection.connect()
            connect.assert_called_once()
        timings = metrics.operation_timings()["other"]["github_api"]["operations"]
        self.assertEqual(timings["connect"]["count"], 1)

    def test_api_deadline_stops_slow_response_without_replaying_post(self):
        attempts = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                attempts.append("GET")
                self.respond()

            def do_POST(self):
                attempts.append("POST")
                self.rfile.read(int(self.headers["Content-Length"]))
                self.respond()

            def respond(self):
                body = b'{"id": 42}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    for byte in body:
                        self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                        time.sleep(0.25)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                for body in (None, {"ref": "main"}):
                    metrics = deploy.DeploymentMetrics()
                    with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret"}, clear=True), \
                            patch.object(integrity, "API_TIMEOUT", 1.0), self.loopback_worker(server.server_port):
                        github = integrity.GitHub("owner/repo", metrics=metrics)
                        started = time.monotonic()
                        try:
                            with self.assertRaisesRegex(transport.GitHubDeadlineExceeded, "deadline"):
                                github.api("deployments", body)
                            self.assertIsNone(github.worker.process)
                            self.assertLess(time.monotonic() - started, 1.8)
                        finally:
                            github.close()
                    method = "GET" if body is None else "POST"
                    timing = metrics.operation_timings()["other"]["github_api"]["operations"][f"{method} deployments"]
                    self.assertEqual((timing["count"], timing["exceptions"]), (1, 1))
                self.assertEqual(attempts, ["GET", "POST"])
            finally:
                server.shutdown()
                worker.join()

    def test_api_retry_shares_original_deadline(self):
        program = """
import socket, sys, time
from scripts import github_api_transport as transport
class Connection:
    def __init__(self, metrics):
        self.attempts = 0
    def request(self, *args, **kwargs):
        self.attempts += 1
        time.sleep(0.35 if self.attempts == 1 else 2)
        raise OSError('stale connection')
    def close(self):
        pass
transport.serve_worker(socket.socket(fileno=int(sys.argv[1])), Connection)
"""
        metrics = deploy.DeploymentMetrics()
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret"}, clear=True), \
                patch.object(integrity, "API_TIMEOUT", 1.0), self.worker_process(program):
            github = integrity.GitHub("owner/repo", metrics=metrics)
            with self.assertRaises(transport.GitHubDeadlineExceeded):
                github.api("deployments")
            self.assertIsNone(github.worker.process)
        timing = metrics.operation_timings()["other"]["github_api"]["operations"]["GET deployments"]
        self.assertEqual((timing["count"], timing["exceptions"]), (2, 2))

    def test_api_deadline_kills_worker_blocked_in_dns_before_a_late_post(self):
        program = """
import socket, sys, time
from pathlib import Path
from scripts import github_api_transport as transport
def blocked_dns(*args, **kwargs):
    time.sleep(3)
    Path(sys.argv[2]).write_text('resolution returned')
    raise OSError('DNS failed')
socket.getaddrinfo = blocked_dns
transport.serve_worker(socket.socket(fileno=int(sys.argv[1])))
"""
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / "late-dns"
            metrics = deploy.DeploymentMetrics()
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret"}, clear=True), \
                    patch.object(integrity, "API_TIMEOUT", 1.0), self.worker_process(program, marker):
                github = integrity.GitHub("owner/repo", metrics=metrics)
                started = time.monotonic()
                with self.assertRaises(transport.GitHubDeadlineExceeded):
                    github.api("deployments", {"ref": "main"})
                self.assertLess(time.monotonic() - started, 1.8)
                self.assertIsNone(github.worker.process)
            self.assertFalse(marker.exists())
            timed = metrics.operation_timings()["other"]["github_api"]["operations"]
            self.assertEqual((timed["connect"]["count"], timed["connect"]["exceptions"]), (1, 1))
            self.assertEqual((timed["POST deployments"]["count"], timed["POST deployments"]["exceptions"]), (1, 1))

    def test_api_deadline_also_bounds_partial_worker_messages(self):
        program = """
import socket, sys, time
from scripts.github_api_transport import Channel
sock = socket.socket(fileno=int(sys.argv[1]))
Channel(sock).receive()
sock.sendall(b'{"kind":"result","value":')
time.sleep(3)
"""
        metrics = deploy.DeploymentMetrics()
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret"}, clear=True), \
                patch.object(integrity, "API_TIMEOUT", 1.0), self.worker_process(program):
            github = integrity.GitHub("owner/repo", metrics=metrics)
            started = time.monotonic()
            with self.assertRaises(transport.GitHubDeadlineExceeded):
                github.api("deployments")
            self.assertLess(time.monotonic() - started, 1.8)
            self.assertIsNone(github.worker.process)

    def test_worker_channel_rejects_oversized_metadata_frame(self):
        left, right = socket.socketpair()
        with left, right, patch.object(transport, "MAX_JSON_FRAME", 32):
            channel = transport.Channel(left)
            with self.assertRaisesRegex(ValueError, "metadata size limit"):
                channel.send({"value": "a" * 64})
            right.sendall(b"a" * 64)
            with self.assertRaisesRegex(ValueError, "metadata size limit"):
                channel.receive()

    def recovery_source(self):
        run = {"id": 42, "head_sha": self.commit, "head_repository": {"full_name": self.github.repo},
               "head_branch": "main", "path": ".github/workflows/deploy.yml", "event": "workflow_dispatch"}
        artifact = {"id": 54, "name": "production-backup-2", "expired": False, "digest": "sha256:" + "b" * 64}
        return run, artifact

    def test_recovery_source_requires_exact_run_and_artifact_identity(self):
        run, artifact = self.recovery_source()
        self.github.api.side_effect = [run, {"total_count": 1, "artifacts": [artifact]}]
        self.assertEqual(integrity.verify_recovery_source(self.github, "42", "2"), (self.commit, 54))
        self.assertEqual([call.args[0] for call in self.github.api.call_args_list],
                         ["actions/runs/42", "actions/runs/42/artifacts?name=production-backup-2"])
        for invalid_run in ({**run, "id": 43}, {**run, "id": 42.0}, {**run, "head_branch": "other"}, {**run, "path": "other.yml"},
                            {**run, "head_repository": {"full_name": "other/repo"}}, {**run, "event": "pull_request"}):
            self.github.api.side_effect = [invalid_run]
            with self.assertRaisesRegex(ValueError, "production deployment run"):
                integrity.verify_recovery_source(self.github, "42", "2")
        for invalid_artifact in ({**artifact, "expired": True}, {**artifact, "name": "production-backup-1"},
                                 {**artifact, "digest": "invalid"}, {**artifact, "digest": 123}, {**artifact, "id": True}):
            self.github.api.side_effect = [run, {"total_count": 1, "artifacts": [invalid_artifact]}]
            with self.assertRaisesRegex(ValueError, "artifact identity"):
                integrity.verify_recovery_source(self.github, "42", "2")
        for count, artifacts in ((2, [artifact, artifact]), (True, [artifact])):
            self.github.api.side_effect = [run, {"total_count": count, "artifacts": artifacts}]
            with self.assertRaisesRegex(ValueError, "exactly one"):
                integrity.verify_recovery_source(self.github, "42", "2")

    def test_recovery_source_metrics_are_preserved_in_restore_summary(self):
        run, artifact = self.recovery_source()
        with tempfile.TemporaryDirectory() as temporary:
            metrics_file = Path(temporary) / "metrics.json"
            arguments = ["deploy_site.py", "verify-recovery-source", "--run-id", "42", "--run-attempt", "2",
                         "--repo", self.github.repo, "--metrics-file", str(metrics_file)]
            responses = [Mock(stdout=json.dumps(run)), Mock(stdout=json.dumps({"total_count": 1, "artifacts": [artifact]}))]
            output = io.StringIO()
            diagnostic = io.StringIO()
            summary_path = Path(temporary) / "summary.md"
            with patch.object(sys, "argv", arguments), patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary_path)}, clear=True), \
                    patch.object(integrity.subprocess, "run", side_effect=responses), redirect_stdout(output), redirect_stderr(diagnostic):
                deploy.main()
            self.assertEqual(output.getvalue(), f"commit={self.commit}\nartifact_id=54\n")
            self.assertIn("Production operation summary:", diagnostic.getvalue())
            self.assertIn("GET run_artifacts", summary_path.read_text())
            step, = json.loads(metrics_file.read_text())
            timed = step["operation_timings"]["preparation_backup"]["github_api"]["operations"]
            self.assertEqual({name: stats["count"] for name, stats in timed.items()}, {"GET run": 1, "GET run_artifacts": 1})
            output = io.StringIO()
            with patch.dict(os.environ, {}, clear=True), redirect_stdout(output):
                deploy.DeploymentMetrics().report("restore", metrics_file)
            summary = json.loads(output.getvalue().split("Production operation summary: ")[1])
            self.assertEqual(summary["operation_timings_by_command"]["recovery_preparation"], step["operation_timings"])

    def test_failed_protected_recovery_source_preserves_attempts_and_clean_stdout(self):
        run, _ = self.recovery_source()
        requests = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                requests.append(self.path)
                if self.path.endswith("/actions/runs/42"):
                    data = json.dumps(run).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)

            def log_message(self, *args):
                pass

        with tempfile.TemporaryDirectory() as temporary, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                metrics_file = Path(temporary) / "metrics.json"
                summary_path = Path(temporary) / "summary.md"
                arguments = ["deploy_site.py", "verify-recovery-source", "--run-id", "42", "--run-attempt", "2",
                             "--repo", self.github.repo, "--metrics-file", str(metrics_file)]
                output, diagnostic = io.StringIO(), io.StringIO()
                environment = {"GITHUB_ACTIONS": "true", "GH_TOKEN": "test-secret", "GITHUB_STEP_SUMMARY": str(summary_path)}
                with patch.object(sys, "argv", arguments), patch.dict(os.environ, environment, clear=True), \
                        self.loopback_worker(server.server_port), redirect_stdout(output), redirect_stderr(diagnostic):
                    with self.assertRaisesRegex(OSError, "transport failed"):
                        deploy.main()
                self.assertEqual(output.getvalue(), "")
                self.assertEqual(len(requests), 3)
                step, = json.loads(metrics_file.read_text())
                timed = step["operation_timings"]["preparation_backup"]["github_api"]["operations"]
                self.assertEqual((timed["GET run"]["count"], timed["GET run"]["exceptions"]), (1, 0))
                self.assertEqual((timed["GET run_artifacts"]["count"], timed["GET run_artifacts"]["exceptions"]), (2, 2))
                self.assertIn("GET run_artifacts", diagnostic.getvalue())
                self.assertIn("GET run_artifacts", summary_path.read_text())
                self.assertNotIn("test-secret", diagnostic.getvalue() + summary_path.read_text())
            finally:
                server.shutdown()
                thread.join()

    def test_stylesheet_verification_checks_exact_url_type_and_bytes(self):
        version = sha256(b"stylesheet").hexdigest()
        path = stylesheet.versioned_path(version)
        safe = integrity.Response(200, version, 10, content_type="text/css", cache_control="public, max-age=604800")
        fetch = Mock(return_value=safe)
        integrity.verify_stylesheet(path, version, fetch)
        fetch.assert_called_once_with(path, exact=True)
        for response, error in (
            (replace(safe, content_type="text/html"), "expected Content-Type text/css"),
            (replace(safe, checksum="0" * 64), "expected SHA-256"),
            (integrity.Response(404), "HTTP 404"),
        ):
            with self.subTest(response=response):
                fetch.return_value = response
                with self.assertRaisesRegex(ValueError, error):
                    integrity.verify_stylesheet(path, version, fetch)

    def test_versioned_http_request_uses_exact_filename_without_cache_overrides(self):
        data = b"stylesheet"
        version = sha256(data).hexdigest()
        path = stylesheet.versioned_path(version)
        headers = Message()
        headers["Content-Type"] = "text/css; charset=utf-8"
        headers["Cache-Control"] = "public"
        headers["Cache-Control"] = "max-age=604800"
        stream = io.BytesIO(data)
        stream.status = 200
        stream.headers = headers
        with patch.object(integrity, "build_opener") as opener:
            opener.return_value.open.return_value = stream
            response = integrity.fetch_public(path, exact=True)
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, f"https://{deploy.HOST}/{path}")
        self.assertIsNone(request.get_header("Cache-control"))
        self.assertIsNone(request.get_header("Pragma"))
        self.assertEqual(response.checksum, version)
        self.assertEqual(response.content_type, "text/css")
        self.assertEqual(response.cache_control, "public, max-age=604800")

        with patch.object(integrity, "build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(request.full_url, 404, "Missing", headers, io.BytesIO())
            response = integrity.fetch_public(path, exact=True)
        self.assertEqual(response.status, 404)
        self.assertEqual(response.cache_control, "public, max-age=604800")

    def test_checks_every_file_and_reports_total(self):
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.mismatches, ())
        self.assertEqual(result.files, len(self.files))
        self.assertEqual(result.downloaded, 2 * len(self.manifest) + sum(map(len, self.files.values())))
        self.assertEqual(result.release.commit, self.commit)
        self.assertEqual({call.args[0] for call in self.fetch.call_args_list},
                         self.files.keys() | {deploy.MANIFEST, deploy.PENDING, deploy.OPERATION_LOCK})

    def test_audit_accepts_new_release_record_with_plan_binding(self):
        self.record["payload"].update(schema=integrity.RECORD_SCHEMA, plan_sha256="a" * 64)
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.mismatches, ())
        del self.record["payload"]["plan_sha256"]
        self.assertIn("Invalid trusted recovery plan identity", self.audit().inconclusive)

    def test_inventory_is_defined_by_the_recorded_release(self):
        # A restored or future release can have different asset paths than the
        # current build, while the verified manifest still defines its inventory.
        self.update_manifest(deploy.json_bytes({"commit": self.commit, "files": {
            "assets/site.abc123.js": deploy.digest(b"script"), "index.html": deploy.digest(b"page")
        }}))
        self.responses.update({"assets/site.abc123.js": self.response(b"script"),
                               "index.html": self.response(b"page")})
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.files, 2)
        self.assertEqual(result.mismatches, ())

    def test_audit_rejects_incorrect_content_addressed_stylesheet_checksum(self):
        files = {path: deploy.digest(data) for path, data in self.files.items()}
        version = stylesheet.versioned_path("0" * 64)
        files[version] = files.pop(stylesheet.LEGACY_PATH)
        self.update_manifest(deploy.json_bytes({"commit": self.commit, "files": files}))
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertTrue(any("Content-addressed stylesheet checksum differs from its filename" in reason
                            for reason in result.mismatches))

    def test_reports_missing_error_and_changed_content(self):
        self.responses["robots.txt"] = integrity.Response(404)
        self.responses["sitemap.xml"] = integrity.Response(503)
        self.responses["assets/site.css"] = self.response(b"modified")
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.files, len(self.files))
        self.assertEqual(len(result.mismatches), 3)
        self.assertIn("assets/site.css: expected SHA-256", result.mismatches[0])
        self.assertIn(deploy.digest(b"modified"), result.mismatches[0])
        self.assertEqual(result.mismatches[1:], ("robots.txt: HTTP 404", "sitemap.xml: HTTP 503"))
        with patch("builtins.print"):
            self.assertEqual(integrity.report(result, 1), 1)

    def test_manifest_digest_mismatch_is_failure_when_stable(self):
        self.responses[deploy.MANIFEST] = self.response(b"not the expected manifest")
        result = self.audit()
        self.assertEqual(result.files, 0)
        self.assertIsNone(result.inconclusive)
        self.assertIn("Manifest SHA-256 mismatch", result.mismatches[0])

    def test_persistent_site_outage_fails_instead_of_deferring(self):
        self.fetch.side_effect = lambda path, **kwargs: integrity.Response(503)
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.files, 0)
        self.assertEqual(set(result.mismatches), {f"{path}: HTTP 503" for path in (
            deploy.PENDING, deploy.OPERATION_LOCK, deploy.MANIFEST)})
        with patch("builtins.print"):
            self.assertEqual(integrity.report(result, 1), 1)

    def test_site_wide_soft_404_does_not_appear_to_be_an_active_transaction(self):
        self.fetch.side_effect = lambda path, **kwargs: self.response(b"<html>not found</html>")
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(len(result.mismatches), 3)
        self.assertTrue(any("Manifest SHA-256 mismatch" in problem for problem in result.mismatches))

    def test_first_manifest_http_error_does_not_imply_release_change(self):
        def fetch(path, **kwargs):
            if path == deploy.MANIFEST and sum(call.args[0] == path for call in self.fetch.call_args_list) == 1:
                return integrity.Response(503)
            return self.responses[path]
        self.fetch.side_effect = fetch
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.mismatches, (f"{deploy.MANIFEST}: HTTP 503",))

    def test_final_manifest_http_error_preserves_detected_missing_file(self):
        self.responses["robots.txt"] = integrity.Response(404)

        def fetch(path, **kwargs):
            if path == deploy.MANIFEST and sum(call.args[0] == path for call in self.fetch.call_args_list) == 2:
                return integrity.Response(503)
            return self.responses[path]
        self.fetch.side_effect = fetch
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.files, len(self.files))
        self.assertEqual(result.mismatches, ("robots.txt: HTTP 404", f"{deploy.MANIFEST}: HTTP 503"))

    def test_manifest_validation_rejects_wrong_commit_and_unsafe_paths(self):
        files = {path: deploy.digest(data) for path, data in self.files.items()}
        invalid = [deploy.json_bytes({"commit": "b" * 40, "files": files}),
                   deploy.json_bytes({"commit": self.commit, "files": {}}),
                   b'{"commit": "one", "commit": "two", "files": {}}']
        for path in ("../secret", "//host/file", "assets/%2e%2e/secret", "assets/file?query",
                     "assets/file# fragment", "assets/.hidden", "assets//file", "assets\\file"):
            invalid.append(deploy.json_bytes({"commit": self.commit, "files": files | {path: "a" * 64}}))
        for data in invalid:
            with self.subTest(data=data[:100]):
                self.update_manifest(data)
                result = self.audit()
                self.assertIsNone(result.inconclusive)
                self.assertEqual(result.files, 0)
                self.assertEqual(len(result.mismatches), 1)

    def test_pending_marker_and_active_workflow_defer(self):
        self.responses[deploy.PENDING] = self.response(b"pending")
        result = self.audit()
        self.assertIn("transaction marker", result.inconclusive)
        self.assertEqual(result.files, 0)
        self.responses[deploy.PENDING] = integrity.Response(404)
        self.responses[deploy.OPERATION_LOCK] = self.response(b"locked")
        result = self.audit()
        self.assertIn(deploy.OPERATION_LOCK, result.inconclusive)
        self.assertEqual(result.files, 0)
        self.github.require_idle.side_effect = integrity.Inconclusive("Production workflow is in_progress")
        result = self.audit()
        self.assertIn("in_progress", result.inconclusive)
        self.assertEqual(result.files, 0)
        with patch("builtins.print"):
            self.assertEqual(integrity.report(result, 1), 2)

    def test_incomplete_latest_record_does_not_fall_back_to_old_release(self):
        self.github.latest_status.return_value = None
        self.assertIn("incomplete", self.audit().inconclusive)
        self.github.latest_status.return_value = {"id": 56, "state": "failure"}
        self.assertIn("incomplete", self.audit().inconclusive)
        self.fetch.assert_not_called()

    def test_detects_completed_release_change_even_with_same_manifest(self):
        later = self.record | {"id": 35}
        self.github.latest_deployment.side_effect = [self.production, self.record, self.production, later]
        self.responses["robots.txt"] = integrity.Response(404)
        result = self.audit()
        self.assertIn("record changed", result.inconclusive)
        self.assertEqual(result.mismatches, ())

    def test_detects_manifest_change_and_pending_marker_after_scan(self):
        def changed(path, **kwargs):
            if path == deploy.MANIFEST and kwargs:
                if sum(call.args[0] == deploy.MANIFEST for call in self.fetch.call_args_list) == 2:
                    return self.response(b"other manifest")
            return self.responses[path]
        self.fetch.side_effect = changed
        self.assertIn("manifest changed", self.audit().inconclusive)

        def pending(path, **kwargs):
            if path == deploy.PENDING and sum(call.args[0] == deploy.PENDING for call in self.fetch.call_args_list) == 2:
                return self.response(b"pending")
            return self.responses.get(path, integrity.Response(404))
        self.fetch.reset_mock()
        self.fetch.side_effect = pending
        self.assertIn("transaction marker", self.audit().inconclusive)

    def test_audit_requires_registered_baseline_record(self):
        self.record = None
        self.production = {"id": integrity.BASELINE_DEPLOYMENT, "sha": integrity.BASELINE_COMMIT}
        self.github.latest_status.return_value = {"id": integrity.BASELINE_STATUS, "state": "success"}
        with self.assertRaisesRegex(integrity.Inconclusive, "no registered manifest record"):
            integrity.active_release(self.github)
        self.baseline_record = {"id": 45, "task": integrity.RECORD_TASK, "sha": integrity.BASELINE_COMMIT,
                                "payload": {"schema": 1, "commit": integrity.BASELINE_COMMIT,
                                            "manifest_sha256": integrity.BASELINE_DIGEST,
                                            "production_deployment_id": integrity.BASELINE_DEPLOYMENT}}
        release = integrity.active_release(self.github)
        self.assertEqual(release.record_id, 45)
        self.assertEqual(release.commit, integrity.BASELINE_COMMIT)
        self.assertEqual(release.manifest_sha256, integrity.BASELINE_DIGEST)
        self.production = {"id": 999, "sha": integrity.BASELINE_COMMIT}
        with self.assertRaises(integrity.Inconclusive):
            integrity.active_release(self.github)

    def current_job(self, commit):
        environment = {"GITHUB_RUN_ID": "102", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_SHA": commit,
                       "GITHUB_REF": "refs/heads/main", "GITHUB_JOB": "deploy",
                       "GITHUB_WORKFLOW_REF": f"{self.github.repo}/.github/workflows/deploy.yml@refs/heads/main"}
        self.production = {"id": 13, "sha": commit, "ref": "main", "environment": "production", "task": "deploy"}
        status = {"id": 57, "state": "in_progress", "environment": "production",
                  "log_url": f"https://github.com/{self.github.repo}/actions/runs/102/job/123"}
        self.github.latest_status.side_effect = lambda identifier: (
            status if identifier == 13 else {"id": 56, "state": "success"})
        job = {"id": 123, "run_id": 102, "run_attempt": 2, "name": "deploy", "head_sha": commit,
               "head_branch": "main", "status": "in_progress", "workflow_name": "Deploy production"}
        self.github.api.return_value = job
        return environment, status, job

    def authorize_previous(self, manifest):
        production_id = integrity.protected_production_id(self.github, "deploy")
        integrity.require_previous_release(self.github, manifest, production_id,
                                           integrity.latest_release_snapshot(self.github))

    def test_previous_release_authenticates_manifest_and_current_production_attempt(self):
        environment, _, _ = self.current_job("b" * 40)
        with patch.dict(os.environ, environment, clear=True):
            self.authorize_previous(self.manifest)
            self.github.api.assert_called_with("actions/jobs/123")
            self.github.previous_production_attempts.return_value = [13, 14]
            self.github.previous_production_attempts.side_effect = None
            with self.assertRaises(integrity.Inconclusive):
                self.authorize_previous(self.manifest)
            self.github.previous_production_attempts.return_value = [13]
            with self.assertRaisesRegex(ValueError, "trusted previous release"):
                self.authorize_previous(self.manifest + b" ")
            with self.assertRaisesRegex(ValueError, "trusted previous release"):
                self.authorize_previous(None)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(integrity.Inconclusive):
                self.authorize_previous(self.manifest)

    def test_protected_deployment_rejects_another_run_job_attempt_and_changed_id(self):
        environment, status, job = self.current_job("b" * 40)
        with patch.dict(os.environ, environment, clear=True):
            self.assertEqual(integrity.protected_production_id(self.github, "deploy"), 13)
            original_url = status["log_url"]
            status["log_url"] = original_url.replace("/102/", "/101/")
            with self.assertRaisesRegex(ValueError, "different workflow run"):
                self.authorize_previous(self.manifest)
            status["log_url"] = original_url
            for key, wrong in (("run_attempt", 1), ("run_id", 101), ("name", "rollback"),
                               ("head_sha", "c" * 40), ("status", "completed")):
                original = job[key]
                job[key] = wrong
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, "different workflow job or attempt"):
                    self.authorize_previous(self.manifest)
                job[key] = original
            self.production["sha"] = "c" * 40
            with self.assertRaisesRegex(ValueError, "identity does not match"):
                self.authorize_previous(self.manifest)
            self.production["sha"] = environment["GITHUB_SHA"]
            self.production["id"] = 14
            self.github.latest_status.side_effect = None
            self.github.latest_status.return_value = status
            with self.assertRaisesRegex(ValueError, "changed during the operation"):
                integrity.require_same_production(self.github, 13, "deploy")

    def test_previous_release_rejects_unrecorded_and_unfinished_release(self):
        self.github.latest_status.return_value = None
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.authorize_previous(self.manifest)
        self.record = None
        with self.assertRaisesRegex(ValueError, "no trusted release record"):
            self.authorize_previous(self.manifest)
        self.github.latest_status.return_value = {"state": "success"}
        with self.assertRaises(integrity.Inconclusive):
            self.authorize_previous(None)
        self.production = None
        self.authorize_previous(None)

    def test_previous_release_uses_registered_baseline_or_restored_prepublication_state(self):
        self.baseline_record = self.record
        self.record = None
        self.authorize_previous(self.manifest)
        self.record = {**self.baseline_record, "payload": {
            **self.baseline_record["payload"], "commit": None, "manifest_sha256": None}}
        self.authorize_previous(None)
        with self.assertRaisesRegex(ValueError, "trusted previous release"):
            self.authorize_previous(self.manifest)

    def test_first_protected_publication_requires_no_earlier_successful_release(self):
        self.record = None
        environment, _, _ = self.current_job("b" * 40)
        with patch.dict(os.environ, environment, clear=True):
            self.authorize_previous(None)
            self.github.previous_production_attempts.return_value = [13, 12]
            self.github.previous_production_attempts.side_effect = None
            with self.assertRaises(integrity.Inconclusive):
                self.authorize_previous(None)

    def test_first_publication_history_without_anchor_traverses_all_attempts(self):
        github = integrity.GitHub("zhunkoff/world-illustrated")
        with patch.object(github, "api", return_value=[{"id": 13}, {"id": 12}]):
            self.assertEqual(list(github.previous_production_attempts(None, 13)), [13, 12])
            with self.assertRaises(integrity.Inconclusive):
                list(github.previous_production_attempts(11, 13))

    def test_legacy_record_authentication_verifies_original_archive_and_plan(self):
        github = integrity.GitHub("zhunkoff/world-illustrated")
        plan = {"commit": self.commit, "run_id": "101", "run_attempt": "1"}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as saved:
            saved.writestr("plan.json", deploy.json_bytes(plan))
        zip_data = archive.getvalue()
        artifact = {"id": 18, "name": "production-backup-1", "expired": False,
                    "digest": f"sha256:{deploy.digest(zip_data)}"}
        run = {"id": 101, "head_sha": self.commit, "head_branch": "main", "path": ".github/workflows/deploy.yml",
               "event": "workflow_dispatch", "head_repository": {"full_name": github.repo}}
        def api(path):
            return run if path == "actions/runs/101" else {"total_count": 1, "artifacts": [artifact]}
        def download(command, *, stdout, **kwargs):
            self.assertEqual(command[-1], f"repos/{github.repo}/actions/artifacts/18/zip")
            stdout.write(zip_data)
        with patch.object(github, "api", side_effect=api), patch.object(integrity.subprocess, "run", side_effect=download):
            github.require_archived_plan(plan)
            with self.assertRaisesRegex(ValueError, "differs from the original authenticated artifact"):
                github.require_archived_plan({**plan, "directories": {}})
            artifact["digest"] = "sha256:" + "a" * 64
            with self.assertRaisesRegex(ValueError, "archive checksum mismatch"):
                github.require_archived_plan(plan)
            artifact["expired"] = True
            with self.assertRaisesRegex(ValueError, "invalid original artifact identity"):
                github.require_archived_plan(plan)

    def test_baseline_registration_verifies_backup_and_public_site_before_status(self):
        self.record = None
        self.production = {"id": integrity.BASELINE_DEPLOYMENT, "sha": self.commit}
        plan = {"run_id": integrity.BASELINE_RUN, "run_attempt": integrity.BASELINE_ATTEMPT}
        statuses = {integrity.BASELINE_DEPLOYMENT: {"id": integrity.BASELINE_STATUS, "state": "success"}}
        self.github.latest_status.side_effect = statuses.get

        def api(path, body):
            if path == "deployments":
                self.assertEqual(body["environment"], integrity.BASELINE_ENVIRONMENT)
                self.baseline_record = {"id": 45, "task": body["task"], "sha": body["ref"],
                                        "environment": body["environment"], "payload": body["payload"]}
                return self.baseline_record
            self.assertEqual(path, "deployments/45/statuses")
            statuses[45] = {"id": 46, "state": body["state"], "environment": body["environment"]}
            return statuses[45]

        self.github.api.side_effect = api
        checksum = deploy.digest(self.manifest)
        with (patch.object(integrity, "BASELINE_COMMIT", self.commit),
              patch.object(integrity, "BASELINE_DIGEST", checksum),
              patch.object(integrity, "target_release", return_value=(plan, self.commit, checksum)),
              patch("builtins.print")):
            self.responses["robots.txt"] = integrity.Response(404)
            with self.assertRaisesRegex(ValueError, "must pass the full audit"):
                integrity.register_baseline(self.github, "backup", self.fetch)
            self.github.api.assert_not_called()
            self.responses["robots.txt"] = self.response(self.files["robots.txt"])
            self.assertEqual(integrity.register_baseline(self.github, "backup", self.fetch), 45)
            self.assertEqual(self.github.api.call_count, 2)
            self.assertEqual(integrity.register_baseline(self.github, "backup", self.fetch), 45)
            self.assertEqual(self.github.api.call_count, 2)
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.mismatches, ())
        self.assertEqual(result.release.record_id, 45)
        self.assertEqual(result.release.manifest_sha256, checksum)

    def test_rollback_to_before_first_release_is_inconclusive(self):
        self.record["payload"].update(commit=None, manifest_sha256=None)
        self.assertIn("before the first managed release", self.audit().inconclusive)

    def test_new_unrecorded_production_deployment_is_inconclusive(self):
        self.production = {"id": 13}
        self.assertIn("no matching trusted release record", self.audit().inconclusive)

    def test_failed_attempt_before_release_record_preserves_verified_release(self):
        self.production = {"id": 13}
        self.github.latest_status.side_effect = lambda identifier: (
            {"id": 57, "state": "failure"} if identifier == 13 else {"id": 56, "state": "success"})
        result = self.audit()
        self.assertIsNone(result.inconclusive)
        self.assertEqual(result.mismatches, ())
        self.assertEqual(result.release.record_id, self.record["id"])

    def test_record_uses_restored_commit_and_is_only_completed_for_same_operation(self):
        plan = {"commit": "b" * 40, "run_id": "101", "run_attempt": "1"}
        with patch.object(integrity, "target_release", return_value=(plan, self.commit, "c" * 64)):
            def api(path, body):
                if path == "deployments":
                    return {"id": 45, "task": body["task"], "sha": body["ref"],
                            "environment": body["environment"], "payload": body["payload"]}
                return {"id": 46, "state": body["state"], "environment": body["environment"]}
            self.github.api.side_effect = api
            self.assertEqual(integrity.begin_record(self.github, "backup", "before", 12, plan), 45)
            path, data = self.github.api.call_args.args
            self.assertEqual(path, "deployments")
            self.assertEqual(data["ref"], self.commit)
            self.assertFalse(data["auto_merge"])
            self.assertEqual(data["required_contexts"], [])
            self.assertEqual(data["payload"]["commit"], self.commit)
            self.assertEqual(data["payload"]["manifest_sha256"], "c" * 64)
            self.assertEqual(data["payload"]["plan_sha256"], deploy.plan_digest(plan))
            self.assertEqual(data["payload"]["schema"], integrity.RECORD_SCHEMA)
            self.record = {"id": 45, "task": integrity.RECORD_TASK, "sha": self.commit,
                           "payload": data["payload"]}
            self.github.latest_status.return_value = None
            integrity.complete_record(self.github, "backup", "before", 45)
            path, status = self.github.api.call_args.args
            self.assertEqual(path, "deployments/45/statuses")
            self.assertEqual(status["state"], "success")
            self.github.api.reset_mock()
            self.production = {"id": 13}
            self.github.latest_status.side_effect = lambda identifier: (
                {"id": 57, "state": "failure"} if identifier == 13 else None)
            integrity.complete_record(self.github, "backup", "before", 45)
            self.assertEqual(self.github.api.call_args.args[0], "deployments/45/statuses")
            self.assertEqual(self.record["payload"]["production_deployment_id"], 12)
            self.github.api.reset_mock()
            self.github.latest_status.side_effect = lambda identifier: {"id": 58, "state": "success"}
            with self.assertRaises(integrity.Inconclusive):
                integrity.complete_record(self.github, "backup", "before", 45)
            self.github.api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
