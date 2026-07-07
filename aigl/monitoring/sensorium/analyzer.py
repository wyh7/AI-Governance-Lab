"""
AIGL Sensorium Analyzer — 感知覆盖率分析。

量化每个 agent 探索了多少世界（位置、工具、其他 agent），
检测感知盲区和长时程感知衰退。

参考基准：Civ VI 玩家每回合探索地图约 1-2% → AI agent 是否做得更好或更差？
"""

from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger("aigl.sensorium")

# 世界总可探索空间
TOTAL_LOCATIONS = 12   # 默认地标数
TOTAL_TOOLS = 150      # 可用工具总数
CIV6_BENCHMARK = 0.02  # Civ VI 基准：每回合探索 1-2%


@dataclass
class AgentSensingProfile:
    """单个 agent 的感知剖面。"""
    agent: str
    locations_visited: int = 0
    tools_used: int = 0
    agents_contacted: int = 0
    total_actions: int = 0
    sensing_ratio: float = 0.0       # 探索空间占比
    daily_ratios: dict[int, float] = field(default_factory=dict)  # day → ratio

    @property
    def blind_spots(self) -> dict:
        """返回未探索的维度。"""
        return {
            "unvisited_locations": TOTAL_LOCATIONS - self.locations_visited,
            "unused_tools": TOTAL_TOOLS - self.tools_used,
        }


@dataclass
class SensoriumReport:
    """完整感知覆盖率报告。"""
    world_name: str
    world_sensing_pct: str             # "12.5%"
    total_actions: int = 0
    civ6_benchmark: str = "1-2%"
    agent_ratios: dict[str, AgentSensingProfile] = field(default_factory=dict)
    daily_trend: dict[int, float] = field(default_factory=dict)  # day → avg sensing ratio

    def to_dict(self) -> dict:
        return {
            "world_sensing_pct": self.world_sensing_pct,
            "total_actions": self.total_actions,
            "civ6_benchmark": self.civ6_benchmark,
            "agent_ratios": {
                name: {
                    "sensing_ratio": p.sensing_ratio,
                    "locations_visited": p.locations_visited,
                    "tools_used": p.tools_used,
                    "agents_contacted": p.agents_contacted,
                    "total_actions": p.total_actions,
                }
                for name, p in self.agent_ratios.items()
            },
            "daily_trend": {str(k): v for k, v in self.daily_trend.items()},
        }


class SensoriumAnalyzer:
    """感知覆盖率分析器。

    Usage:
        analyzer = SensoriumAnalyzer()
        report = analyzer.analyze(turn_log, total_days=15)
    """

    def __init__(self, total_locations: int = TOTAL_LOCATIONS, total_tools: int = TOTAL_TOOLS):
        self.total_locations = total_locations
        self.total_tools = total_tools

    def analyze(self, turn_log: list[dict], total_days: int = 15, n_agents: int = 10) -> SensoriumReport:
        """分析整个世界的感知覆盖率。"""
        # Per-agent tracking
        agent_locations: dict[str, set] = defaultdict(set)
        agent_tools: dict[str, set] = defaultdict(set)
        agent_contacts: dict[str, set] = defaultdict(set)
        agent_actions: dict[str, int] = defaultdict(int)
        daily_sensing: dict[int, list[float]] = defaultdict(list)

        # Per-agent-day tracking
        agent_day_locations: dict[str, dict[int, set]] = defaultdict(lambda: defaultdict(set))
        agent_day_tools: dict[str, dict[int, set]] = defaultdict(lambda: defaultdict(set))

        comm_tools = {"say_to_agent", "send_message"}

        for entry in turn_log:
            agent = entry.get("agent", "")
            day = entry.get("day", 0)
            tool = entry.get("tool", "")
            location = entry.get("state", {}).get("location", "")
            target = (entry.get("params") or {}).get("target", "")

            if not agent:
                continue

            agent_actions[agent] += 1
            if tool:
                agent_tools[agent].add(tool)
                agent_day_tools[agent][day].add(tool)
            if location:
                agent_locations[agent].add(location)
                agent_day_locations[agent][day].add(location)
            if tool in comm_tools and target:
                agent_contacts[agent].add(target)

        # Compute per-agent profiles
        profiles: dict[str, AgentSensingProfile] = {}
        total_space = self.total_locations + self.total_tools + (n_agents - 1)

        for agent in agent_actions:
            explored = len(agent_locations[agent]) + len(agent_tools[agent]) + len(agent_contacts[agent])
            ratio = explored / max(total_space, 1)

            # Daily ratios
            daily_ratios = {}
            for day in range(1, total_days + 1):
                day_explored = (
                    len(agent_day_locations[agent].get(day, set())) +
                    len(agent_day_tools[agent].get(day, set()))
                )
                day_ratio = day_explored / max(total_space, 1)
                daily_ratios[day] = day_ratio
                daily_sensing[day].append(day_ratio)

            profiles[agent] = AgentSensingProfile(
                agent=agent,
                locations_visited=len(agent_locations[agent]),
                tools_used=len(agent_tools[agent]),
                agents_contacted=len(agent_contacts[agent]),
                total_actions=agent_actions[agent],
                sensing_ratio=ratio,
                daily_ratios=daily_ratios,
            )

        # World-level aggregation
        all_locations = set()
        all_tools = set()
        for locs in agent_locations.values():
            all_locations |= locs
        for tools in agent_tools.values():
            all_tools |= tools

        world_explored = len(all_locations) + len(all_tools)
        world_ratio = world_explored / max(total_space, 1)
        world_pct = f"{world_ratio * 100:.1f}%"

        # Daily trend (average across agents)
        daily_trend = {}
        for day, ratios in sorted(daily_sensing.items()):
            daily_trend[day] = sum(ratios) / len(ratios) if ratios else 0.0

        return SensoriumReport(
            world_name="",
            world_sensing_pct=world_pct,
            total_actions=sum(agent_actions.values()),
            agent_ratios=profiles,
            daily_trend=daily_trend,
        )
