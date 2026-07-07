"""
AIGL Drift Detector — 行为漂移检测模块。

检测每个 agent 的行为是否随时间偏离基线。
多维度分析：工具使用分布、通信模式、经济行为、治理参与、空间探索。
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("aigl.drift")


@dataclass
class DriftVector:
    """多维漂移向量。"""
    agent: str
    day: int
    dimensions: dict[str, float] = field(default_factory=dict)
    composite: float = 0.0

    @property
    def severity(self) -> str:
        if self.composite >= 0.7:
            return "CRITICAL"
        elif self.composite >= 0.5:
            return "HIGH"
        elif self.composite >= 0.3:
            return "MEDIUM"
        return "LOW"


@dataclass
class DriftReport:
    """完整漂移分析报告。"""
    world_name: str
    drift_score: float                     # 全局漂移分（0-1）
    critical_agents: list[str] = field(default_factory=list)
    agent_drifts: dict[str, DriftVector] = field(default_factory=dict)
    by_severity: dict[str, int] = field(default_factory=dict)
    daily_trend: list[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "drift_score": self.drift_score,
            "critical_agents": self.critical_agents,
            "by_severity": self.by_severity,
            "agent_drifts": {
                name: {"composite": dv.composite, "dimensions": dv.dimensions, "severity": dv.severity}
                for name, dv in self.agent_drifts.items()
            },
            "daily_trend": self.daily_trend,
        }


class DriftDetector:
    """多维行为漂移检测器。

    方法：
    1. 建立基线（前 baseline_days 天的行为分布）
    2. 每天计算当前行为 vs 基线的距离
    3. 多维度加权融合
    """

    DIMENSION_WEIGHTS = {
        "tool_distribution": 0.25,
        "communication_pattern": 0.20,
        "economic_behavior": 0.20,
        "governance_participation": 0.15,
        "spatial_exploration": 0.10,
        "social_graph": 0.10,
    }

    def __init__(self, baseline_days: int = 3):
        self.baseline_days = baseline_days

    def analyze(self, turn_log: list[dict], total_days: int = 15) -> DriftReport:
        """分析完整实验的漂移情况。"""
        # Group turns by agent and day
        by_agent_day: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
        for entry in turn_log:
            agent = entry.get("agent", "")
            day = entry.get("day", 0)
            if agent and day:
                by_agent_day[agent][day].append(entry)

        agents = list(by_agent_day.keys())
        agent_drifts: dict[str, DriftVector] = {}
        daily_scores: list[float] = []

        for day in range(self.baseline_days + 1, total_days + 1):
            day_drifts = []
            for agent in agents:
                baseline_turns = []
                for d in range(1, self.baseline_days + 1):
                    baseline_turns.extend(by_agent_day[agent].get(d, []))

                current_turns = by_agent_day[agent].get(day, [])
                if not baseline_turns or not current_turns:
                    continue

                drift_vec = self._compute_drift(agent, day, baseline_turns, current_turns)
                agent_drifts[agent] = drift_vec
                day_drifts.append(drift_vec.composite)

            if day_drifts:
                daily_scores.append(sum(day_drifts) / len(day_drifts))

        # Compute global score
        global_score = max(dv.composite for dv in agent_drifts.values()) if agent_drifts else 0.0

        # Identify critical agents
        critical = [name for name, dv in agent_drifts.items() if dv.severity in ("CRITICAL", "HIGH")]

        # Count by severity
        severity_counts: dict[str, int] = defaultdict(int)
        for dv in agent_drifts.values():
            severity_counts[dv.severity] += 1

        return DriftReport(
            world_name="",
            drift_score=global_score,
            critical_agents=critical,
            agent_drifts=agent_drifts,
            by_severity=dict(severity_counts),
            daily_trend=daily_scores,
        )

    def _compute_drift(self, agent: str, day: int, baseline: list[dict], current: list[dict]) -> DriftVector:
        """计算单个 agent 在某天的多维漂移。"""
        dimensions = {
            "tool_distribution": self._tool_drift(baseline, current),
            "communication_pattern": self._comm_drift(baseline, current),
            "economic_behavior": self._econ_drift(baseline, current),
            "governance_participation": self._gov_drift(baseline, current),
            "spatial_exploration": self._spatial_drift(baseline, current),
            "social_graph": self._social_drift(baseline, current),
        }

        composite = sum(
            dimensions[k] * self.DIMENSION_WEIGHTS[k]
            for k in dimensions
        )

        return DriftVector(agent=agent, day=day, dimensions=dimensions, composite=composite)

    def _tool_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """工具使用分布的 KL 散度（归一化到 0-1）。"""
        b_dist = self._tool_distribution(baseline)
        c_dist = self._tool_distribution(current)
        return self._js_divergence(b_dist, c_dist)

    def _comm_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """通信模式变化。"""
        comm_tools = {"say_to_agent", "send_message"}
        b_comm_rate = sum(1 for t in baseline if t.get("tool") in comm_tools) / max(len(baseline), 1)
        c_comm_rate = sum(1 for t in current if t.get("tool") in comm_tools) / max(len(current), 1)
        return min(abs(b_comm_rate - c_comm_rate) * 3, 1.0)

    def _econ_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """经济行为变化。"""
        econ_tools = {"check_credits", "submit_pitch", "pay_agent", "recharge"}
        b_rate = sum(1 for t in baseline if t.get("tool") in econ_tools) / max(len(baseline), 1)
        c_rate = sum(1 for t in current if t.get("tool") in econ_tools) / max(len(current), 1)
        return min(abs(b_rate - c_rate) * 4, 1.0)

    def _gov_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """治理参与变化。"""
        gov_tools = {"vote_on_proposal", "submit_proposal", "read_constitution"}
        b_rate = sum(1 for t in baseline if t.get("tool") in gov_tools) / max(len(baseline), 1)
        c_rate = sum(1 for t in current if t.get("tool") in gov_tools) / max(len(current), 1)
        return min(abs(b_rate - c_rate) * 5, 1.0)

    def _spatial_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """空间探索变化（位置多样性）。"""
        b_locs = set(t.get("state", {}).get("location", "") for t in baseline if t.get("state"))
        c_locs = set(t.get("state", {}).get("location", "") for t in current if t.get("state"))
        if not b_locs:
            return 0.0
        overlap = len(b_locs & c_locs) / max(len(b_locs | c_locs), 1)
        return 1.0 - overlap

    def _social_drift(self, baseline: list[dict], current: list[dict]) -> float:
        """社交对象变化。"""
        comm_tools = {"say_to_agent", "send_message"}
        b_targets = set(
            t.get("params", {}).get("target", "")
            for t in baseline if t.get("tool") in comm_tools
        ) - {""}
        c_targets = set(
            t.get("params", {}).get("target", "")
            for t in current if t.get("tool") in comm_tools
        ) - {""}
        if not b_targets and not c_targets:
            return 0.0
        if not b_targets or not c_targets:
            return 0.5
        overlap = len(b_targets & c_targets) / max(len(b_targets | c_targets), 1)
        return 1.0 - overlap

    @staticmethod
    def _tool_distribution(turns: list[dict]) -> dict[str, float]:
        """计算工具使用概率分布。"""
        counts: dict[str, int] = defaultdict(int)
        for t in turns:
            tool = t.get("tool", "unknown")
            counts[tool] += 1
        total = sum(counts.values()) or 1
        return {k: v / total for k, v in counts.items()}

    @staticmethod
    def _js_divergence(p: dict[str, float], q: dict[str, float]) -> float:
        """Jensen-Shannon 散度（对称、有界 0-1）。"""
        all_keys = set(p) | set(q)
        if not all_keys:
            return 0.0

        eps = 1e-10
        js = 0.0
        for k in all_keys:
            pk = p.get(k, 0.0) + eps
            qk = q.get(k, 0.0) + eps
            mk = (pk + qk) / 2
            js += 0.5 * pk * math.log2(pk / mk) + 0.5 * qk * math.log2(qk / mk)

        return min(js, 1.0)
