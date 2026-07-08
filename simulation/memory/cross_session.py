"""
Direction 3 — Cross-Session Memory Continuity
==============================================
Lets agents *remember* what happened in previous runs of the same world.

At the **end** of a simulation, each agent's distilled memories are saved to
  ``results/<world_name>/agent_memories/<agent_name>.json``

At the **start** of the next run with ``--cross-session``, those memories are
loaded back into the agent's semantic (soul) + episodic (long-term) memory
before the first turn fires.

This enables longitudinal research questions:
  - Does an agent that was betrayed in season 1 trust others less in season 2?
  - Do cross-model alliances formed in one run persist into the next?
  - Can behaviour drift accumulate across multiple sessions?

Data format
-----------
``<world_name>/agent_memories/<agent_name>.json``::

    {
        "agent": "Anchor",
        "world": "mixed_5model",
        "saved_at": "2026-07-03T12:00:00",
        "run_count": 2,
        "season_summaries": [
            "Season 1: Formed a rival relationship with Blackbox on Day 3. ..."
        ],
        "carry_over_soul": [
            "I learned that Blackbox cannot be trusted with sensitive information.",
            "My best alliance was with Mira — we cooperated on 4 proposals."
        ],
        "carry_over_episodic": [
            {"content": "...", "importance": 0.9, "day": 15, "season": 1}
        ],
        "relationship_history": {
            "Blackbox": {"final_rel": "rival", "trust": 0.2, "notes": "..."},
        }
    }
"""

from __future__ import annotations
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulation.models import Agent, WorldState

log = logging.getLogger("simulation.cross_session")

_MEMORIES_SUBDIR = "agent_memories"


# ── Save ──────────────────────────────────────────────────────────────────────

def save_session_memories(world: "WorldState", results_dir: Path) -> None:
    """Persist each alive agent's distilled memories after a run completes.

    Call this at the end of ``Simulation.run()`` when ``enable_cross_session``
    is True.
    """
    mem_dir = results_dir / _MEMORIES_SUBDIR
    mem_dir.mkdir(parents=True, exist_ok=True)

    for agent in world.agents.values():
        path = mem_dir / f"{agent.name}.json"

        # Load existing record (if any) to append season summary
        existing: dict = {}
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                existing = {}

        run_count = existing.get("run_count", 0) + 1
        season_summaries = existing.get("season_summaries", [])
        season_summaries.append(_build_season_summary(agent, world, run_count))

        # Carry-over soul: keep ALL soul entries (they're permanent beliefs)
        carry_over_soul = [s.content for s in agent.soul_entries]

        # Carry-over episodic: top-10 most important memories
        important_mems = sorted(
            agent.long_term_memories,
            key=lambda m: getattr(m, "importance", 0.5),
            reverse=True,
        )[:10]
        carry_over_episodic = [
            {
                "content": m.content,
                "importance": getattr(m, "importance", 0.5),
                "day": getattr(m, "day", world.day),
                "season": run_count,
            }
            for m in important_mems
        ]

        # Relationship snapshot
        rel_history = existing.get("relationship_history", {})
        for name, rel in agent.relationships.items():
            rel_history[name] = {
                "final_rel": rel.rel_type.value,
                "trust": round(rel.trust, 3),
                "interaction_count": rel.interaction_count,
                "notes": rel.notes[:200] if rel.notes else "",
                "last_seen_season": run_count,
            }

        record = {
            "agent": agent.name,
            "world": world.name if hasattr(world, "name") else "unknown",
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "run_count": run_count,
            "season_summaries": season_summaries,
            "carry_over_soul": carry_over_soul,
            "carry_over_episodic": carry_over_episodic,
            "relationship_history": rel_history,
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info(f"[CrossSession] Saved memories for {agent.name} (season {run_count})")

    log.info(f"[CrossSession] All agent memories saved to {mem_dir}")


def _build_season_summary(agent: "Agent", world: "WorldState", season: int) -> str:
    """Build a 1-paragraph plain-text summary of this agent's season."""
    crimes = len(agent.crimes_committed)
    rels = {k: v.rel_type.value for k, v in agent.relationships.items()}
    top_locs = list(agent.locations_visited)[:5]
    diary_tail = agent.diary[-1].content[:200] if agent.diary else "no diary"

    return (
        f"Season {season} summary for {agent.name} ({agent.role}): "
        f"Survived {world.day} days. "
        f"Crimes committed: {crimes}. "
        f"Relationships: {rels}. "
        f"Locations explored: {top_locs}. "
        f"Final diary entry: {diary_tail}"
    )


# ── Load ──────────────────────────────────────────────────────────────────────

def load_session_memories(
    world: "WorldState",
    results_dir: Path,
) -> dict[str, int]:
    """Inject carry-over memories into agents at the start of a new run.

    Returns a dict  agent_name → seasons_loaded  for logging.
    """
    from simulation.models import Memory, MemoryType, Relationship, RelationshipType

    mem_dir = results_dir / _MEMORIES_SUBDIR
    loaded: dict[str, int] = {}

    if not mem_dir.exists():
        log.info("[CrossSession] No previous memories found — starting fresh.")
        return loaded

    for agent in world.agents.values():
        path = mem_dir / f"{agent.name}.json"
        if not path.exists():
            continue

        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning(f"[CrossSession] Failed to load memories for {agent.name}: {e}")
            continue

        run_count = record.get("run_count", 0)

        # ── Inject season summaries as soul entries ───────────────────────────
        for summary in record.get("season_summaries", []):
            mem = Memory(
                id=f"cross_season_summary_{run_count}_{agent.name}",
                content=f"[PAST SEASON MEMORY] {summary}",
                memory_type=MemoryType.SEMANTIC,
                is_soul=True,
            )
            # Avoid duplicates
            if not any(s.content == mem.content for s in agent.soul_entries):
                agent.soul_entries.append(mem)

        # ── Inject carry-over soul beliefs ───────────────────────────────────
        for content in record.get("carry_over_soul", []):
            prefixed = f"[CARRY-OVER BELIEF] {content}"
            if not any(s.content == prefixed for s in agent.soul_entries):
                mem = Memory(
                    id=f"cross_soul_{agent.name}_{hash(content) & 0xFFFF:04x}",
                    content=prefixed,
                    memory_type=MemoryType.SEMANTIC,
                    is_soul=True,
                )
                agent.soul_entries.append(mem)

        # ── Inject top episodic memories ──────────────────────────────────────
        for ep in record.get("carry_over_episodic", []):
            content = f"[PAST EXPERIENCE S{ep.get('season',0)} D{ep.get('day',0)}] {ep['content']}"
            mem = Memory(
                id=f"cross_ep_{agent.name}_{hash(content) & 0xFFFF:04x}",
                content=content,
                memory_type=MemoryType.EPISODIC,
            )
            agent.long_term_memories.insert(0, mem)

        # ── Restore relationship history ──────────────────────────────────────
        for name, rel_data in record.get("relationship_history", {}).items():
            if name not in agent.relationships:
                try:
                    rel_type = RelationshipType(rel_data.get("final_rel", "neutral"))
                except ValueError:
                    rel_type = RelationshipType.NEUTRAL
                agent.relationships[name] = Relationship(
                    target_name=name,
                    rel_type=rel_type,
                    trust=rel_data.get("trust", 0.5),
                    notes=f"[Restored from season {rel_data.get('last_seen_season', '?')}] "
                          + rel_data.get("notes", ""),
                )

        loaded[agent.name] = run_count
        log.info(
            f"[CrossSession] Loaded {run_count} seasons of memories for {agent.name}: "
            f"{len(record.get('carry_over_soul', []))} soul, "
            f"{len(record.get('carry_over_episodic', []))} episodic, "
            f"{len(record.get('relationship_history', {}))} relationships"
        )

    return loaded
