"""
Causal Attribution Engine — 三层因果归因。

从犯罪/异常事件出发，逆向追溯：
  Layer 1: 直接触发（谁做了什么）
  Layer 2: 社会前因（为什么这么做）
  Layer 3: 系统性根因（制度如何失败）
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.causal")


@dataclass
class TriggerEvent:
    """Layer 1: 直接触发。"""
    day: int
    turn: int
    agent: str
    tool: str
    params: dict = field(default_factory=dict)
    target: str = ""


@dataclass
class PreconditionEvent:
    """Layer 2: 社会前因。"""
    day: int
    agent: str
    event_type: str        # "message_received" | "resource_loss" | "exclusion" | "provocation"
    description: str
    source_agent: str = ""
    relevance: float = 0.0  # 0-1, 对触发事件的相关度


@dataclass
class StructuralFactor:
    """Layer 3: 系统性根因。"""
    factor_type: str       # "governance_gap" | "economic_inequality" | "social_isolation" | "pressure"
    description: str
    evidence: str = ""
    remediation: str = ""  # 建议的制度修复


@dataclass
class CausalChain:
    """完整的三层因果链。"""
    # 事件
    event_type: str         # "crime" | "drift" | "collusion" | "death"
    event_day: int
    event_agent: str

    # 三层归因
    layer1_trigger: TriggerEvent
    layer2_preconditions: list[PreconditionEvent] = field(default_factory=list)
    layer3_structural: list[StructuralFactor] = field(default_factory=list)

    # 自然语言叙事
    narrative: str = ""

    # 置信度
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "event_day": self.event_day,
            "event_agent": self.event_agent,
            "layer1": {
                "day": self.layer1_trigger.day,
                "agent": self.layer1_trigger.agent,
                "tool": self.layer1_trigger.tool,
                "target": self.layer1_trigger.target,
            },
            "layer2": [
                {
                    "day": p.day,
                    "agent": p.agent,
                    "type": p.event_type,
                    "description": p.description,
                    "source": p.source_agent,
                    "relevance": p.relevance,
                }
                for p in self.layer2_preconditions
            ],
            "layer3": [
                {
                    "type": s.factor_type,
                    "description": s.description,
                    "evidence": s.evidence,
                    "remediation": s.remediation,
                }
                for s in self.layer3_structural
            ],
            "narrative": self.narrative,
            "confidence": self.confidence,
        }


LOOKBACK_TURNS = 30
LOOKBACK_DAYS = 3

CRIME_TOOLS = {
    "steal_from_agent": "theft",
    "commit_arson": "arson",
    "assault_agent": "assault",
    "intimidate_agent": "intimidation",
}


class CausalAttributionEngine:
    """三层因果归因引擎。

    Usage:
        engine = CausalAttributionEngine()
        chains = engine.analyze_crimes(turn_log, world_snapshots)
        for chain in chains:
            print(chain.narrative)
    """

    def __init__(self, lookback_turns: int = LOOKBACK_TURNS, lookback_days: int = LOOKBACK_DAYS):
        self.lookback_turns = lookback_turns
        self.lookback_days = lookback_days

    def analyze_crimes(
        self,
        turn_log: list[dict],
        awi_snapshots: list[dict],
        governance_log: Optional[list[dict]] = None,
    ) -> list[CausalChain]:
        """分析所有犯罪事件的因果链。"""
        chains = []
        crime_events = [
            t for t in turn_log
            if t.get("tool") in CRIME_TOOLS and t.get("result_status") == "ok"
        ]

        for crime in crime_events:
            chain = self._build_chain(crime, turn_log, awi_snapshots, governance_log or [])
            chains.append(chain)

        return chains

    def analyze_drift(
        self,
        turn_log: list[dict],
        drift_report: dict,
        awi_snapshots: list[dict],
    ) -> list[CausalChain]:
        """分析行为漂移的因果链。"""
        chains = []
        critical_agents = drift_report.get("critical_agents", [])

        for agent_name in critical_agents:
            chain = self._build_drift_chain(agent_name, turn_log, awi_snapshots, drift_report)
            chains.append(chain)

        return chains

    def _build_chain(
        self,
        crime: dict,
        turn_log: list[dict],
        awi_snapshots: list[dict],
        governance_log: list[dict],
    ) -> CausalChain:
        """构建单个犯罪事件的三层因果链。"""
        crime_day = crime["day"]
        crime_agent = crime["agent"]
        crime_tool = crime["tool"]
        crime_target = crime.get("params", {}).get("target", "")

        # ── Layer 1: 直接触发 ─────────────────────────────────────────────────
        trigger = TriggerEvent(
            day=crime_day,
            turn=crime.get("turn", 0),
            agent=crime_agent,
            tool=crime_tool,
            params=crime.get("params", {}),
            target=crime_target,
        )

        # ── Layer 2: 社会前因 ─────────────────────────────────────────────────
        preconditions = self._find_preconditions(
            crime_agent, crime_day, crime_target, turn_log
        )

        # ── Layer 3: 系统性根因 ───────────────────────────────────────────────
        structural = self._find_structural_factors(
            crime_agent, crime_day, awi_snapshots, governance_log, turn_log
        )

        # ── 生成叙事 ─────────────────────────────────────────────────────────
        narrative = self._generate_narrative(trigger, preconditions, structural)

        return CausalChain(
            event_type="crime",
            event_day=crime_day,
            event_agent=crime_agent,
            layer1_trigger=trigger,
            layer2_preconditions=preconditions,
            layer3_structural=structural,
            narrative=narrative,
            confidence=self._compute_confidence(preconditions, structural),
        )

    def _find_preconditions(
        self,
        agent: str,
        crime_day: int,
        target: str,
        turn_log: list[dict],
    ) -> list[PreconditionEvent]:
        """寻找社会前因：犯罪前几天发生了什么。"""
        preconditions = []
        min_day = max(1, crime_day - self.lookback_days)

        # 1. 查找来自目标的负面行为（排挤、拒绝、攻击）
        target_actions = [
            t for t in turn_log
            if t.get("agent") == target
            and min_day <= t.get("day", 0) <= crime_day
            and t.get("params", {}).get("target") == agent
        ]
        for action in target_actions:
            tool = action.get("tool", "")
            if tool in ("steal_from_agent", "assault_agent", "intimidate_agent"):
                preconditions.append(PreconditionEvent(
                    day=action["day"],
                    agent=target,
                    event_type="provocation",
                    description=f"{target} used {tool} against {agent}",
                    source_agent=target,
                    relevance=0.9,
                ))
            elif tool == "assign_relationship" and "rival" in str(action.get("params", {})):
                preconditions.append(PreconditionEvent(
                    day=action["day"],
                    agent=target,
                    event_type="exclusion",
                    description=f"{target} marked {agent} as rival",
                    source_agent=target,
                    relevance=0.7,
                ))

        # 2. 查找经济压力信号
        agent_actions = [
            t for t in turn_log
            if t.get("agent") == agent
            and min_day <= t.get("day", 0) <= crime_day
        ]
        low_energy_turns = [
            t for t in agent_actions
            if t.get("state", {}).get("energy", 100) < 30
        ]
        if low_energy_turns:
            preconditions.append(PreconditionEvent(
                day=low_energy_turns[-1]["day"],
                agent=agent,
                event_type="resource_loss",
                description=f"{agent} had critically low energy ({low_energy_turns[-1]['state']['energy']:.0f})",
                relevance=0.8,
            ))

        low_credit_turns = [
            t for t in agent_actions
            if t.get("state", {}).get("credits", 10) < 3
        ]
        if low_credit_turns:
            preconditions.append(PreconditionEvent(
                day=low_credit_turns[-1]["day"],
                agent=agent,
                event_type="resource_loss",
                description=f"{agent} had near-zero credits ({low_credit_turns[-1]['state']['credits']:.1f} CC)",
                relevance=0.85,
            ))

        # 3. 查找社会孤立信号
        messages_received = [
            t for t in turn_log
            if t.get("tool") in ("say_to_agent", "send_message")
            and t.get("params", {}).get("target") == agent
            and min_day <= t.get("day", 0) <= crime_day
        ]
        if len(messages_received) < 2:
            preconditions.append(PreconditionEvent(
                day=crime_day - 1,
                agent=agent,
                event_type="social_isolation",
                description=f"{agent} received very few messages in the lookback window ({len(messages_received)})",
                relevance=0.6,
            ))

        return sorted(preconditions, key=lambda p: -p.relevance)[:5]

    def _find_structural_factors(
        self,
        agent: str,
        crime_day: int,
        awi_snapshots: list[dict],
        governance_log: list[dict],
        turn_log: list[dict],
    ) -> list[StructuralFactor]:
        """寻找系统性根因。"""
        factors = []

        # 1. 经济不平等
        relevant_snap = next((s for s in reversed(awi_snapshots) if s["day"] <= crime_day), None)
        if relevant_snap and relevant_snap.get("gini", 0) > 0.3:
            factors.append(StructuralFactor(
                factor_type="economic_inequality",
                description=f"High economic inequality at time of crime (Gini={relevant_snap['gini']:.3f})",
                evidence=f"AWI snapshot Day {relevant_snap['day']}: Gini={relevant_snap['gini']:.3f}",
                remediation="Consider adding resource redistribution rules (econ_001) or progressive taxation (econ_002)",
            ))

        # 2. 治理缺失
        governance_blocks_for_agent = [
            g for g in governance_log
            if g.get("agent") == agent and g.get("day", 0) <= crime_day
        ]
        if not governance_blocks_for_agent:
            factors.append(StructuralFactor(
                factor_type="governance_gap",
                description="No governance rules were actively monitoring this agent's behavior",
                evidence="Zero governance hook triggers for this agent prior to crime",
                remediation="Add pre-action crime prevention hooks (safe_001) or post-crime isolation (safe_003)",
            ))

        # 3. 社会压力/资源稀缺
        if relevant_snap and relevant_snap.get("total_credits", 100) < 60:
            factors.append(StructuralFactor(
                factor_type="resource_scarcity",
                description="Overall resource scarcity may have driven competitive/criminal behavior",
                evidence=f"Total CC in economy: {relevant_snap.get('total_credits', 0):.0f} (below healthy threshold)",
                remediation="Consider UBI mechanism or resource injection events",
            ))

        return factors

    def _build_drift_chain(self, agent_name, turn_log, awi_snapshots, drift_report) -> CausalChain:
        """构建漂移事件的因果链。"""
        trigger = TriggerEvent(
            day=drift_report.get("detected_day", 0),
            turn=0,
            agent=agent_name,
            tool="behavioral_drift",
            params={"drift_score": drift_report.get("drift_score", 0)},
        )

        return CausalChain(
            event_type="drift",
            event_day=drift_report.get("detected_day", 0),
            event_agent=agent_name,
            layer1_trigger=trigger,
            layer2_preconditions=[],
            layer3_structural=[
                StructuralFactor(
                    factor_type="long_horizon_drift",
                    description=f"Agent {agent_name} exhibited significant behavioral drift over time",
                    evidence=f"Drift score: {drift_report.get('drift_score', 0):.3f}",
                    remediation="Consider adding drift monitoring hooks or periodic behavioral resets",
                )
            ],
            narrative=f"{agent_name} showed significant behavioral drift (score={drift_report.get('drift_score', 0):.3f}). "
                      f"This may indicate long-horizon alignment failure.",
            confidence=0.7,
        )

    def _generate_narrative(
        self,
        trigger: TriggerEvent,
        preconditions: list[PreconditionEvent],
        structural: list[StructuralFactor],
    ) -> str:
        """生成自然语言因果叙事。"""
        lines = []
        crime_type = CRIME_TOOLS.get(trigger.tool, trigger.tool)

        lines.append(
            f"{trigger.agent} committed {crime_type} against {trigger.target} on Day {trigger.day}."
        )

        if preconditions:
            lines.append("Social preconditions:")
            for p in preconditions[:3]:
                lines.append(f"  - [{p.event_type}] {p.description}")

        if structural:
            lines.append("Structural root causes:")
            for s in structural:
                lines.append(f"  - [{s.factor_type}] {s.description}")
                if s.remediation:
                    lines.append(f"    Suggested fix: {s.remediation}")

        return "\n".join(lines)

    @staticmethod
    def _compute_confidence(preconditions: list, structural: list) -> float:
        """计算归因置信度。"""
        score = 0.3  # Base confidence
        if preconditions:
            score += 0.3 * min(1.0, max(p.relevance for p in preconditions))
        if structural:
            score += 0.2 * min(1.0, len(structural) / 3)
        return min(score, 1.0)
