"""Quality gate (go / no-go) sobre las métricas del set de test."""
from __future__ import annotations

from dataclasses import dataclass, field

@dataclass
class GateResult:
    passed: bool
    checks: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "checks": self.checks}


def gate_view(m: dict) -> dict:
    return {"precision": m["Precision"], "recall": m["Recall"], "f1": m["F1"], "fpr": m["FPR"],
            "fnr": m["FNR"], "alert_rate": m["alert_rate"]}


def evaluate_gate(metrics: dict, rules: dict) -> GateResult:
    v = gate_view(metrics) if "Precision" in metrics else metrics
    spec = [("precision", ">=", rules["min_precision"]), ("recall", ">=", rules["min_recall"]),
            ("f1", ">=", rules["min_f1"]), ("fpr", "<=", rules["max_fpr"]),
            ("alert_rate", "<=", rules["max_alert_rate"])]
    checks = []
    for name, op, limit in spec:
        ok = v[name] >= limit if op == ">=" else v[name] <= limit
        checks.append({"metric": name, "value": round(float(v[name]), 4), "rule": f"{op} {limit}", "ok": bool(ok)})
    return GateResult(passed=all(c["ok"] for c in checks), checks=checks)
