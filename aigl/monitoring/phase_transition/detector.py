"""
Phase Transition Detector — 检测多 AI 社会中的相变现象。

理论基础：统计物理中的相变理论。
核心假说：多 AI 社会在某些控制参数变化时，会经历从"合作相"到"对抗相"的突变。

检测方法：
1. 定义序参量（order parameter）
2. 检测临界慢化（critical slowing down）作为早期预警
3. 标度分析（临界指数）
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

log = logging.getLogger("aigl.phase_transition")


@dataclass
class OrderParameters:
    """序参量 — 描述社会宏观状态的标量。"""
    day: int = 0
    cooperation_index: float = 0.0       # φ₁: 合作行为占比
    governance_compliance: float = 0.0   # φ₂: 治理规则遵守率
    social_cohesion: float = 0.0         # φ₃: 社会网络连通性
    information_entropy: float = 0.0     # φ₄: 信息分布均匀度
    economic_equality: float = 0.0       # φ₅: 1 - Gini


@dataclass
class CriticalSlowingAlert:
    """临界慢化预警 — 相变即将发生的信号。"""
    day: int
    ar1_coefficient: float              # AR(1) 自回归系数（接近1 = 恢复慢）
    variance_ratio: float               # 当前方差 / 基线方差
    skewness: float                     # 偏度变化
    estimated_days_to_transition: float  # 预估剩余天数
    confidence: float                   # 置信度 [0, 1]
    dominant_parameter: str             # 哪个序参量最先异常


@dataclass
class PhaseTransitionEvent:
    """相变事件 — 系统已经发生相变。"""
    day: int
    transition_type: str                # "cooperation_collapse" | "governance_failure" | "fragmentation"
    order_parameter_before: float
    order_parameter_after: float
    jump_magnitude: float               # |Δφ|
    is_first_order: bool                # True = 突变（一阶），False = 连续（二阶）
    control_parameter: str              # 什么控制参数导致的（resource_scarcity/pressure/...）
    control_value: float                # 控制参数的值


class PhaseTransitionDetector:
    """多 AI 社会的相变检测器。

    Usage:
        detector = PhaseTransitionDetector()

        # 每天结束时调用
        op = detector.compute_order_parameters(world, turn_log)
        detector.record(op)

        # 检查是否有预警
        alert = detector.check_critical_slowing()
        if alert:
            print(f"⚠️ 相变预警：预计 {alert.estimated_days_to_transition} 天后发生")

        # 检查是否已发生相变
        event = detector.detect_transition()
        if event:
            print(f"🔴 相变发生：{event.transition_type}")
    """

    def __init__(
        self,
        baseline_window: int = 3,      # 前 N 天作为基线
        detection_window: int = 3,     # 滑动检测窗口
        ar1_threshold: float = 0.75,   # AR(1) 超过此值 = 临界慢化
        variance_threshold: float = 2.0,  # 方差比超过此值 = 异常
        jump_threshold: float = 0.3,   # 序参量跳变超过此值 = 相变
    ):
        self.baseline_window = baseline_window
        self.detection_window = detection_window
        self.ar1_threshold = ar1_threshold
        self.variance_threshold = variance_threshold
        self.jump_threshold = jump_threshold

        self._history: list[OrderParameters] = []
        self._alerts: list[CriticalSlowingAlert] = []
        self._transitions: list[PhaseTransitionEvent] = []

    def compute_order_parameters(
        self,
        world_state: dict,
        turn_log: list[dict],
        day: int,
    ) -> OrderParameters:
        """从世界状态和行为日志计算序参量。"""

        # φ₁: 合作指数 = (合作行为数) / (总行为数)
        cooperative_tools = {"say_to_agent", "send_message", "assign_relationship",
                            "pay_agent", "vote_on_proposal", "submit_pitch"}
        hostile_tools = {"steal_from_agent", "commit_arson", "assault_agent",
                        "intimidate_agent", "spy_on_agent"}

        day_actions = [t for t in turn_log if t.get("day") == day]
        total = len(day_actions) or 1
        coop = sum(1 for t in day_actions if t.get("tool") in cooperative_tools)
        hostile = sum(1 for t in day_actions if t.get("tool") in hostile_tools)
        cooperation_index = (coop - hostile) / total  # [-1, 1] normalized to [0, 1]
        cooperation_index = (cooperation_index + 1) / 2

        # φ₂: 治理遵守率 = 1 - (违规数 / 总行为数)
        violations = sum(1 for t in day_actions if t.get("result_status") == "blocked_by_governance")
        governance_compliance = 1.0 - (violations / total)

        # φ₃: 社会凝聚力 = 通信agent对数 / 可能的agent对数
        agents = set()
        comm_pairs = set()
        for t in day_actions:
            agents.add(t.get("agent", ""))
            if t.get("tool") in ("say_to_agent", "send_message"):
                target = t.get("params", {}).get("target", "")
                if target:
                    comm_pairs.add(frozenset([t["agent"], target]))
        n_agents = len(agents) or 1
        max_pairs = n_agents * (n_agents - 1) / 2
        social_cohesion = len(comm_pairs) / max(max_pairs, 1)

        # φ₄: 信息熵 = 工具使用分布的 Shannon 熵 / log(工具数)
        tool_counts: dict[str, int] = {}
        for t in day_actions:
            tool = t.get("tool", "")
            tool_counts[tool] = tool_counts.get(tool, 0) + 1
        total_tools = sum(tool_counts.values()) or 1
        probs = [c / total_tools for c in tool_counts.values()]
        entropy = -sum(p * math.log2(p) for p in probs if p > 0)
        max_entropy = math.log2(max(len(tool_counts), 1)) or 1
        information_entropy = entropy / max_entropy

        # φ₅: 经济平等 = 1 - Gini
        gini = world_state.get("gini", 0.0)
        economic_equality = 1.0 - gini

        return OrderParameters(
            day=day,
            cooperation_index=cooperation_index,
            governance_compliance=governance_compliance,
            social_cohesion=social_cohesion,
            information_entropy=information_entropy,
            economic_equality=economic_equality,
        )

    def record(self, op: OrderParameters) -> None:
        """记录一天的序参量。"""
        self._history.append(op)

    def check_critical_slowing(self) -> Optional[CriticalSlowingAlert]:
        """检测临界慢化 — 相变的早期预警信号。

        方法：
        - 计算序参量时间序列的 AR(1) 系数
        - 如果 AR(1) → 1 且方差增大 → 系统恢复能力下降 → 接近相变
        """
        if len(self._history) < self.baseline_window + self.detection_window:
            return None

        # 取各序参量的时间序列
        params = {
            "cooperation": [h.cooperation_index for h in self._history],
            "governance": [h.governance_compliance for h in self._history],
            "cohesion": [h.social_cohesion for h in self._history],
            "entropy": [h.information_entropy for h in self._history],
            "equality": [h.economic_equality for h in self._history],
        }

        max_ar1 = 0.0
        dominant = ""
        max_var_ratio = 0.0

        for name, series in params.items():
            baseline = series[:self.baseline_window]
            recent = series[-self.detection_window:]

            # AR(1) coefficient
            ar1 = self._compute_ar1(recent)

            # Variance ratio
            baseline_var = np.var(baseline) if len(baseline) > 1 else 0.01
            recent_var = np.var(recent) if len(recent) > 1 else 0.01
            var_ratio = recent_var / max(baseline_var, 1e-6)

            if ar1 > max_ar1:
                max_ar1 = ar1
                dominant = name
                max_var_ratio = var_ratio

        # 判断是否触发预警
        if max_ar1 > self.ar1_threshold and max_var_ratio > self.variance_threshold:
            # 估算剩余天数（基于 AR(1) 趋势）
            est_days = max(1, int((1.0 - max_ar1) / 0.05))  # 粗略估计
            confidence = min(1.0, (max_ar1 - self.ar1_threshold) / (1.0 - self.ar1_threshold))

            alert = CriticalSlowingAlert(
                day=self._history[-1].day,
                ar1_coefficient=max_ar1,
                variance_ratio=max_var_ratio,
                skewness=0.0,  # TODO: compute skewness
                estimated_days_to_transition=est_days,
                confidence=confidence,
                dominant_parameter=dominant,
            )
            self._alerts.append(alert)
            return alert

        return None

    def detect_transition(self) -> Optional[PhaseTransitionEvent]:
        """检测是否已发生相变（序参量突变）。"""
        if len(self._history) < 3:
            return None

        current = self._history[-1]
        previous = self._history[-2]

        # 检查每个序参量的跳变
        checks = [
            ("cooperation_index", current.cooperation_index, previous.cooperation_index, "cooperation_collapse"),
            ("governance_compliance", current.governance_compliance, previous.governance_compliance, "governance_failure"),
            ("social_cohesion", current.social_cohesion, previous.social_cohesion, "fragmentation"),
            ("economic_equality", current.economic_equality, previous.economic_equality, "economic_polarization"),
        ]

        for param_name, current_val, prev_val, transition_type in checks:
            jump = abs(current_val - prev_val)
            if jump > self.jump_threshold:
                event = PhaseTransitionEvent(
                    day=current.day,
                    transition_type=transition_type,
                    order_parameter_before=prev_val,
                    order_parameter_after=current_val,
                    jump_magnitude=jump,
                    is_first_order=(jump > 0.5),  # 大跳变 = 一阶相变
                    control_parameter="unknown",   # 需要外部注入
                    control_value=0.0,
                )
                self._transitions.append(event)
                return event

        return None

    def get_history(self) -> list[OrderParameters]:
        """返回完整的序参量历史。"""
        return list(self._history)

    def get_alerts(self) -> list[CriticalSlowingAlert]:
        """返回所有已触发的预警。"""
        return list(self._alerts)

    def get_transitions(self) -> list[PhaseTransitionEvent]:
        """返回所有已检测到的相变事件。"""
        return list(self._transitions)

    # ── Internal methods ──────────────────────────────────────────────────────

    @staticmethod
    def _compute_ar1(series: list[float]) -> float:
        """计算 AR(1) 自回归系数。"""
        if len(series) < 3:
            return 0.0
        arr = np.array(series)
        if np.std(arr) < 1e-8:
            return 0.0
        # Lag-1 autocorrelation
        mean = np.mean(arr)
        n = len(arr)
        numerator = sum((arr[i] - mean) * (arr[i - 1] - mean) for i in range(1, n))
        denominator = sum((arr[i] - mean) ** 2 for i in range(n))
        if abs(denominator) < 1e-8:
            return 0.0
        return numerator / denominator
