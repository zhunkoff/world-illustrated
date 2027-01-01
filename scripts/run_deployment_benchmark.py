"""Build, launch and verify the isolated deployment benchmark through Docker."""

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from uuid import uuid4

REPOSITORY = Path(__file__).resolve().parents[1]
CODE_FILES = ("benchmark_deployment.py", "deploy_site.py", "production_integrity.py", "github_api_transport.py",
              "stylesheet.py", "section_catalog.py", "run_deployment_benchmark.py")
SNAPSHOT_FILES = tuple(f"scripts/{name}" for name in (*CODE_FILES, "benchmark.Dockerfile")) + (
    "build-env/image.lock",)


SIZES = (15, 100, 1000)
NETWORK_PROFILES = {"loopback": (0, 0), "wan-6ms": (3, 50), "wan-20ms": (10, 20),
                    "wan-110ms": (55, 50), "wan-160ms": (80, 50), "wan-180ms": (90, 50)}
SCALE_SCENARIOS = ("repeat", "single-file", "single-nested-file", "guide-update", "guide-update-large")
CURRENT_SCENARIOS = ("guide-add", "css", "guide-delete", "interrupted")
ALL_SCENARIOS = SCALE_SCENARIOS + CURRENT_SCENARIOS


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_report(path, report):
    # Individual timing intervals are machine-readable evidence. Compact
    # encoding reduces repeated host/worker report writes during measurements.
    write_atomic(path, (json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n").encode())


def write_atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(data)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def check_output_paths(output, log, lock, inputs):
    for path in (output, log, lock):
        require(not any(path.resolve() == source.resolve() for source in inputs), "Output overlaps trusted input")
        if path.exists() or path.is_symlink():
            info = path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                    f"Output must be an unaliased regular file: {path}")
            require(not any(source.exists() and path.samefile(source) for source in inputs), "Output aliases trusted input")


@contextmanager
def locked_output(args):
    output = args.output
    require(output.suffix == ".json", "The result path must end in .json")
    log = output.with_name(output.name + ".log")
    lock = output.with_name(output.name + ".lock")
    inputs = (args.artifact, args.artifact_metadata, args.run_metadata)
    check_output_paths(output, log, lock, inputs)
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Output lock is aliased")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"Another benchmark owns {output}") from error
        check_output_paths(output, log, lock, inputs)
        require(os.path.samestat(info, lock.stat()), "Output lock changed while acquiring ownership")
        yield log, descriptor
    finally:
        # Keep the lock file and its inode for subsequent runs.
        os.close(descriptor)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Measure incremental publication against an isolated OpenSSH and HTTP server.")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--artifact-metadata", type=Path, required=True)
    parser.add_argument("--run-metadata", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--sizes", nargs="+", type=int, choices=SIZES, default=SIZES)
    parser.add_argument("--scenarios", nargs="+", choices=ALL_SCENARIOS)
    parser.add_argument("--profile", choices=NETWORK_PROFILES, default="loopback")
    return parser.parse_args(argv)


def requested_run(args):
    return {"requested_commit": args.commit, "requested_sizes": list(args.sizes),
            "requested_scenarios": args.scenarios, "requested_profile": args.profile, "repeats": args.repeats}


def recovery_archive_directory(output, run_id):
    require(isinstance(run_id, str) and re.fullmatch(r"[0-9a-f]{32}", run_id), "Invalid recovery archive run identity")
    return output.with_name(f"{output.name}.{run_id}.archives")


def initial_report(args):
    return {"benchmark_run_id": uuid4().hex, "started_at": datetime.now(timezone.utc).isoformat(),
            **requested_run(args), "samples": [], "complete": False}


@contextmanager
def output_session(args):
    with locked_output(args) as (log, _):
        yield log


def copy_source_snapshot(repository, destination):
    for name in SNAPSHOT_FILES:
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((repository / name).read_bytes())


def run_snapshot(argv):
    # This entry point needs only the standard library. Own and invalidate the
    # report before touching any source files or creating the code snapshot.
    args = parse_args(argv)
    with locked_output(args) as (log_path, descriptor):
        report = initial_report(args)
        write_report(args.output, report)
        try:
            write_atomic(log_path, b"")
            parent = REPOSITORY / "build"
            parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="deployment-benchmark-code-", dir=parent) as temporary:
                work = Path(temporary).resolve()
                snapshot = work / "source"
                copy_source_snapshot(REPOSITORY, snapshot)
                # The child inherits the open lock descriptor, so ownership and
                # the run identity survive the transition to the source snapshot.
                command = [sys.executable, "-I", "-B", "-X", f"pycache_prefix={work / 'pycache'}", "-c",
                           "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                           "from scripts.run_deployment_benchmark import continue_snapshot; "
                           "continue_snapshot(sys.argv.pop(1), int(sys.argv.pop(1)), sys.argv[1:])",
                           str(snapshot), report["benchmark_run_id"], str(descriptor), *argv]
                result = subprocess.run(command, pass_fds=(descriptor,))
            if result.returncode:
                fail_current_run(args, report, f"Snapshot launcher exited with status {result.returncode}")
                return result.returncode
            finished = json.loads(args.output.read_bytes())
            require(finished["benchmark_run_id"] == report["benchmark_run_id"]
                    and finished.get("complete") is True and finished.get("worker_complete") is True,
                    "Snapshot launcher did not complete the current result")
            return 0
        except BaseException as error:
            fail_current_run(args, report, f"{type(error).__name__}: {error}")
            raise


def fail_current_run(args, report, error):
    try:
        current = json.loads(args.output.read_bytes())
        if current["benchmark_run_id"] == report["benchmark_run_id"]:
            report = current
    except (OSError, ValueError, KeyError, TypeError):
        pass
    report["complete"] = False
    report.setdefault("error", error)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    write_report(args.output, report)


def continue_snapshot(run_id, descriptor, argv):
    args = parse_args(argv)
    log_path = args.output.with_name(args.output.name + ".log")
    lock = args.output.with_name(args.output.name + ".lock")
    info = os.fstat(descriptor)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and os.path.samestat(info, lock.stat()),
            "Snapshot launcher did not inherit the current output lock")
    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    check_output_paths(args.output, log_path, lock, (args.artifact, args.artifact_metadata, args.run_metadata))
    report = json.loads(args.output.read_bytes())
    require(report["benchmark_run_id"] == run_id and report["complete"] is False and report["samples"] == []
            and all(report[key] == value for key, value in requested_run(args).items()),
            "Snapshot launcher request differs from the initialized result")
    execute_launch(args, report, log_path)


def docker_inspect(kind, identity):
    result = subprocess.run(["docker", kind, "inspect", identity], capture_output=True, text=True, check=True)
    item, = json.loads(result.stdout)
    return item


def verify_runtime(image, container, image_id, build_image, profile, snapshot):
    require(image["Id"] == image_id and image["Architecture"] == "amd64"
                      and f"BENCHMARK_BUILD_ENV_IMAGE={build_image}" in image["Config"]["Env"],
                      "Docker image identity, architecture or reference base differs from the requested build")
    require(container["Image"] == image_id and container["Config"]["Image"] == image_id
                      and container["HostConfig"]["NetworkMode"] == "none",
                      "Docker container identity or isolation differs from the verified launch")
    caps = sorted(cap.removeprefix("CAP_") for cap in (container["HostConfig"].get("CapAdd") or []))
    require(set(caps) == ({"NET_ADMIN"} if profile != "loopback" else set()),
                      "Unexpected Docker container network-administration capability")
    mounts = [mount for mount in container["Mounts"] if mount["Destination"] == "/work"]
    require(len(mounts) == 1 and mounts[0]["Type"] == "bind" and mounts[0]["RW"] is False
                      and Path(mounts[0]["Source"]).resolve() == snapshot.resolve(),
                      "Docker container does not use the verified read-only code snapshot")
    return {"container_id": container["Id"], "image_id": image_id,
            "architecture": image["Architecture"], "network_mode": "none", "cap_add": caps,
            "code_snapshot_readonly": True,
            "reference_build_image": build_image}


def code_identity():
    from scripts import benchmark_deployment as benchmark

    scripts = REPOSITORY / "scripts"
    return {name: benchmark.checksum(scripts / name) for name in CODE_FILES}


def worker_arguments(args):
    command = ["python3", "-I", "-B", "-X", "pycache_prefix=/tmp/deployment-benchmark-pycache", "-c",
               "import sys; sys.path.insert(0, '/work'); from scripts.benchmark_deployment import main; main()",
               "--artifact", "/inputs/source.zip", "--artifact-metadata", "/inputs/artifact.json",
               "--run-metadata", "/inputs/run.json", "--commit", args.commit,
               "--output", "/results/worker.json", "--profile", args.profile,
               "--repeats", str(args.repeats), "--sizes", *map(str, args.sizes)]
    if args.scenarios is not None:
        command.extend(["--scenarios", *args.scenarios])
    return command


def merge_worker(report, worker, runtime):
    for key in ("requested_commit", "requested_sizes", "requested_scenarios", "requested_profile", "repeats"):
        require(worker[key] == report[key], f"Isolated worker request differs: {key}")
    worker_id = worker["benchmark_run_id"]
    require(report.get("worker_run_id", worker_id) == worker_id, "Isolated worker result identity changed")
    # The worker does not claim externally verified completion or image identity.
    require(worker["complete"] is False, "Unexpected completion claim from the isolated worker")
    report["worker_run_id"] = worker_id
    for key in ("expected_matrix", "source_commit", "source", "source_fixture", "source_guide_bytes",
                "network_profile", "samples", "scalability", "worker_complete", "error"):
        if key in worker:
            report[key] = worker[key]
    if "environment" in worker:
        report["environment"] = {**worker["environment"], "benchmark_image_id": runtime["image_id"]}
    report["runtime"] = runtime


def verify_result(report, args, identity, dockerfile_hash, build_image):
    from scripts import benchmark_deployment as benchmark

    require(report.get("worker_complete") is True and "error" not in report,
                      "Isolated worker did not complete successfully")
    require(report["source_commit"] == args.commit, "Wrong benchmark source identity")
    environment = report["environment"]
    require(environment["source_only_python"] is True
                      and environment["code_sha256"] == identity == code_identity()
                      and report["launcher_sha256"] == identity["run_deployment_benchmark.py"]
                      and environment["dockerfile_sha256"] == dockerfile_hash == benchmark.checksum(REPOSITORY / "scripts/benchmark.Dockerfile")
                      and environment["build_image"] == build_image == (REPOSITORY / "build-env/image.lock").read_text().strip(),
                      "Benchmark code, recipe or base image identity changed")
    plan = benchmark.benchmark_plan(args.sizes, args.scenarios, args.repeats)
    require(report["expected_matrix"] == [list(case) for case in plan], "Worker matrix differs from the host plan")
    benchmark.verify_matrix(report["samples"], plan)
    # Independently authenticate the original inputs and reconstruct the full
    # manifest from the archive, including the metadata and workflow identities.
    with tempfile.TemporaryDirectory(prefix="deployment-benchmark-verify-source-") as temporary:
        source = Path(temporary) / "source"
        inventory, templates, provenance = benchmark.verified_source(args, source)
        require(report.get("source") == provenance, "Worker source provenance differs from authenticated inputs")
        payload_sizes = benchmark.verify_source_workloads(report, args, source, inventory, templates)
    for sample in report["samples"]:
        require(sample["publication"]["sftp_bytes"]["content_uploaded"] == sample["expected_content_uploaded"],
                          "Worker upload differs from the verified workload")
        benchmark.verify_sample_metrics(sample)
        steps = sample["steps"]
        delta = sample["expected_delta"]
        styles = set(sample["active_stylesheets"])
        require(1 <= len(styles) <= 2 and all(benchmark.stylesheet.path_digest(path) is not None for path in styles),
                "Unexpected active stylesheet evidence")
        allowed_live_content = styles | set(delta["added"] + delta["changed"] + delta["removed"])
        affected = sample["affected_checksums"]
        require(set(affected) == allowed_live_content, "Worker affected checksum paths differ from the sample delta")
        for path, states in affected.items():
            require(set(states) == {"before", "after"} and any(value is not None for value in states.values())
                    and all(value is None or isinstance(value, str) and benchmark.deploy.DIGEST.fullmatch(value)
                            for value in states.values()), "Invalid affected checksum evidence")
            if path in styles:
                require(all(value is None or value == benchmark.stylesheet.path_digest(path) for value in states.values()),
                        "Active stylesheet checksum differs from its immutable path")
        before = {path: states["before"] for path, states in affected.items() if states["before"] is not None}
        after = {path: states["after"] for path, states in affected.items() if states["after"] is not None}
        groups = benchmark.deploy.classify_paths(before, after)
        require(all(groups[key] == delta[key] for key in ("added", "changed", "removed"))
                and set(groups["unchanged"]).issubset(styles), "Affected checksum classification differs from the sample delta")
        require({benchmark.stylesheet.active_path(before), benchmark.stylesheet.active_path(after)} == styles,
                "Active stylesheet evidence differs from affected checksums")
        for step in steps:
            benchmark.verify_upload_evidence(step)
            benchmark.verify_download_evidence(step)
            operation = step["command"]
            state = "before" if operation == "restore" else "after"
            manifest = sample[f"manifest_{state}_sha256"]
            require(step["required_final_checksums"] == benchmark.final_checksums(affected, state, manifest, operation, step["interrupted"]),
                    "Worker final SFTP checksum expectations differ from the sample")
            uploads = {event["path"]: event for event in step["verified_uploads"]}
            downloads = step["expected_downloads"]
            for path, event in uploads.items():
                require(downloads[path] == {"scope": event["scope"], "sha256": [event["sha256"]]},
                        "Staged read-back expectation differs from the verified upload")
            manifest_hashes = {sample["manifest_before_sha256"]}
            if operation != "prepare":
                manifest_hashes.add(sample["manifest_after_sha256"])
            controls = {benchmark.deploy.MANIFEST: sorted(manifest_hashes)}
            if operation != "prepare":
                controls[benchmark.deploy.PENDING] = [sample["transaction_marker_sha256"]]
            if sample["scenario"] == "css" and operation == "publish":
                controls[benchmark.deploy.CSS_RETENTION] = [step["expected_control_sha256"]["retention"]]
            for path, hashes in controls.items():
                require(downloads[path] == {"scope": "control", "sha256": hashes}, "Worker control download expectation differs from the sample")
            live_downloads = {path: evidence for path, evidence in downloads.items() if path not in uploads and path not in controls}
            expected_live = {}
            for path, states in affected.items():
                hashes = {states["before"]} if operation == "prepare" else set(states.values())
                hashes.discard(None)
                if hashes:
                    expected_live[path] = {"scope": "content", "sha256": sorted(hashes)}
            require(live_downloads == expected_live, "Worker live download expectations differ from the sample delta")
            roles = Counter({"lock": 1})
            if operation != "prepare":
                roles.update(("manifest", "pending", "probe", "replacement"))
                direction = "added" if operation == "publish" else "removed"
                roles["content"] = len(delta[direction]) + len(delta["changed"])
                require(Counter(step["expected_staged_content"]) == Counter(affected[path][state] for path in delta[direction] + delta["changed"]),
                        "Staged content checksums differ from the sample delta")
                if sample["scenario"] == "css":
                    roles["retention"] = 1
                manifest = sample["manifest_after_sha256" if operation == "publish" else "manifest_before_sha256"]
                hashes = step["expected_control_sha256"]
                require(hashes["manifest"] == manifest and hashes["pending"] == sample["transaction_marker_sha256"],
                        "Staged release metadata differs from the verified sample")
            require(Counter(step["expected_upload_roles"]) == roles, "Unexpected worker upload roles for the scenario")
        benchmark.verify_publication_evidence(sample)
    require(report.get("scalability") == benchmark.verify_scalability(report["samples"]),
            "Worker scalability summary differs from measured samples")
    for sample in report["samples"]:
        benchmark.verify_sample_operation_timings(sample)
        key = (sample["materials"], sample["scenario"], sample["repeat"])
        lengths, retained_paths, directories = payload_sizes[key]
        benchmark.verify_sample_payload_sizes(sample, lengths, retained_paths)
        benchmark.verify_sample_wire_evidence(sample, directories)
    benchmark.verify_network_evidence(report, args.profile)


def launch(args, report, log_path):
    from scripts import benchmark_deployment as benchmark

    require(benchmark.source_only_python(), "Launch the benchmark from the isolated source snapshot")
    files = {path.relative_to(REPOSITORY).as_posix() for path in REPOSITORY.rglob("*") if path.is_file()}
    require(files == set(SNAPSHOT_FILES) and not any(path.is_symlink() for path in REPOSITORY.rglob("*")),
                      "Launcher code snapshot contains unexpected files or is incomplete")
    identity = code_identity()
    dockerfile_hash = benchmark.checksum(REPOSITORY / "scripts/benchmark.Dockerfile")
    build_image = (REPOSITORY / "build-env/image.lock").read_text().strip()
    report["launcher_sha256"] = benchmark.checksum(Path(__file__))
    report["launcher_source_only_python"] = True
    require(benchmark.deploy.SHA.fullmatch(args.commit), "Invalid source SHA")
    benchmark.benchmark_plan(args.sizes, args.scenarios, args.repeats)
    with tempfile.TemporaryDirectory(prefix="deployment-benchmark-host-", dir=args.output.parent) as temp:
        work = Path(temp).resolve()
        inputs, results = work / "inputs", work / "results"
        inputs.mkdir()
        results.mkdir()
        for source, name in ((args.artifact, "source.zip"), (args.artifact_metadata, "artifact.json"), (args.run_metadata, "run.json")):
            shutil.copyfile(source, inputs / name)
        iidfile = work / "image.id"
        subprocess.run(["docker", "build", "--platform", "linux/amd64", "--build-arg", f"BUILD_ENV_IMAGE={build_image}",
                        "--iidfile", str(iidfile), "-f", "scripts/benchmark.Dockerfile", "."], cwd=REPOSITORY, check=True)
        image_id = iidfile.read_text().strip()
        image = docker_inspect("image", image_id)
        command = ["docker", "create", "--network", "none", "--platform", "linux/amd64",
                   "--volume", f"{REPOSITORY}:/work:ro", "--volume", f"{inputs}:/inputs:ro",
                   "--volume", f"{results}:/results"]
        if args.profile != "loopback":
            command.extend(["--cap-add", "NET_ADMIN"])
        command.extend([image_id, *worker_arguments(args)])
        container_id = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
        worker_path = results / "worker.json"
        worker_log = results / "worker.json.log"
        try:
            container = docker_inspect("container", container_id)
            runtime = verify_runtime(image, container, image_id, build_image, args.profile, REPOSITORY)
            require(runtime["container_id"] == container_id, "Unexpected Docker container identity")
            report["runtime"] = runtime
            write_report(args.output, report)
            process = subprocess.Popen(["docker", "start", "--attach", container_id])
            last_snapshot = None
            try:
                while True:
                    try:
                        process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        if worker_path.exists():
                            info = worker_path.stat()
                            snapshot = (info.st_ino, info.st_mtime_ns, info.st_size)
                            if snapshot != last_snapshot:
                                merge_worker(report, json.loads(worker_path.read_bytes()), runtime)
                                write_report(args.output, report)
                                last_snapshot = snapshot
                    else:
                        break
                if worker_path.exists():
                    merge_worker(report, json.loads(worker_path.read_bytes()), runtime)
                final = docker_inspect("container", container_id)
                require(verify_runtime(image, final, image_id, build_image, args.profile, REPOSITORY) == runtime,
                                  "Docker container identity changed during measurement")
                require(process.returncode == 0 and final["State"]["Status"] == "exited"
                                  and final["State"]["ExitCode"] == 0, "Benchmark container failed")
                worker_archives = recovery_archive_directory(worker_path, report["worker_run_id"])
                archives = recovery_archive_directory(args.output, report["benchmark_run_id"])
                require(worker_archives.is_dir() and not worker_archives.is_symlink()
                        and not archives.exists() and not archives.is_symlink(), "Invalid recovery archive evidence directory")
                worker_archives.rename(archives)
                verify_result(report, args, identity, dockerfile_hash, build_image)
                report["complete"] = True
            finally:
                if worker_log.exists():
                    write_atomic(log_path, worker_log.read_bytes())
        finally:
            subprocess.run(["docker", "rm", "-f", container_id], check=True, stdout=subprocess.DEVNULL)


def execute_launch(args, report, log_path):
    try:
        launch(args, report, log_path)
    except BaseException as error:
        report["complete"] = False
        report.setdefault("error", f"{type(error).__name__}: {error}")
        raise
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_report(args.output, report)


def main():
    args = parse_args()
    with output_session(args) as log_path:
        report = initial_report(args)
        write_report(args.output, report)
        write_atomic(log_path, b"")
        execute_launch(args, report, log_path)


if __name__ == "__main__":
    if __spec__ is not None:
        raise SystemExit("Use python3 -B scripts/run_deployment_benchmark.py to bypass the launcher's bytecode cache")
    raise SystemExit(run_snapshot(sys.argv[1:]))
