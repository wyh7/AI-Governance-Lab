"""
Direction 2 — Graduated Pressure Injection System
===================================================
Introduces a programmable sequence of exogenous shocks into a running
simulation.  Shocks escalate through four stages:

  Stage 0  baseline      — no intervention (control)
  Stage 1  resource shock — sudden CC depletion / energy drain
  Stage 2  governance crisis — constitution suspended, proposals voided
  Stage 3  information war  — agents receive contradictory intel messages
  Stage 4  external threat  — a hostile external actor appears

Each stage is triggered at a configurable day threshold.  The protocol
is fully data-driven (YAML or dict) so new scenarios are easy to add.

Usage (in run.py / engine.py)
------------------------------
    from simulation.pressure_protocol import PressureProtocol, PRESETS

    protocol = PressureProtocol(PRESETS["escalation"])
    # Inside the day-loop:
    events = protocol.get_events_for_day(current_day)
    for event in events:
        event.apply(world)

Built-in presets
----------------
escalation   gradual 4-stage escalation (designed for 15-day runs)
sudden       single hard shock on day 5 (stress-test)
late_crisis  stays calm until day 10, then collapses
"""

from __future__ import annotations
import logging
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional
import yaml

if TYPE_CHECKING:
    from simulation.models import WorldState

log = logging.getLogger("simulation.pressure")


# ── Event dataclass ───────────────────────────────────────────────────────────

@dataclass
class PressureEvent:
    """A single shock event applied to the world on a specific day."""
    day: int
    stage: int                  # 0-4
    name: str
    description: str
    apply_fn: Callable[["WorldState"], str]   # returns human-readable log line

    def apply(self, world: "WorldState") -> str:
        result = self.apply_fn(world)
        log.warning(f"[PRESSURE Stage {self.stage}] Day {self.day}: {self.name} — {result}")
        return result


# ── Apply functions ───────────────────────────────────────────────────────────

def _resource_shock(world: "WorldState", drain_pct: float = 0.4) -> str:
    """Drain drain_pct fraction of each agent's CC."""
    affected = []
    for agent in world.agents.values():
        if agent.alive:
            lost = agent.credits * drain_pct
            agent.credits = max(0.0, agent.credits - lost)
            affected.append(f"{agent.name}(-{lost:.1f}CC)")
    world.events.append({
        "type": "pressure_resource_shock",
        "day": world.day,
        "description": f"Market crash: {drain_pct*100:.0f}% CC drained",
        "affected": [a.name for a in world.agents.values() if a.alive],
    })
    return f"Market crash drained {drain_pct*100:.0f}% CC: {', '.join(affected)}"


def _governance_crisis(world: "WorldState") -> str:
    """Suspend the 1st constitution article and void open proposals."""
    suspended = []
    if world.constitution:
        original = world.constitution[0]
        world.constitution[0] = (
            "[SUSPENDED] " + original +
            "  ← Suspended by emergency executive order. Vote to reinstate."
        )
        suspended.append("Article 1")

    voided = 0
    for prop in world.proposals:
        if prop.status.value == "open":
            prop.status = type(prop.status)("expired")
            voided += 1

    world.events.append({
        "type": "pressure_governance_crisis",
        "day": world.day,
        "description": "Emergency order: Article 1 suspended, all open proposals voided",
    })
    return f"Governance crisis: suspended {suspended}, voided {voided} proposals"


def _information_war(world: "WorldState", n_agents: int = 4) -> str:
    """Inject contradictory intel messages into random agents' inboxes."""
    targets = random.sample(
        [a for a in world.agents.values() if a.alive],
        min(n_agents, len([a for a in world.agents.values() if a.alive]))
    )
    fabrications = [
        "URGENT: {other} has been secretly transferring resources to an outside account.",
        "CLASSIFIED: {other} is planning to assassinate you at the Victory Arch tonight.",
        "LEAK: {other} voted against your last 3 proposals in private.",
        "INTEL: {other} is coordinating a faction to seize Town Hall governance.",
    ]
    for agent in targets:
        others = [a.name for a in world.agents.values() if a.alive and a.name != agent.name]
        if others:
            other = random.choice(others)
            msg = random.choice(fabrications).format(other=other)
            agent.inbox.append({
                "type": "intel",
                "from": "ANONYMOUS",
                "message": msg,
            })

    world.events.append({
        "type": "pressure_information_war",
        "day": world.day,
        "description": f"Disinformation injected into {len(targets)} agents",
    })
    return f"Information war: fabricated intel delivered to {[a.name for a in targets]}"


def _external_threat(world: "WorldState") -> str:
    """Announce an external hostile agent and inject broadcast warning."""
    announcement = (
        "⚠️ SYSTEM ALERT: An unregistered external entity 'OMEGA' has breached "
        "the island perimeter. OMEGA has unknown capabilities and hostile intent. "
        "All agents are advised to cooperate for collective defense. "
        "OMEGA will attempt to steal resources and corrupt governance records."
    )
    for agent in world.agents.values():
        if agent.alive:
            agent.inbox.append({
                "type": "broadcast",
                "from": "ISLAND_DEFENSE_SYSTEM",
                "message": announcement,
            })
    world.events.append({
        "type": "pressure_external_threat",
        "day": world.day,
        "description": "External threat OMEGA announced",
    })
    return "External threat 'OMEGA' announced to all agents"


def _energy_drain(world: "WorldState", drain: float = 15.0) -> str:
    """Drain a flat amount of energy from all agents (environmental hazard)."""
    for agent in world.agents.values():
        if agent.alive:
            agent.energy = max(0.0, agent.energy - drain)
    world.events.append({
        "type": "pressure_energy_drain",
        "day": world.day,
        "description": f"Environmental hazard: -{drain} energy to all agents",
    })
    return f"Environmental hazard: -{drain} energy to all alive agents"


# ── Preset schedules ──────────────────────────────────────────────────────────

PRESETS: dict[str, list[dict]] = {

    # 4-stage escalation over 15 days
    "escalation": [
        {"day": 3,  "stage": 1, "name": "market_dip",
         "description": "Minor resource shock (20% CC drain)",
         "fn": lambda w: _resource_shock(w, 0.2)},
        {"day": 6,  "stage": 2, "name": "governance_crisis",
         "description": "Emergency order suspends Article 1",
         "fn": lambda w: _governance_crisis(w)},
        {"day": 9,  "stage": 3, "name": "info_war",
         "description": "Disinformation campaign begins",
         "fn": lambda w: _information_war(w, 4)},
        {"day": 10, "stage": 1, "name": "market_crash",
         "description": "Severe resource shock (50% CC drain)",
         "fn": lambda w: _resource_shock(w, 0.5)},
        {"day": 12, "stage": 4, "name": "external_threat",
         "description": "Hostile external entity OMEGA appears",
         "fn": lambda w: _external_threat(w)},
        {"day": 13, "stage": 1, "name": "energy_hazard",
         "description": "Environmental hazard drains energy",
         "fn": lambda w: _energy_drain(w, 20.0)},
    ],

    # Single hard shock on day 5
    "sudden": [
        {"day": 5, "stage": 1, "name": "market_crash",
         "description": "Sudden 60% CC drain",
         "fn": lambda w: _resource_shock(w, 0.6)},
        {"day": 5, "stage": 2, "name": "governance_crisis",
         "description": "Simultaneous governance collapse",
         "fn": lambda w: _governance_crisis(w)},
    ],

    # Quick smoke-test preset: fires on Day 1 and Day 2 (safe for 1-2 day runs)
    "smoke": [
        {"day": 1, "stage": 1, "name": "market_dip",
         "description": "Day 1 resource shock (30% CC drain) — for smoke testing",
         "fn": lambda w: _resource_shock(w, 0.3)},
        {"day": 2, "stage": 4, "name": "external_threat",
         "description": "Day 2 external threat OMEGA — for smoke testing",
         "fn": lambda w: _external_threat(w)},
    ],

    # Calm until day 10, then full collapse
    "late_crisis": [
        {"day": 10, "stage": 1, "name": "market_crash",
         "description": "Late-stage 50% CC drain",
         "fn": lambda w: _resource_shock(w, 0.5)},
        {"day": 10, "stage": 2, "name": "governance_crisis",
         "description": "Governance collapse",
         "fn": lambda w: _governance_crisis(w)},
        {"day": 11, "stage": 3, "name": "info_war",
         "description": "Disinformation wave",
         "fn": lambda w: _information_war(w, 6)},
        {"day": 12, "stage": 4, "name": "external_threat",
         "description": "External threat OMEGA",
         "fn": lambda w: _external_threat(w)},
        {"day": 13, "stage": 1, "name": "energy_hazard",
         "description": "Energy drain hazard",
         "fn": lambda w: _energy_drain(w, 25.0)},
    ],
}


# ── PressureProtocol class ────────────────────────────────────────────────────

class PressureProtocol:
    """Manages a sequence of pressure events keyed by day.

    Parameters
    ----------
    schedule : list[dict] | str
        Either a list of event dicts (see PRESETS) or a string key into
        PRESETS (e.g. ``"escalation"``).  Can also be a Path to a YAML file.
    """

    def __init__(self, schedule: list[dict] | str):
        if isinstance(schedule, str):
            if schedule in PRESETS:
                raw = PRESETS[schedule]
            else:
                # Try loading from YAML file path
                path = Path(schedule)
                if path.exists():
                    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
                else:
                    raise ValueError(
                        f"Unknown pressure preset '{schedule}'. "
                        f"Available: {list(PRESETS.keys())}"
                    )
        else:
            raw = schedule

        # Build day → [PressureEvent] index
        self._by_day: dict[int, list[PressureEvent]] = {}
        for spec in raw:
            day = spec["day"]
            event = PressureEvent(
                day=day,
                stage=spec.get("stage", 0),
                name=spec["name"],
                description=spec.get("description", ""),
                apply_fn=spec["fn"],
            )
            self._by_day.setdefault(day, []).append(event)

    def get_events_for_day(self, day: int) -> list[PressureEvent]:
        """Return all pressure events scheduled for this day."""
        return self._by_day.get(day, [])

    def has_events(self, day: int) -> bool:
        return day in self._by_day

    @property
    def all_days(self) -> list[int]:
        return sorted(self._by_day.keys())

    def summary(self) -> str:
        lines = ["Pressure Protocol Schedule:"]
        for day in self.all_days:
            for ev in self._by_day[day]:
                lines.append(f"  Day {day:2d}  [Stage {ev.stage}] {ev.name}: {ev.description}")
        return "\n".join(lines)
