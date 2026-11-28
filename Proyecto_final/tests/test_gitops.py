"""Pruebas del reconciliador GitOps (drift, aplicación, idempotencia, self-healing)."""
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from pld.gitops import DockerBackend, SimulatedBackend, bump, diff, load_desired, reconcile

RELEASE = {
    "environment": "staging", "service_name": "pld-test",
    "image": {"repository": "123.dkr.ecr.us-east-1.amazonaws.com/pld", "tag": "3.1-abc1234"},
    "model": {"version": "3.1"},
    "runtime": {"cpu": 1024, "memory": 2048, "port": 8000, "health_check_path": "/health", "host_port": 8001},
}


class GitOpsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.rel = t / "release.yaml"
        self.rel.write_text(yaml.safe_dump(RELEASE, sort_keys=False))
        self.be = SimulatedBackend(t / "state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_detects_missing_service_without_changing_it(self):
        r = reconcile(load_desired(self.rel), self.be, apply=False)
        self.assertTrue(r["drift"] and not r["applied"])
        self.assertIsNone(self.be.get("pld-test"))

    def test_apply_then_idempotent(self):
        d = load_desired(self.rel)
        self.assertTrue(reconcile(d, self.be, apply=True)["applied"])
        self.assertEqual(reconcile(d, self.be, apply=True)["drift"], [])

    def test_manual_change_is_detected_and_healed(self):
        d = load_desired(self.rel)
        reconcile(d, self.be, apply=True)
        state = json.loads(self.be.f.read_text())
        state["pld-test"]["image"] = "evil/image:latest"      # cambio manual fuera de Git
        self.be.f.write_text(json.dumps(state))
        r = reconcile(d, self.be, apply=False)
        self.assertEqual(len(r["drift"]), 1)
        reconcile(d, self.be, apply=True)
        self.assertEqual(diff(d, self.be.get("pld-test")), [])

    def test_bump_changes_desired_state(self):
        bump(self.rel, "3.2-def5678", "3.2")
        d = load_desired(self.rel)
        self.assertTrue(d["image"].endswith(":3.2-def5678") and d["model_version"] == "3.2")


class FakeDocker:
    """Imita lo mínimo de la CLI de docker (inspect/rm/run) para probar DockerBackend sin Docker."""
    class R:
        def __init__(self, rc=0, out="", err=""):
            self.returncode, self.stdout, self.stderr = rc, out, err

    def __init__(self):
        self.containers, self.calls = {}, []

    def __call__(self, args):
        self.calls.append(args)
        if args[0] == "inspect":
            c = self.containers.get(args[-1])
            return self.R(0, json.dumps([c])) if c else self.R(1, "", "no such container")
        if args[0] == "rm":
            self.containers.pop(args[-1], None)
            return self.R()
        if args[0] == "run":
            o = dict(zip(args[2:-1:2], args[3:-1:2]))   # args[1] es el flag -d
            host, cont = o["-p"].split(":")
            self.containers[o["--name"]] = {
                "Config": {"Image": args[-1], "Env": [o["-e"]], "Labels": {"pld.health_check_path": o["--label"].split("=", 1)[1]}},
                "HostConfig": {"NanoCpus": int(float(o["--cpus"]) * 1e9), "Memory": int(o["--memory"][:-1]) * 1024 * 1024},
                "NetworkSettings": {"Ports": {f"{cont}/tcp": [{"HostPort": host}]}}}
            return self.R()
        return self.R(1, "", "unsupported")


class DockerBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rel = Path(self.tmp.name) / "release.yaml"
        self.rel.write_text(yaml.safe_dump(RELEASE, sort_keys=False))
        self.fake = FakeDocker()
        self.be = DockerBackend(run=self.fake)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_converge_and_heal(self):
        d = load_desired(self.rel)
        self.assertTrue(reconcile(d, self.be, apply=False)["drift"])
        reconcile(d, self.be, apply=True)
        run_cmd = [c for c in self.fake.calls if c[0] == "run"][0]
        self.assertIn("8001:8000", run_cmd)
        self.assertEqual(diff(d, self.be.get("pld-test")), [])
        self.fake.containers["pld-test"]["Config"]["Image"] = "evil:latest"        # cambio manual
        self.assertEqual(len(reconcile(d, self.be, apply=False)["drift"]), 1)
        reconcile(d, self.be, apply=True)
        self.assertEqual(diff(d, self.be.get("pld-test")), [])


if __name__ == "__main__":
    unittest.main()
