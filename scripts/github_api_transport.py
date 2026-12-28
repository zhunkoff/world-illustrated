"""Supervise a reusable GitHub HTTPS connection with a process-level deadline."""

from contextlib import contextmanager
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


API_TIMEOUT = 60
MAX_JSON_FRAME = 16 * 1024 * 1024  # API metadata only; recovery ZIPs use a separate download path.


class GitHubDeadlineExceeded(TimeoutError):
    """The entire authenticated API call exceeded its time budget."""


class GitHubStatusError(ValueError):
    def __init__(self, method, status):
        super().__init__(f"GitHub API {method} returned HTTP {status}")
        self.status = status


def api_operation(method, path):
    # Record endpoint classes, never raw request targets or identifiers.
    resource = path.partition("?")[0]
    if resource == "deployments":
        kind = "deployments"
    elif resource.startswith("deployments/") and resource.endswith("/statuses"):
        kind = "deployment_status"
    elif resource.startswith("actions/jobs/"):
        kind = "job"
    elif resource.startswith("actions/workflows/"):
        kind = "workflow_runs"
    elif resource.startswith("actions/runs/"):
        kind = "run_artifacts" if resource.endswith("/artifacts") else "run"
    else:
        kind = "other"
    return f"{method} {kind}"


class GitHubConnection(HTTPSConnection):
    def __init__(self, metrics):
        super().__init__("api.github.com", timeout=API_TIMEOUT)
        self.metrics = metrics

    def connect(self):
        with self.metrics.timing("github_api", "connect"):
            super().connect()


class GitHubHTTP:
    """The worker's synchronous API client; only GET transport failures retry."""

    def __init__(self, metrics, token, connection_factory=GitHubConnection):
        self.metrics = metrics
        self.token = token
        self.connection = connection_factory(metrics)

    def request(self, repo, path, body):
        method = "GET" if body is None else "POST"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "Cache-Control": "no-cache", "User-Agent": "world-illustrated-deployment"}
        data = None if body is None else json.dumps(body).encode()
        if data is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(2 if method == "GET" else 1):
            try:
                with self.metrics.timing("github_api", api_operation(method, path)):
                    self.connection.request(method, f"/repos/{repo}/{path}", body=data, headers=headers)
                    with self.connection.getresponse() as response:
                        payload = response.read()
                        if not 200 <= response.status < 300:
                            raise GitHubStatusError(method, response.status)
                        return json.loads(payload)
            except (OSError, HTTPException):
                self.connection.close()
                if method != "GET" or attempt == 1:
                    raise

    def close(self):
        self.connection.close()


def remaining(deadline):
    if deadline is None:
        return None
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise GitHubDeadlineExceeded("GitHub API request exceeded its deadline")
    return seconds


class Channel:
    """Newline-delimited JSON over a private socket pair, with bounded parent I/O."""

    def __init__(self, sock):
        self.sock = sock
        self.buffer = bytearray()

    def send(self, message, deadline=None):
        data = json.dumps(message, separators=(",", ":")).encode() + b"\n"
        if len(data) > MAX_JSON_FRAME:
            raise ValueError("GitHub API worker frame exceeds metadata size limit")
        self.sock.settimeout(remaining(deadline))
        self.sock.sendall(data)

    def receive(self, deadline=None):
        while True:
            self.sock.settimeout(remaining(deadline))
            end = self.buffer.find(b"\n")
            if end != -1:
                if end + 1 > MAX_JSON_FRAME:
                    raise ValueError("GitHub API worker frame exceeds metadata size limit")
                data = self.buffer[:end]
                del self.buffer[:end + 1]
                message = json.loads(data)
                remaining(deadline)
                return message
            data = self.sock.recv(64 * 1024)
            if not data:
                raise EOFError("GitHub API worker closed its channel")
            self.buffer.extend(data)
            if len(self.buffer) > MAX_JSON_FRAME and b"\n" not in self.buffer[:MAX_JSON_FRAME]:
                raise ValueError("GitHub API worker frame exceeds metadata size limit")

    def close(self):
        self.sock.close()


class WorkerMetrics:
    """Stream timing boundaries so a killed worker still leaves attempt evidence."""

    def __init__(self, channel):
        self.channel = channel

    @contextmanager
    def timing(self, subsystem, operation):
        self.channel.send({"kind": "start", "operation": operation, "at": time.monotonic()})
        failed = True
        try:
            yield
            failed = False
        finally:
            self.channel.send({"kind": "end", "operation": operation, "at": time.monotonic(), "failed": failed})


def serve_worker(sock, connection_factory=GitHubConnection):
    channel = Channel(sock)
    client = GitHubHTTP(WorkerMetrics(channel), os.environ["GH_TOKEN"], connection_factory)
    try:
        while True:
            try:
                request = channel.receive()
            except EOFError:
                return
            try:
                result = client.request(request["repo"], request["path"], request["body"])
                channel.send({"kind": "result", "value": result})
            except GitHubStatusError as error:
                channel.send({"kind": "status_error", "status": error.status})
            except (OSError, HTTPException) as error:
                channel.send({"kind": "transport_error", "error_type": type(error).__name__})
            except ValueError:
                channel.send({"kind": "invalid_response"})
    finally:
        client.close()
        channel.close()


class GitHubWorker:
    """A persistent private HTTPS worker that can be killed even during DNS resolution."""

    def __init__(self, metrics, token, timeout=API_TIMEOUT):
        self.metrics = metrics
        self.token = token
        self.timeout = timeout
        self.process = None
        self.channel = None

    def start(self):
        parent, child = socket.socketpair()
        environment = {name: os.environ[name] for name in ("PATH", "LANG", "LC_ALL", "TZ", "SSL_CERT_FILE", "SSL_CERT_DIR",
                                                          "RES_OPTIONS", "LOCALDOMAIN")
                       if name in os.environ}
        environment["GH_TOKEN"] = self.token
        try:
            with child:
                self.process = subprocess.Popen(
                    [sys.executable, "-B", str(Path(__file__).resolve()), str(child.fileno())],
                    pass_fds=(child.fileno(),), env=environment,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except BaseException:
            parent.close()
            raise
        self.channel = Channel(parent)

    def close(self, *, kill=False):
        if self.channel is not None:
            self.channel.close()
            self.channel = None
        if self.process is not None:
            if kill:
                self.process.kill()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=1)
            self.process = None

    def request(self, repo, path, body):
        deadline = time.monotonic() + self.timeout
        phase = self.metrics.phase_name or "other"
        method = "GET" if body is None else "POST"
        operations = {"connect", api_operation(method, path)}
        active = {}
        with self.metrics.timing("github_api", "call"):
            try:
                if self.process is None:
                    self.start()
                self.channel.send({"repo": repo, "path": path, "body": body}, deadline)
                while True:
                    event = self.channel.receive(deadline)
                    kind = event["kind"]
                    if kind in {"start", "end"}:
                        operation = event["operation"]
                        if operation not in operations:
                            raise ValueError("Unexpected GitHub API timing operation")
                        at = event["at"]
                        if kind == "start" and operation not in active:
                            active[operation] = at
                        elif kind == "end" and operation in active:
                            self.metrics.record_timing(phase, "github_api", operation, active.pop(operation), at, event["failed"])
                        else:
                            raise ValueError("Unexpected GitHub API timing boundary")
                        continue
                    if active:
                        raise ValueError("Incomplete GitHub API timing evidence")
                    if kind == "result":
                        return event["value"]
                    if kind == "status_error":
                        raise GitHubStatusError(method, event["status"])
                    if kind == "transport_error":
                        raise OSError(f"GitHub API transport failed ({event['error_type']})")
                    if kind == "invalid_response":
                        raise ValueError("Invalid GitHub API response")
                    raise ValueError("Unexpected GitHub API worker response")
            except TimeoutError:
                self.close(kill=True)
                raise GitHubDeadlineExceeded("GitHub API request exceeded its deadline") from None
            except BaseException:
                self.close(kill=True)
                raise
            finally:
                finished = time.monotonic()
                for operation, started in active.items():
                    self.metrics.record_timing(phase, "github_api", operation, started, finished, True)


if __name__ == "__main__":
    serve_worker(socket.socket(fileno=int(sys.argv[1])))
