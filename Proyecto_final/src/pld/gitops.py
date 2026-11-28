"""GitOps: el estado deseado vive en Git (deploy/environments/<env>/release.yaml); un reconciliador lo aplica.

Backends:
  - SimulatedBackend: "nube" simulada en un JSON local (usada en tests y evidencias).
  - DockerBackend: entorno REAL en tu Mac (Docker Desktop): el "servicio" es un contenedor local.
  - AppRunnerBackend: AWS App Runner vía boto3 (se usa en CI/CD real; NO ejercitado en el sandbox sin red).
Códigos de salida de `reconcile`: 0 en sincronía/aplicado | 2 drift detectado en --dry-run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

KEYS = ("image", "model_version", "cpu", "memory", "port", "health_check_path")
CPU_UNITS_PER_VCPU, MIB = 1024, 1024 * 1024

def load_desired(path: str | Path) -> dict:
    r = yaml.safe_load(Path(path).read_text())
    return {
        "service_name": r["service_name"], "environment": r["environment"],
        "image": f"{r['image']['repository']}:{r['image']['tag']}",
        "model_version": str(r["model"]["version"]),
        "cpu": int(r["runtime"]["cpu"]), "memory": int(r["runtime"]["memory"]),
        "port": int(r["runtime"]["port"]), "health_check_path": r["runtime"]["health_check_path"],
        "host_port": int(r["runtime"].get("host_port", r["runtime"]["port"])),   # sólo backend docker local
    }


def diff(desired: dict, actual: dict | None) -> list[str]:
    if actual is None:
        return ["servicio inexistente (se creará)"]
    return [f"{k}: actual={actual.get(k)!r} deseado={desired[k]!r}" for k in KEYS if actual.get(k) != desired[k]]


class SimulatedBackend:
    def __init__(self, state_file: str | Path):
        self.f = Path(state_file)

    def _all(self) -> dict:
        return json.loads(self.f.read_text()) if self.f.exists() else {}

    def get(self, name: str) -> dict | None:
        return self._all().get(name)

    def apply(self, desired: dict) -> None:
        s = self._all()
        s[desired["service_name"]] = {k: desired[k] for k in KEYS}
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps(s, indent=2, sort_keys=True) + "\n")


class DockerBackend:
    """Reconcilia un contenedor local. `run` es inyectable para poder probar sin Docker."""

    def __init__(self, run=None):
        import subprocess
        self.run = run or (lambda args: subprocess.run(["docker", *args], capture_output=True, text=True))

    def get(self, name: str) -> dict | None:
        r = self.run(["inspect", "--type", "container", name])
        if r.returncode != 0:
            return None
        c = json.loads(r.stdout)[0]
        env = dict(e.split("=", 1) for e in c["Config"].get("Env", []) if "=" in e)
        (port, binds), = list(c["NetworkSettings"].get("Ports", {}).items())[:1] or [("0/tcp", None)]
        return {"image": c["Config"]["Image"], "model_version": env.get("MODEL_VERSION"),
                "cpu": round(c["HostConfig"]["NanoCpus"] / 1e9 * CPU_UNITS_PER_VCPU),
                "memory": round(c["HostConfig"]["Memory"] / MIB), "port": int(port.split("/")[0]),
                "health_check_path": c["Config"].get("Labels", {}).get("pld.health_check_path")}

    def apply(self, desired: dict) -> None:
        self.run(["rm", "-f", desired["service_name"]])
        r = self.run(["run", "-d", "--name", desired["service_name"],
                      "-p", f"{desired['host_port']}:{desired['port']}",
                      "-e", f"MODEL_VERSION={desired['model_version']}",
                      "--cpus", str(desired["cpu"] / CPU_UNITS_PER_VCPU), "--memory", f"{desired['memory']}m",
                      "--label", f"pld.health_check_path={desired['health_check_path']}",
                      "--restart", "unless-stopped", desired["image"]])
        if r.returncode != 0:
            raise RuntimeError(f"docker run falló: {r.stderr.strip()}")


class AppRunnerBackend:  # pragma: no cover - requiere credenciales AWS
    def __init__(self, region: str, access_role_arn: str):
        import boto3
        self.c, self.role = boto3.client("apprunner", region_name=region), access_role_arn

    def _arn(self, name: str) -> str | None:
        for page in self.c.get_paginator("list_services").paginate():
            for s in page["ServiceSummaryList"]:
                if s["ServiceName"] == name:
                    return s["ServiceArn"]
        return None

    def get(self, name: str) -> dict | None:
        arn = self._arn(name)
        if not arn:
            return None
        s = self.c.describe_service(ServiceArn=arn)["Service"]
        ir = s["SourceConfiguration"]["ImageRepository"]
        return {"image": ir["ImageIdentifier"], "port": int(ir["ImageConfiguration"]["Port"]),
                "model_version": ir["ImageConfiguration"].get("RuntimeEnvironmentVariables", {}).get("MODEL_VERSION"),
                "cpu": int(s["InstanceConfiguration"]["Cpu"]), "memory": int(s["InstanceConfiguration"]["Memory"]),
                "health_check_path": s["HealthCheckConfiguration"]["Path"]}

    def apply(self, desired: dict) -> None:
        src = {"ImageRepository": {"ImageIdentifier": desired["image"], "ImageRepositoryType": "ECR",
               "ImageConfiguration": {"Port": str(desired["port"]),
                                      "RuntimeEnvironmentVariables": {"MODEL_VERSION": desired["model_version"]}}},
               "AuthenticationConfiguration": {"AccessRoleArn": self.role}, "AutoDeploymentsEnabled": False}
        inst = {"Cpu": str(desired["cpu"]), "Memory": str(desired["memory"])}
        hc = {"Protocol": "HTTP", "Path": desired["health_check_path"]}
        arn = self._arn(desired["service_name"])
        if arn:
            self.c.update_service(ServiceArn=arn, SourceConfiguration=src, InstanceConfiguration=inst, HealthCheckConfiguration=hc)
        else:
            self.c.create_service(ServiceName=desired["service_name"], SourceConfiguration=src,
                                  InstanceConfiguration=inst, HealthCheckConfiguration=hc)


def reconcile(desired: dict, backend, apply: bool) -> dict:
    d = diff(desired, backend.get(desired["service_name"]))
    if d and apply:
        backend.apply(desired)
    return {"service": desired["service_name"], "drift": d, "applied": bool(d and apply),
            "in_sync": not d or apply}


def bump(release_file: str | Path, tag: str, model_version: str) -> None:
    """Actualiza image.tag y model.version en el release.yaml (lo ejecuta el CD, que luego abre un PR)."""
    p = Path(release_file)
    r = yaml.safe_load(p.read_text())
    r["image"]["tag"], r["model"]["version"] = tag, model_version
    p.write_text(yaml.safe_dump(r, sort_keys=False))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reconcile")
    r.add_argument("--release", required=True)
    r.add_argument("--backend", choices=["simulated", "docker", "apprunner"], default="simulated")
    r.add_argument("--state-file", default=".sim/cloud_state.json")
    r.add_argument("--region", default="us-east-1")
    r.add_argument("--role-arn", default="")
    r.add_argument("--dry-run", action="store_true")
    b = sub.add_parser("bump")
    b.add_argument("--release", required=True)
    b.add_argument("--tag", required=True)
    b.add_argument("--model-version", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "bump":
        bump(a.release, a.tag, a.model_version)
        print(f"bump OK: {a.release} -> tag={a.tag} model={a.model_version}")
        return 0
    desired = load_desired(a.release)
    backend = {"simulated": lambda: SimulatedBackend(a.state_file), "docker": DockerBackend,
               "apprunner": lambda: AppRunnerBackend(a.region, a.role_arn)}[a.backend]()
    res = reconcile(desired, backend, apply=not a.dry_run)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 2 if (res["drift"] and a.dry_run) else 0


if __name__ == "__main__":
    sys.exit(main())
