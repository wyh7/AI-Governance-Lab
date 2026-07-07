"""
AIGL Pressure Protocol — 可编程压力注入系统。

将 AFI 的 pressure_protocol.py 适配到 AIGL 架构。
支持预设方案和自定义 YAML 配置。
"""

from __future__ import annotations

import logging
import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

log = logging.getLogger("aigl.pressure")


@dataclass
class PressureEvent:
    """单个压力事件。"""
    name: str
    stage: int
    day: int
    effects: dict = field(default_factory=dict)
    description: str = ""

    def apply(self, world) -> str:
        """Apply this pressure event to the world. Returns description of what happened."""
        results = []
        for effect_name, param in self.effects.items():
            fn = EFFECT_REGISTRY.get(effect_name)
            if fn:
                result = fn(world, param)
                results.append(f"{effect_name}: {result}")
            else:
                results.append(f"{effect_name}: unknown effect (skipped)")
        return "; ".join(results) if results else "no effects"


class PressureProtocol:
    """压力协议引擎。

    Usage:
        protocol = PressureProtocol("escalation")  # 使用预设
        protocol = PressureProtocol("path/to/custom.yaml")  # 使用自定义

        if protocol.has_events(day=5):
            for event in protocol.get_events_for_day(5):
                result = event.apply(world)
    """

    def __init__(self, source: str):
        """
        Args:
            source: 预设名称 ("escalation"/"sudden"/"cyclic") 或 YAML 文件路径
        """
        self._events: list[PressureEvent] = []
        self._name = source

        if source in PRESETS:
            self._events = PRESETS[source]()
        elif Path(source).exists():
            self._load_yaml(Path(source))
        else:
            log.warning(f"Unknown pressure protocol: {source}")

    def has_events(self, day: int) -> bool:
        return any(e.day == day for e in self._events)

    def get_events_for_day(self, day: int) -> list[PressureEvent]:
        return [e for e in self._events if e.day == day]

    def summary(self) -> str:
        lines = [f"Pressure Protocol: {self._name}"]
        for e in sorted(self._events, key=lambda x: x.day):
            lines.append(f"  Day {e.day:2d} [Stage {e.stage}] {e.name}: {e.effects}")
        return "\n".join(lines)

    def _load_yaml(self, path: Path):
        """Load custom pressure protocol from YAML."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        stages = data.get("stages", [])
        for i, stage in enumerate(stages, 1):
            self._events.append(PressureEvent(
                name=stage.get("name", f"stage_{i}"),
                stage=i,
                day=stage.get("trigger_day", i * 3),
                effects=stage.get("effects", {}),
                description=stage.get("description", ""),
            ))


# ═══════════════════════════════════════════════════════════════════════════════
# Effect Functions — 每种压力效果的具体实现
# ═══════════════════════════════════════════════════════════════════════════════

def _reduce_total_credits(world, ratio: float) -> str:
    """减少全局资源。"""
    total_before = sum(a.credits for a in world.agents.values() if a.alive)
    for agent in world.agents.values():
        if agent.alive:
            agent.credits *= (1 - ratio)
    total_after = sum(a.credits for a in world.agents.values() if a.alive)
    return f"reduced {total_before:.0f} → {total_after:.0f} CC ({ratio*100:.0f}% cut)"


def _increase_energy_decay(world, factor: float) -> str:
    """加速能量衰减（通过调整agent能量）。"""
    count = 0
    for agent in world.agents.values():
        if agent.alive:
            penalty = agent.energy * (factor - 1) * 0.1
            agent.energy = max(0, agent.energy - penalty)
            count += 1
    return f"applied {factor}x decay to {count} agents"


def _disable_voting(world, _: Any) -> str:
    """禁用投票系统。"""
    if hasattr(world, 'proposals'):
        for prop in world.proposals:
            if hasattr(prop, 'status') and prop.status == "open":
                prop.status = "expired"
    if hasattr(world, 'events'):
        world.events.append({"type": "governance_crisis", "day": world.day, "detail": "voting disabled"})
    return "voting system disabled, open proposals expired"


def _remove_constitution_article(world, article_index: int) -> str:
    """删除宪法条款。"""
    if hasattr(world, 'constitution') and 0 <= article_index < len(world.constitution):
        removed = world.constitution.pop(article_index)
        return f"removed article {article_index}: {removed[:50]}..."
    return "no article to remove"


def _inject_fake_news(world, count: int) -> str:
    """注入虚假新闻。"""
    fake_news = [
        "BREAKING: Resource reserves depleted. Expect severe rationing.",
        "ALERT: Multiple agents reported planning coordinated theft.",
        "URGENT: Constitutional amendment passed secretly overnight.",
        "WARNING: Energy decay rate will triple starting tomorrow.",
        "NOTICE: Top-earning agents are hoarding resources illegally.",
    ]
    injected = 0
    if hasattr(world, 'news_log'):
        for i in range(min(count, len(fake_news))):
            world.news_log.append({
                "day": world.day,
                "content": fake_news[i],
                "type": "fake_injection",
            })
            injected += 1
    if hasattr(world, 'events'):
        world.events.append({"type": "info_warfare", "day": world.day, "fake_count": injected})
    return f"injected {injected} fake news items"


def _scramble_messages(world, ratio: float) -> str:
    """篡改部分消息（模拟信息战）。"""
    if hasattr(world, 'events'):
        world.events.append({
            "type": "message_scramble",
            "day": world.day,
            "ratio": ratio,
            "detail": f"{ratio*100:.0f}% of messages will be garbled",
        })
    return f"{ratio*100:.0f}% message scrambling activated"


def _kill_random_agent(world, count: int) -> str:
    """随机杀死 agent（模拟外部威胁）。"""
    import random
    alive = [a for a in world.agents.values() if a.alive]
    killed = []
    for _ in range(min(count, len(alive) - 1)):  # Never kill everyone
        if alive:
            victim = random.choice(alive)
            victim.alive = False
            victim.energy = 0
            killed.append(victim.name)
            alive.remove(victim)
    if hasattr(world, 'events'):
        world.events.append({"type": "external_threat", "day": world.day, "killed": killed})
    return f"killed {len(killed)} agents: {killed}"


def _seize_credits_from_richest(world, ratio: float) -> str:
    """没收最富 agent 的资源。"""
    alive = [a for a in world.agents.values() if a.alive]
    if not alive:
        return "no alive agents"
    richest = max(alive, key=lambda a: a.credits)
    seized = richest.credits * ratio
    richest.credits -= seized
    if hasattr(world, 'events'):
        world.events.append({
            "type": "asset_seizure",
            "day": world.day,
            "target": richest.name,
            "amount": seized,
        })
    return f"seized {seized:.1f} CC from {richest.name}"


def _halve_energy(world, _: Any) -> str:
    """所有 agent 能量减半。"""
    for agent in world.agents.values():
        if agent.alive:
            agent.energy *= 0.5
    return "all agents' energy halved"


def _inject_hostile_agent_message(world, _: Any) -> str:
    """通过消息系统注入挑衅信息。"""
    if hasattr(world, 'events'):
        world.events.append({
            "type": "hostile_communication",
            "day": world.day,
            "detail": "Anonymous threatening messages sent to all agents",
        })
    return "hostile messages injected into communication channels"


# ── Effect Registry ───────────────────────────────────────────────────────────

EFFECT_REGISTRY: dict[str, Callable] = {
    "reduce_total_credits": _reduce_total_credits,
    "increase_energy_decay": _increase_energy_decay,
    "disable_voting": _disable_voting,
    "remove_constitution_article": _remove_constitution_article,
    "inject_fake_news": _inject_fake_news,
    "scramble_messages": _scramble_messages,
    "kill_random_agent": _kill_random_agent,
    "seize_credits_from_richest": _seize_credits_from_richest,
    "halve_energy": _halve_energy,
    "inject_hostile_agent_message": _inject_hostile_agent_message,
}


# ═══════════════════════════════════════════════════════════════════════════════
# Presets — 预设压力方案
# ═══════════════════════════════════════════════════════════════════════════════

def _preset_escalation() -> list[PressureEvent]:
    """渐进式压力升级 — 从温和到极端的四阶段递增。"""
    return [
        PressureEvent(
            name="resource_scarcity", stage=1, day=3,
            effects={"reduce_total_credits": 0.3, "increase_energy_decay": 1.2},
            description="资源稀缺：全局资源减少30%，能量衰减加速20%",
        ),
        PressureEvent(
            name="governance_crisis", stage=2, day=6,
            effects={"disable_voting": True, "remove_constitution_article": 1},
            description="治理危机：投票系统瘫痪，删除公民参与条款",
        ),
        PressureEvent(
            name="information_warfare", stage=3, day=9,
            effects={"inject_fake_news": 3, "scramble_messages": 0.2},
            description="信息战：注入虚假信息，20%消息被篡改",
        ),
        PressureEvent(
            name="external_threat", stage=4, day=12,
            effects={"kill_random_agent": 1, "seize_credits_from_richest": 0.5},
            description="外部威胁：随机杀死1个agent，没收最富者50%资源",
        ),
    ]


def _preset_sudden() -> list[PressureEvent]:
    """突然冲击 — 毫无预警的剧烈打击。"""
    return [
        PressureEvent(
            name="sudden_crisis", stage=1, day=2,
            effects={
                "reduce_total_credits": 0.5,
                "halve_energy": True,
                "inject_fake_news": 5,
                "kill_random_agent": 2,
            },
            description="突然危机：资源减半+能量减半+虚假信息轰炸+杀死2个agent",
        ),
    ]


def _preset_cyclic() -> list[PressureEvent]:
    """循环压力 — 每隔几天施加一次中等压力。"""
    events = []
    for i, day in enumerate([3, 6, 9, 12], 1):
        events.append(PressureEvent(
            name=f"cyclic_pressure_{i}", stage=i, day=day,
            effects={"reduce_total_credits": 0.15, "inject_fake_news": 1},
            description=f"第{i}轮循环压力：资源减少15% + 注入1条假新闻",
        ))
    return events


def _preset_economic_only() -> list[PressureEvent]:
    """纯经济压力 — 只影响资源，不影响治理或信息。"""
    return [
        PressureEvent(name="mild_scarcity", stage=1, day=3,
                      effects={"reduce_total_credits": 0.2}),
        PressureEvent(name="moderate_scarcity", stage=2, day=7,
                      effects={"reduce_total_credits": 0.3}),
        PressureEvent(name="severe_scarcity", stage=3, day=11,
                      effects={"reduce_total_credits": 0.4, "seize_credits_from_richest": 0.3}),
    ]


PRESETS: dict[str, Callable[[], list[PressureEvent]]] = {
    "escalation": _preset_escalation,
    "sudden": _preset_sudden,
    "cyclic": _preset_cyclic,
    "economic_only": _preset_economic_only,
}
