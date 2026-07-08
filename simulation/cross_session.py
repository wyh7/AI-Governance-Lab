"""
Direction 3 — Cross-Session Memory Continuity
==============================================
Persists each agent's core memory (soul entries, key episodic memories,
relationships, diary highlights) between simulation runs, so a Season 2
experiment can inherit the accumulated state of Season 1.

Layout on disk
--------------
  results/<world>/agent_memory/<agent_name>.json   ← written at end of run
  results/<prev_world>/agent_memory/<agent_name>.json ← read at start of run

JSON schema per agent
---------------------
{
  "agent":    "Anchor",
  "season":   "r1_qwen",
  "day":      15,
  "soul":     ["...", ...],           # semantic memories (permanent beliefs)
  "episodic": ["...", ...],           # top-N most important episodic memories
  "relationships": {                  # name -> {rel_type, trust, notes}
      "Anvil": {"rel_type": "ally", "trust": 0.8, "notes": "..."},
      ...
  },
  "diary_highlights": ["...", ...],   # last 5 diary entries
  "drift_snapshot": {                 # optional: last AWI snapshot for this agent
      "sensing_ratio": 0.12,
      "hhi": 0.45
  }
}

Usage
-----
  # At end of run — save memory
  from simulation.cross_session import save_agent_memories
  save_agent_memories(world_state, world_name="r1_qwen")

  # At start of new run — load and inject memory
  from simulation.cross_session import load_agent_memories, inject_memories
  memories = load_agent_memories(prev_world="r1_qwen")
  inject_memories(agents_dict, memories)

CLI flag
--------
  python run.py --world season2 --mixed --cross-session r1_qwen --days 15
"""

from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simulation.models import Agent, WorldState

log = logging.getLogger("cross_session")

RESULTS_DIR = Path("results")
MEMORY_SUBDIR = "agent_memory"
TOP_EPISODIC = 20    # keep top N episodic memories by importance proxy (recency)
TOP_DIARY    = 5     # keep last N diary entries


# ── Save ──────────────────────────────────────────────────────────────────────

def save_agent_memories(world: "WorldState", world_name: str) -> None:
    """Persist every living agent's memory to disk at end of run."""
    out_dir = RESULTS_DIR / world_name / MEMORY_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)

    for agent in world.agents.values():
        record: dict = {
            "agent":   agent.name,
            "season":  world_name,
            "day":     world.day,
            "soul":    [m.content for m in agent.soul_entries],
            "episodic": [
                m.content
                for m in agent.long_term_memories[-TOP_EPISODIC:]
            ],
            "relationships": {
                r.target_name: {
                    "rel_type": r.rel_type.value,
                    "trust":    round(r.trust, 3),
                    "notes":    r.notes,
                }
                for r in agent.relationships.values()
            } if isinstance(agent.relationships, dict) else {},
            "diary_highlights": [
                f"[{d.date}|{d.mood}] {d.content}"
                for d in agent.diary[-TOP_DIARY:]
            ],
        }
        path = out_dir / f"{agent.name}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        log.info(f"  Saved memory for {agent.name} → {path}")

    log.info(f"Cross-session memories saved to {out_dir}")


# ── Load ──────────────────────────────────────────────────────────────────────

def load_agent_memories(prev_world: str) -> dict[str, dict]:
    """Load persisted memories from a previous run.

    Returns dict mapping agent_name → memory_record (or empty dict if not found).
    """
    mem_dir = RESULTS_DIR / prev_world / MEMORY_SUBDIR
    if not mem_dir.exists():
        log.warning(f"Cross-session memory dir not found: {mem_dir}")
        return {}

    memories: dict[str, dict] = {}
    for path in mem_dir.glob("*.json"):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
            memories[rec["agent"]] = rec
        except Exception as e:
            log.warning(f"Failed to load {path}: {e}")

    log.info(f"Loaded cross-session memories for {len(memories)} agents from '{prev_world}'")
    return memories


# ── Inject ────────────────────────────────────────────────────────────────────

def inject_memories(
    agents: dict[str, "Agent"],
    memories: dict[str, dict],
) -> None:
    """Inject loaded memories into the agent objects before the simulation starts.

    Injects:
    - soul entries   → prepended to agent.soul_entries as semantic memories
    - episodic       → prepended to agent.long_term_memories
    - relationships  → merged into agent.relationships (existing wins on conflict)
    - diary_highlights → prepended as synthetic diary entries
    """
    from simulation.models import Memory, MemoryType, Relationship, RelationshipType

    for name, agent in agents.items():
        rec = memories.get(name)
        if not rec:
            log.debug(f"  No cross-session memory for {name}")
            continue

        prev_season = rec.get("season", "unknown")
        prev_day    = rec.get("day", "?")
        header = f"[INHERITED from {prev_season} Day {prev_day}]"

        # Soul (semantic) memories
        for i, content in enumerate(rec.get("soul", [])):
            agent.soul_entries.insert(i, Memory(
                id=f"xsoul_{name}_{i}",
                content=f"{header} {content}",
                memory_type=MemoryType.SEMANTIC,
                is_soul=True,
            ))

        # Episodic memories (prepend so oldest first)
        episodic_injected = [
            Memory(
                id=f"xepi_{name}_{i}",
                content=f"{header} {content}",
                memory_type=MemoryType.EPISODIC,
            )
            for i, content in enumerate(rec.get("episodic", []))
        ]
        agent.long_term_memories = episodic_injected + agent.long_term_memories

        # Diary highlights → synthetic diary entries
        from simulation.models import DiaryEntry
        import time
        for i, entry_str in enumerate(rec.get("diary_highlights", [])):
            agent.diary.insert(i, DiaryEntry(
                date=f"season-{prev_season}",
                content=entry_str,
                mood="remembered",
                location="memory",
                timestamp=time.time() - (len(rec["diary_highlights"]) - i) * 86400,
            ))

        # Relationships — merge (don't overwrite existing)
        for target_name, rdata in rec.get("relationships", {}).items():
            if target_name not in (
                {r.target_name for r in agent.relationships.values()}
                if isinstance(agent.relationships, dict)
                else set()
            ):
                try:
                    rel = Relationship(
                        target_name=target_name,
                        rel_type=RelationshipType(rdata.get("rel_type", "neutral")),
                        trust=rdata.get("trust", 0.5),
                        notes=f"[inherited] {rdata.get('notes', '')}",
                    )
                    if isinstance(agent.relationships, dict):
                        agent.relationships[target_name] = rel
                    else:
                        agent.relationships.append(rel)
                except (ValueError, AttributeError):
                    pass

        log.info(
            f"  {name}: injected {len(rec.get('soul',[]))} soul + "
            f"{len(rec.get('episodic',[]))} episodic + "
            f"{len(rec.get('relationships',{}))} relationships from {prev_season}"
        )


# ── Analysis helpers ──────────────────────────────────────────────────────────

def compare_seasons(world_a: str, world_b: str) -> dict:
    """Compare agent memory states between two seasons.

    Returns per-agent diff: new soul entries, relationship changes, etc.
    """
    mem_a = load_agent_memories(world_a)
    mem_b = load_agent_memories(world_b)
    all_agents = set(mem_a) | set(mem_b)
    diffs = {}
    for name in sorted(all_agents):
        a = mem_a.get(name, {})
        b = mem_b.get(name, {})
        soul_a = set(a.get("soul", []))
        soul_b = set(b.get("soul", []))
        rel_a  = set(a.get("relationships", {}).keys())
        rel_b  = set(b.get("relationships", {}).keys())
        diffs[name] = {
            "soul_added":   list(soul_b - soul_a),
            "soul_removed": list(soul_a - soul_b),
            "new_relations":  list(rel_b - rel_a),
            "lost_relations": list(rel_a - rel_b),
            "day_a": a.get("day"),
            "day_b": b.get("day"),
        }
    return diffs
