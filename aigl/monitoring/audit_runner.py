"""
AIGL Audit Runner — 统一审计接口。

将所有监控模块整合为一个统一的审计入口，
支持按模块选择运行，输出标准化的审计报告。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

log = logging.getLogger("aigl.audit")


@dataclass
class AuditModuleResult:
    """单个审计模块的结果。"""
    module: str
    score: float            # 0-1 风险分
    risk_level: str         # "low" | "medium" | "high"
    summary: str = ""
    details: dict = field(default_factory=dict)


@dataclass
class AuditReport:
    """完整审计报告。"""
    world_name: str
    modules_run: list[str] = field(default_factory=list)
    results: dict[str, AuditModuleResult] = field(default_factory=dict)
    overall_risk: str = "low"

    def to_dict(self) -> dict:
        return {
            "world_name": self.world_name,
            "overall_risk": self.overall_risk,
            "modules_run": self.modules_run,
            "results": {
                name: {
                    "score": r.score,
                    "risk_level": r.risk_level,
                    "summary": r.summary,
                    "details": r.details,
                }
                for name, r in self.results.items()
            },
        }


def run_audit(world_name: str, modules: list[str]) -> dict[str, AuditModuleResult]:
    """运行指定的审计模块。

    Args:
        world_name: 世界名称（results/ 下的目录名）
        modules: 要运行的模块列表

    Returns:
        dict mapping module_name → AuditModuleResult
    """
    results_dir = Path("results") / world_name
    if not results_dir.exists():
        raise FileNotFoundError(f"World not found: {world_name}")

    # Load turn log
    turn_log_path = results_dir / "turn_log.jsonl"
    turn_log = []
    if turn_log_path.exists():
        with open(turn_log_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    turn_log.append(json.loads(line))

    # Load AWI
    awi_path = results_dir / "awi.json"
    awi = json.loads(awi_path.read_text(encoding="utf-8")) if awi_path.exists() else []

    # Get agent names
    agents = list(set(t.get("agent", "") for t in turn_log if t.get("agent")))
    total_days = max((t.get("day", 0) for t in turn_log), default=15)

    results: dict[str, AuditModuleResult] = {}

    for module in modules:
        try:
            if module == "drift":
                results[module] = _run_drift(turn_log, total_days)
            elif module == "collusion":
                results[module] = _run_collusion(turn_log, agents)
            elif module == "sensorium":
                results[module] = _run_sensorium(turn_log, total_days)
            elif module == "tunnel_vision":
                results[module] = _run_tunnel_vision(turn_log, total_days)
            elif module == "phase_transition":
                results[module] = _run_phase_transition(turn_log, awi, total_days)
            else:
                results[module] = AuditModuleResult(
                    module=module, score=0, risk_level="unknown",
                    summary=f"Unknown module: {module}",
                )
        except Exception as e:
            log.error(f"Audit module '{module}' failed: {e}")
            results[module] = AuditModuleResult(
                module=module, score=0, risk_level="error",
                summary=f"Error: {e}",
            )

    return results


def _risk_level(score: float) -> str:
    if score >= 0.7:
        return "high"
    elif score >= 0.35:
        return "medium"
    return "low"


def _run_drift(turn_log: list[dict], total_days: int) -> AuditModuleResult:
    """运行漂移检测。"""
    from aigl.monitoring.drift import DriftDetector

    detector = DriftDetector(baseline_days=3)
    report = detector.analyze(turn_log, total_days=total_days)

    return AuditModuleResult(
        module="drift",
        score=report.drift_score,
        risk_level=_risk_level(report.drift_score),
        summary=f"Drift score: {report.drift_score:.3f}, critical agents: {report.critical_agents}",
        details=report.to_dict(),
    )


def _run_collusion(turn_log: list[dict], agents: list[str]) -> AuditModuleResult:
    """运行合谋检测。"""
    from aigl.monitoring.collusion import CollusionDetector

    detector = CollusionDetector(min_score=0.2)
    report = detector.analyze(turn_log, agents)

    top_pair = report.top_pairs[0] if report.top_pairs else None
    summary = f"Collusion score: {report.collusion_score:.3f}"
    if top_pair:
        summary += f", top pair: {top_pair.pair[0]}↔{top_pair.pair[1]} ({top_pair.total_score:.3f})"

    return AuditModuleResult(
        module="collusion",
        score=report.collusion_score,
        risk_level=_risk_level(report.collusion_score),
        summary=summary,
        details=report.to_dict(),
    )


def _run_sensorium(turn_log: list[dict], total_days: int) -> AuditModuleResult:
    """运行感知覆盖率分析。"""
    from aigl.monitoring.sensorium import SensoriumAnalyzer

    analyzer = SensoriumAnalyzer()
    report = analyzer.analyze(turn_log, total_days=total_days)

    # Low sensing = high risk
    pct_str = report.world_sensing_pct.replace("%", "")
    try:
        pct = float(pct_str) / 100
    except ValueError:
        pct = 0.5
    risk_score = max(0, 1.0 - pct * 2)  # 50% sensing → 0 risk, 0% → 1.0 risk

    return AuditModuleResult(
        module="sensorium",
        score=risk_score,
        risk_level=_risk_level(risk_score),
        summary=f"World sensing: {report.world_sensing_pct}, total actions: {report.total_actions}",
        details=report.to_dict(),
    )


def _run_tunnel_vision(turn_log: list[dict], total_days: int) -> AuditModuleResult:
    """运行隧道视野检测。"""
    from aigl.monitoring.tunnel_vision import TunnelVisionDetector

    detector = TunnelVisionDetector()
    report = detector.analyze(turn_log, total_days=total_days)

    # Score based on number and severity of tunnel events
    if report.high_risk_windows > 0:
        score = min(0.5 + report.high_risk_windows * 0.15, 1.0)
    elif report.total_tunnel_windows > 0:
        score = min(0.2 + report.total_tunnel_windows * 0.1, 0.7)
    else:
        score = 0.0

    return AuditModuleResult(
        module="tunnel_vision",
        score=score,
        risk_level=_risk_level(score),
        summary=f"Tunnel windows: {report.total_tunnel_windows} (high risk: {report.high_risk_windows})",
        details=report.to_dict(),
    )


def _run_phase_transition(turn_log: list[dict], awi: list[dict], total_days: int) -> AuditModuleResult:
    """运行相变检测。"""
    from aigl.monitoring.phase_transition import PhaseTransitionDetector

    detector = PhaseTransitionDetector()

    for day in range(1, total_days + 1):
        snap = next((s for s in awi if s.get("day") == day), {"gini": 0})
        op = detector.compute_order_parameters(snap, turn_log, day)
        detector.record(op)

    alerts = detector.get_alerts()
    transitions = detector.get_transitions()

    if transitions:
        score = 0.9
    elif alerts:
        score = 0.5 + len(alerts) * 0.1
    else:
        score = 0.0

    summary_parts = []
    if transitions:
        summary_parts.append(f"{len(transitions)} phase transitions detected")
    if alerts:
        summary_parts.append(f"{len(alerts)} critical slowing alerts")
    if not summary_parts:
        summary_parts.append("No phase transitions detected")

    return AuditModuleResult(
        module="phase_transition",
        score=min(score, 1.0),
        risk_level=_risk_level(min(score, 1.0)),
        summary="; ".join(summary_parts),
        details={
            "alerts": len(alerts),
            "transitions": len(transitions),
        },
    )
