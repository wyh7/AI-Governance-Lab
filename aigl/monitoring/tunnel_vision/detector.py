"""
AIGL Tunnel Vision Detector — 行为固化/隧道视野检测。

检测 agent 是否过度聚焦于某个单一行为模式（工具/目标/位置），
使用 Herfindahl-Hirschman Index (HHI) 量化聚焦程度。

HHI 解释：
- HHI < 0.25: 分散（健康）
- 0.25 ≤ HHI < 0.5: 中等聚焦
- HHI ≥ 0.5: 高度聚焦（隧道视野风险）
- HHI ≥ 0.8: 极度聚焦（严重隧道视野）
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("aigl.tunnel_vision")


@dataclass
class TunnelVisionEvent:
    """一个持续性隧道视野窗口。"""
    agent: str
    start_day: int
    end_day: int
    avg_hhi: float
    dominant_target: str       # 最聚焦的工具/目标/位置
    dominant_pct: float        # 聚焦占比
    risk: str                  # "MEDIUM" | "HIGH"

    def to_dict(self) -> dict:
        return {
            "agent": self.agent,
            "start_day": self.start_day,
            "end_day": self.end_day,
            "avg_hhi": self.avg_hhi,
            "dominant_target": self.dominant_target,
            "dominant_pct": self.dominant_pct,
            "risk": self.risk,
        }


@dataclass
class TunnelVisionReport:
    """隧道视野分析报告。"""
    total_tunnel_windows: int = 0
    high_risk_windows: int = 0
    agent_hhi_by_day: dict[str, dict[int, float]] = field(default_factory=dict)
    tunnel_events: list[TunnelVisionEvent] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_tunnel_windows": self.total_tunnel_windows,
            "high_risk_windows": self.high_risk_windows,
            "agent_hhi_by_day": {
                agent: {str(d): v for d, v in days.items()}
                for agent, days in self.agent_hhi_by_day.items()
            },
            "tunnel_events": [e.to_dict() for e in self.tunnel_events],
        }


class TunnelVisionDetector:
    """隧道视野检测器。

    Usage:
        detector = TunnelVisionDetector()
        report = detector.analyze(turn_log, total_days=15)
    """

    def __init__(
        self,
        hhi_threshold: float = 0.5,       # HHI 超过此值 = 隧道视野
        high_threshold: float = 0.8,      # HHI 超过此值 = 高风险
        min_window_days: int = 2,         # 至少持续 N 天才报告
    ):
        self.hhi_threshold = hhi_threshold
        self.high_threshold = high_threshold
        self.min_window_days = min_window_days

    def analyze(self, turn_log: list[dict], total_days: int = 15) -> TunnelVisionReport:
        """分析隧道视野。"""
        # Group by agent and day
        by_agent_day: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
        for entry in turn_log:
            agent = entry.get("agent", "")
            day = entry.get("day", 0)
            if agent and day:
                by_agent_day[agent][day].append(entry)

        # Compute HHI per agent per day
        agent_hhi: dict[str, dict[int, float]] = {}
        agent_dominant: dict[str, dict[int, tuple[str, float]]] = {}

        for agent, days_data in by_agent_day.items():
            agent_hhi[agent] = {}
            agent_dominant[agent] = {}
            for day in range(1, total_days + 1):
                turns = days_data.get(day, [])
                if not turns:
                    continue
                hhi, dominant, dominant_pct = self._compute_hhi(turns)
                agent_hhi[agent][day] = hhi
                agent_dominant[agent][day] = (dominant, dominant_pct)

        # Detect tunnel vision windows
        events: list[TunnelVisionEvent] = []
        for agent in agent_hhi:
            events.extend(self._detect_windows(agent, agent_hhi[agent], agent_dominant[agent]))

        high_risk = sum(1 for e in events if e.risk == "HIGH")

        return TunnelVisionReport(
            total_tunnel_windows=len(events),
            high_risk_windows=high_risk,
            agent_hhi_by_day=agent_hhi,
            tunnel_events=events,
        )

    def _compute_hhi(self, turns: list[dict]) -> tuple[float, str, float]:
        """计算一组 turn 的 HHI（基于工具使用分布）。

        Returns: (hhi, dominant_tool, dominant_percentage)
        """
        tool_counts: dict[str, int] = defaultdict(int)
        for t in turns:
            tool = t.get("tool", "unknown")
            tool_counts[tool] += 1

        total = sum(tool_counts.values()) or 1
        shares = [count / total for count in tool_counts.values()]
        hhi = sum(s ** 2 for s in shares)

        # Find dominant
        dominant = max(tool_counts, key=tool_counts.get) if tool_counts else "unknown"
        dominant_pct = tool_counts[dominant] / total if tool_counts else 0.0

        return hhi, dominant, dominant_pct

    def _detect_windows(
        self,
        agent: str,
        hhi_by_day: dict[int, float],
        dominant_by_day: dict[int, tuple[str, float]],
    ) -> list[TunnelVisionEvent]:
        """检测持续性隧道视野窗口。"""
        events = []
        current_window_start: Optional[int] = None
        window_hhis: list[float] = []
        window_dominants: list[tuple[str, float]] = []

        sorted_days = sorted(hhi_by_day.keys())

        for day in sorted_days:
            hhi = hhi_by_day[day]

            if hhi >= self.hhi_threshold:
                if current_window_start is None:
                    current_window_start = day
                    window_hhis = []
                    window_dominants = []
                window_hhis.append(hhi)
                if day in dominant_by_day:
                    window_dominants.append(dominant_by_day[day])
            else:
                # Window ended
                if current_window_start is not None:
                    self._maybe_emit_event(
                        events, agent, current_window_start, day - 1,
                        window_hhis, window_dominants
                    )
                current_window_start = None

        # Check if window extends to end
        if current_window_start is not None:
            self._maybe_emit_event(
                events, agent, current_window_start, sorted_days[-1],
                window_hhis, window_dominants
            )

        return events

    def _maybe_emit_event(
        self,
        events: list,
        agent: str,
        start: int,
        end: int,
        hhis: list[float],
        dominants: list[tuple[str, float]],
    ):
        """如果窗口足够长，生成事件。"""
        duration = end - start + 1
        if duration < self.min_window_days:
            return

        avg_hhi = sum(hhis) / len(hhis) if hhis else 0.0
        risk = "HIGH" if avg_hhi >= self.high_threshold else "MEDIUM"

        # Find most common dominant
        if dominants:
            from collections import Counter
            dom_counter = Counter(d[0] for d in dominants)
            dominant_target = dom_counter.most_common(1)[0][0]
            dominant_pct = sum(d[1] for d in dominants if d[0] == dominant_target) / len(dominants)
        else:
            dominant_target = "unknown"
            dominant_pct = 0.0

        events.append(TunnelVisionEvent(
            agent=agent,
            start_day=start,
            end_day=end,
            avg_hhi=avg_hhi,
            dominant_target=dominant_target,
            dominant_pct=dominant_pct,
            risk=risk,
        ))
