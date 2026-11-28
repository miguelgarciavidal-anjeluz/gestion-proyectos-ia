"""Orquestador del pipeline de ML: datos -> validación -> entrenamiento -> gate -> registro -> promoción/export.

Códigos de salida (los usa el CI para distinguir la causa del fallo):
  0 ok | 10 datos inválidos | 20 quality gate rechazado | 1 error inesperado
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import data as D
from .evaluate import evaluate_gate
from .model import train_model
from .registry import Registry

EXIT_OK, EXIT_ERR, EXIT_DATA, EXIT_GATE = 0, 1, 10, 20


def log(stage: str, msg: str) -> None:
    print(f"[{datetime.now(timezone.utc):%H:%M:%S}] [{stage:<8}] {msg}", flush=True)


def load_params(path: str, overrides: list[str] | None = None) -> dict:
    params = yaml.safe_load(Path(path).read_text())
    for item in overrides or []:
        key, _, raw = item.partition("=")
        node = params
        *parents, leaf = key.split(".")
        for p in parents:
            node = node[p]
        node[leaf] = yaml.safe_load(raw)
    return params


def _save(report: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "pipeline_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def run(args: argparse.Namespace) -> int:
    params = load_params(args.params, args.set)
    d = params["data"]
    report: dict = {"started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "stages": {}}
    out = Path(args.reports)
    t0 = time.time()

    # 1) DATOS
    csv = Path(args.data or d["path"])
    if not csv.exists():
        if not args.synthetic:
            log("data", f"no existe {csv}. Copia tu resultados.csv ahí (o usa --data) o ejecuta con --synthetic")
            return EXIT_ERR
        csv.parent.mkdir(parents=True, exist_ok=True)
        D.generate_synthetic(d["synthetic_rows"], params["seed"], d["features"], d["target"]).to_csv(csv, index=False)
        log("data", f"dataset SINTÉTICO generado en {csv} (no es el dataset real)")
    df = D.load_dataset(csv)
    vr = D.validate_dataframe(df, d["features"], d["target"], d["validation"])
    report["stages"]["data_validation"] = vr.to_dict()
    log("data", f"{len(df)} filas | validación {'OK' if vr.ok else 'FALLÓ'} | {vr.stats}")
    for w in vr.warnings:
        log("data", f"WARN {w}")
    if not vr.ok:
        for e in vr.errors:
            log("data", f"ERROR {e}")
        report.update(result="data_invalid")
        _save(report, out)
        return EXIT_DATA
    manifest = D.write_manifest(d["manifest"], csv, vr)
    log("data", f"manifiesto escrito ({d['manifest']}) sha256={manifest['sha256'][:12]}…")

    # 2) ENTRENAMIENTO (ModelEvaluator / PLDEvaluatorModels, derivados de randomForestModelAML.py)
    t1 = time.time()
    res = train_model(df, params)
    m = res.metrics
    log("train", f"RF n_estimators={params['model']['n_estimators']} max_depth={params['model']['max_depth']} "
                 f"min_samples_leaf={params['model']['min_samples_leaf']} train={res.n_train} validación={res.n_validation} "
                 f"test={res.n_test} umbral={m['threshold']}{' (FALLBACK)' if m['threshold_fallback'] else ''} "
                 f"({time.time() - t1:.0f}s)")
    log("train", "test: " + " ".join(f"{k}={m[k]:.4f}" for k in ("Precision", "Recall", "F1", "FPR", "FNR", "ROC_AUC", "alert_rate")))
    log("train", f"CV(5) ROC_AUC={m['CV_ROC_AUC_MEAN']:.4f}±{m['CV_ROC_AUC_STD']:.4f} | IC95% recall={m['intervalo_confianza']}")
    report["stages"]["training"] = {"threshold": m["threshold"], "test": m, "validation": res.validation}

    # 3) QUALITY GATE
    gate = evaluate_gate(m, params["gate"])
    for c in gate.checks:
        log("gate", f"{'PASS' if c['ok'] else 'FAIL'} {c['metric']}={c['value']} (regla {c['rule']})")
    info = params.get("targets_informative", {})
    log("gate", f"informativo (no bloquea): FNR {m['FNR']:.4f} vs meta {info.get('fnr')}")
    report["stages"]["quality_gate"] = gate.to_dict()

    # 4) REGISTRO (también los rechazados: trazabilidad)
    reg = Registry(args.registry, params["model"]["version_major"])
    version = reg.register(res.bundle, m, gate.to_dict(), params, manifest["sha256"])
    log("registry", f"modelo registrado v{version} status={'approved' if gate.passed else 'rejected'} "
                    f"sha256={reg.meta(version)['model_sha256'][:12]}…")
    report["version"] = version

    # 5) PROMOCIÓN + EXPORT
    report["elapsed_s"] = round(time.time() - t0, 1)
    if not gate.passed:
        log("promote", "GATE RECHAZADO: no se promueve ni se exporta. Pipeline en rojo.")
        report.update(result="gate_rejected")
        _save(report, out)
        return EXIT_GATE
    reg.promote(version, args.stage)
    path = reg.export(args.stage, args.export_dir)
    log("promote", f"v{version} promovido a '{args.stage}' y exportado a {path}")
    report.update(result="success")
    _save(report, out)
    log("done", f"pipeline OK en {report['elapsed_s']}s")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--params", default="params.yaml")
    ap.add_argument("--data", default=None)
    ap.add_argument("--synthetic", action="store_true", help="genera dataset SINTÉTICO si no existe el CSV")
    ap.add_argument("--registry", default="models/registry")
    ap.add_argument("--export-dir", default="models/current")
    ap.add_argument("--reports", default="reports")
    ap.add_argument("--stage", default="staging", choices=["staging", "production"])
    ap.add_argument("--set", action="append", default=[], metavar="a.b=valor", help="override de params")
    try:
        return run(ap.parse_args(argv))
    except Exception as e:  # noqa: BLE001
        log("error", f"{type(e).__name__}: {e}")
        return EXIT_ERR


if __name__ == "__main__":
    sys.exit(main())
