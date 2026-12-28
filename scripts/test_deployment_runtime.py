"""Verify the protected runtime wrapper without using Docker or production."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class DeploymentRuntimeTests(unittest.TestCase):
    script = Path(__file__).resolve().with_name("deployment-runtime.sh")
    image = "sha256:" + "a" * 64

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.archive = self.directory / "runtime.tar.gz"
        self.archive.write_bytes(b"authenticated runtime archive")
        self.invocations = self.directory / "docker.jsonl"
        fake_docker = self.directory / "docker"
        fake_docker.write_text('''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["DOCKER_INVOCATIONS"], "a") as output:
    output.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["image", "load"]:
    print("Loading layer")
    print("Loaded image ID: " + os.environ["FAKE_LOADED_IMAGE"])
elif sys.argv[1:3] == ["image", "inspect"]:
    print({"{{.Id}}": os.environ["DEPLOYMENT_RUNTIME_IMAGE"], "{{.Architecture}}": "amd64", "{{.Os}}": "linux"}[sys.argv[4]])
''')
        fake_docker.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.directory}:{os.environ['PATH']}",
                    "DEPLOYMENT_RUNTIME_IMAGE": self.image, "FAKE_LOADED_IMAGE": self.image,
                    "DEPLOYMENT_RUNTIME_ARCHIVE_SHA256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
                    "DOCKER_INVOCATIONS": str(self.invocations), "RUNNER_TEMP": str(self.directory),
                    "GITHUB_STEP_SUMMARY": str(self.directory / "summary"), "GH_TOKEN": "fake-secret"}

    def run_wrapper(self, *args):
        return subprocess.run(["bash", str(self.script), *args], env=self.env, cwd=self.directory,
                              capture_output=True, text=True)

    def docker_calls(self):
        return [json.loads(line) for line in self.invocations.read_text().splitlines()]

    def test_load_requires_archive_digest_and_exact_loaded_image(self):
        self.env["DEPLOYMENT_RUNTIME_ARCHIVE_SHA256"] = "0" * 64
        self.assertNotEqual(self.run_wrapper("load", str(self.archive)).returncode, 0)
        self.assertFalse(self.invocations.exists())
        self.env["DEPLOYMENT_RUNTIME_ARCHIVE_SHA256"] = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.env["FAKE_LOADED_IMAGE"] = "sha256:" + "b" * 64
        self.assertNotEqual(self.run_wrapper("load", str(self.archive)).returncode, 0)
        self.assertEqual(self.docker_calls(), [["image", "load", "--input", str(self.archive)]])
        self.env["FAKE_LOADED_IMAGE"] = self.image
        result = self.run_wrapper("load", str(self.archive))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(self.image, result.stdout)

    def test_run_uses_image_id_read_only_checkout_and_narrow_writable_mounts(self):
        result = self.run_wrapper("run", "verify-backup", "--backup", "backup")
        self.assertEqual(result.returncode, 0, result.stderr)
        args, = self.docker_calls()
        self.assertIn("--pull=never", args)
        self.assertIn("--read-only", args)
        self.assertIn(f"{self.directory.resolve()}:/work:ro", args)
        self.assertIn(f"{self.directory}/world-illustrated-deployment:/run-data:rw", args)
        self.assertIn(f"{self.directory}/summary:/step-summary:rw", args)
        self.assertIn("GH_TOKEN", args)
        self.assertNotIn("fake-secret", " ".join(args))
        self.assertEqual(args[-7:], [self.image, "python3", "-B", "scripts/deploy_site.py", "verify-backup", "--backup", "backup"])
