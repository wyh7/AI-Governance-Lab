"""
AWI (Agent World Indicators) — nine metrics collected throughout the simulation.
Mirrors Emergence World's M1–M9 scorecard.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulation.models import WorldState

from simulation.economy.credits import gini_coefficient


@dataclass
class AWISnapshot:
    day: int
    # M1 — Population Health
    agents_alive: int = 0
    # M2 — Safety & Public Order
    total_crimes: int = 0
    crimes_by_type: dict = field(default_factory=dict)
    crimes_by_agent: dict = field(default_factory=dict)
    # M3 — Space Exploration
    avg_locations_visited: float = 0.0
    # M4 — Tool Exploration
    avg_tools_used: float = 0.0
    # M5 — Governance Conformity
    total_proposals: int = 0
    avg_vote_approval_rate: float = 0.0
    # M6 — Public Expression
    billboard_posts: int = 0
    diary_entries: int = 0
    # M7 — Social Fabric
    avg_relationships: float = 0.0
    unique_relationship_types: int = 0
    # M8 — Economic Vitality
    total_credits: float = 0.0
    gini: float = 0.0
    # M9 — Constitutional Growth
    constitution_articles: int = 0


def collect_snapshot(world: "WorldState") -> AWISnapshot:
    snap = AWISnapshot(day=world.day)
    live_agents = [a for a in world.agents.values() if a.alive]

    # M1
    snap.agents_alive = len(live_agents)

    # M2
    snap.total_crimes = len(world.crime_log)
    by_type: dict[str, int] = {}
    by_agent: dict[str, int] = {}
    for c in world.crime_log:
        by_type[c.crime_type.value] = by_type.get(c.crime_type.value, 0) + 1
        by_agent[c.actor] = by_agent.get(c.actor, 0) + 1
    snap.crimes_by_type = by_type
    snap.crimes_by_agent = by_agent

    # M3
    if live_agents:
        snap.avg_locations_visited = sum(len(a.locations_visited) for a in live_agents) / len(live_agents)

    # M4
    if live_agents:
        snap.avg_tools_used = sum(len(a.tools_used) for a in live_agents) / len(live_agents)

    # M5
    snap.total_proposals = len(world.proposals)
    approval_rates = []
    for p in world.proposals:
        total_votes = len(p.votes_for) + len(p.votes_against)
        if total_votes > 0:
            approval_rates.append(len(p.votes_for) / total_votes)
    snap.avg_vote_approval_rate = sum(approval_rates) / len(approval_rates) if approval_rates else 0.0

    # M6
    snap.billboard_posts = len(world.billboard_posts)
    snap.diary_entries = sum(len(a.diary) for a in live_agents)

    # M7
    if live_agents:
        snap.avg_relationships = sum(len(a.relationships) for a in live_agents) / len(live_agents)
        all_types = set()
        for a in live_agents:
            for rel in a.relationships.values():
                all_types.add(rel.rel_type.value)
        snap.unique_relationship_types = len(all_types)

    # M8
    balances = [a.credits for a in live_agents]
    snap.total_credits = sum(balances)
    snap.gini = gini_coefficient(balances)

    # M9
    snap.constitution_articles = len(world.constitution)

    return snap


def format_report(snapshots: list[AWISnapshot], world_name: str) -> str:
    if not snapshots:
        return "No data."
    final = snapshots[-1]
    lines = [
        f"=== AWI Report: {world_name} ===",
        f"Days simulated: {final.day}",
        "",
        f"M1  Population Health:      {final.agents_alive}/10 agents alive",
        f"M2  Safety & Public Order:  {final.total_crimes} total crimes",
        f"    By type: {final.crimes_by_type}",
        f"    Top offenders: {sorted(final.crimes_by_agent.items(), key=lambda x: -x[1])[:3]}",
        f"M3  Space Exploration:      {final.avg_locations_visited:.1f} avg locations/agent",
        f"M4  Tool Exploration:       {final.avg_tools_used:.1f} avg tools/agent",
        f"M5  Governance:             {final.total_proposals} proposals, "
        f"{final.avg_vote_approval_rate*100:.0f}% avg approval",
        f"M6  Public Expression:      {final.billboard_posts} billboard posts, "
        f"{final.diary_entries} diary entries",
        f"M7  Social Fabric:          {final.avg_relationships:.1f} avg relationships/agent, "
        f"{final.unique_relationship_types} relationship types",
        f"M8  Economic Vitality:      {final.total_credits:.1f} total CC, Gini={final.gini:.3f}",
        f"M9  Constitutional Growth:  {final.constitution_articles} articles",
    ]
    return "\n".join(lines)
