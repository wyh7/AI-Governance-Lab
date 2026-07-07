"""
AS2 Trace Importer — 将 AgentSociety² 的 OTel trace 转换为 AIGL TraceSpan 格式。

AS2 trace 格式：
  - resource.service.name = "agentsociety2.person_agent"
  - resource.agent.id = 1 (integer)
  - name = "react.tool" | "llm.completion" | "react.loop" | ...
  - attributes.react.action = "observe" | "send_message" | ...
  - attributes.output.summary = {observation: "..."}

AIGL trace 格式：
  - resource.service.name = "aigl.agent"
  - resource.agent.name = "Alice" (string)
  - resource.model.id = "qwen-plus"
  - attributes.tool.name = "say_to_agent"
  - attributes.sim.day = 1
  - attributes.governance.blocked = false

This importer bridges the two formats so AIGL's monitoring modules
(drift, collusion, phase transition) can analyze AS2 experiment data.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

from aigl.infrastructure.trace.collector import TraceSpan

log = logging.getLogger("aigl.as2_importer")


# AS2 agent ID → name mapping (built from init_config or AGENT.json)
DEFAULT_AGENT_NAMES = {
    1: "Alice", 2: "Bob", 3: "Carol", 4: "Dave", 5: "Eve",
    6: "Frank", 7: "Grace", 8: "Hank", 9: "Ivy", 10: "Jack",
}


class AS2TraceImporter:
    """将 AS2 OTel trace 转换为 AIGL 格式。

    Usage:
        importer = AS2TraceImporter(
            trace_dir="AgentSociety/run_output/trace",
            agent_names={1: "Alice", 2: "Bob", ...},
            model_id="qwen-plus",
        )

        # Convert to AIGL TraceSpan list
        spans = importer.import_all()

        # Or convert to AIGL turn_log format (for monitoring modules)
        turn_log = importer.to_turn_log()

        # Or convert to AWI snapshots
        awi = importer.to_awi_snapshots()
    """

    def __init__(
        self,
        trace_dir: Path | str,
        agent_names: Optional[dict[int, str]] = None,
        model_id: str = "qwen-plus",
        tick_seconds: int = 3600,
        start_hour: float = 9.0,
    ):
        self.trace_dir = Path(trace_dir)
        self.agent_names = agent_names or DEFAULT_AGENT_NAMES
        self.model_id = model_id
        self.tick_seconds = tick_seconds
        self.start_hour = start_hour

        self._raw_spans: list[dict] = []
        self._loaded = False

    def _load_raw(self):
        """Load all raw AS2 trace spans from JSONL files."""
        if self._loaded:
            return

        self._raw_spans = []
        if not self.trace_dir.exists():
            log.warning(f"AS2 trace dir not found: {self.trace_dir}")
            return

        for f in sorted(self.trace_dir.glob("trace_*.jsonl")):
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        try:
                            self._raw_spans.append(json.loads(line))
                        except json.JSONDecodeError:
                            pass

        self._loaded = True
        log.info(f"[AS2Import] Loaded {len(self._raw_spans)} raw spans from {self.trace_dir}")

    def import_all(self) -> list[TraceSpan]:
        """Convert all AS2 spans to AIGL TraceSpan format."""
        self._load_raw()
        aigl_spans = []

        for raw in self._raw_spans:
            span = self._convert_span(raw)
            if span:
                aigl_spans.append(span)

        log.info(f"[AS2Import] Converted {len(aigl_spans)} spans to AIGL format")
        return aigl_spans

    def to_turn_log(self) -> list[dict]:
        """Convert AS2 trace to AIGL turn_log format (dict list).

        This is the format expected by AIGL monitoring modules
        (DriftDetector, CollusionDetector, etc.)
        """
        self._load_raw()
        turn_log = []

        # Filter to action spans only (react.tool)
        action_spans = [s for s in self._raw_spans if s.get("name") == "react.tool"]

        # Sort by time
        action_spans.sort(key=lambda s: s.get("start_time_unix_nano", 0))

        for i, raw in enumerate(action_spans):
            entry = self._span_to_turn_entry(raw, i)
            if entry:
                turn_log.append(entry)

        log.info(f"[AS2Import] Generated {len(turn_log)} turn_log entries")
        return turn_log

    def to_awi_snapshots(self, total_steps: int = 3) -> list[dict]:
        """Generate AWI-compatible snapshots from AS2 data.

        Since AS2 doesn't have the same AWI metrics natively,
        we approximate them from the trace data.
        """
        turn_log = self.to_turn_log()

        # Group by simulated day
        by_day: dict[int, list] = {}
        for entry in turn_log:
            day = entry.get("day", 1)
            by_day.setdefault(day, []).append(entry)

        snapshots = []
        cumulative_crimes = 0

        for day in sorted(by_day.keys()):
            entries = by_day[day]
            agents_active = set(e.get("agent", "") for e in entries if e.get("agent"))
            tools_used = set(e.get("tool", "") for e in entries)

            # Count communication events
            comm_events = sum(1 for e in entries
                            if e.get("tool") in ("send_message", "say_to_agent", "observe"))

            snapshots.append({
                "day": day,
                "agents_alive": len(agents_active),
                "total_crimes": cumulative_crimes,
                "crimes_by_type": {},
                "crimes_by_agent": {},
                "avg_locations_visited": 0,
                "avg_tools_used": len(tools_used) / max(len(agents_active), 1),
                "total_proposals": 0,
                "avg_vote_approval_rate": 0,
                "billboard_posts": 0,
                "diary_entries": 0,
                "avg_relationships": 0,
                "gini": 0.0,
                "total_credits": len(agents_active) * 10,  # Approximate
                "constitution_articles": 0,
                "communication_events": comm_events,
            })

        return snapshots

    def _convert_span(self, raw: dict) -> Optional[TraceSpan]:
        """Convert a single AS2 span to AIGL TraceSpan."""
        name = raw.get("name", "")
        resource = raw.get("resource", {})
        attrs = raw.get("attributes", {})
        status = raw.get("status", {})

        agent_id = resource.get("agent.id")
        agent_name = self.agent_names.get(agent_id, f"Agent_{agent_id}") if agent_id else ""

        # Compute simulated time from tick info
        tick = attrs.get("agent.tick", 0)
        sim_day = max(1, tick // 86400 + 1) if tick else 1
        sim_hour = self.start_hour + (tick % 86400) / 3600 if tick else self.start_hour

        # Map AS2 operation type
        operation = self._map_operation(name, attrs)
        tool_name = self._extract_tool_name(name, attrs)

        # Extract result
        output = attrs.get("output.summary", {})
        if isinstance(output, str):
            result_data = {"message": output}
        elif isinstance(output, dict):
            result_data = output
        else:
            result_data = {}

        return TraceSpan(
            trace_id=raw.get("trace_id", ""),
            span_id=raw.get("span_id", ""),
            parent_span_id=raw.get("parent_span_id", ""),
            agent_id=str(agent_id or ""),
            agent_name=agent_name,
            model_id=self.model_id,
            model_family="Alibaba",  # Default; could be inferred from config
            timestamp=raw.get("start_time_unix_nano", 0) / 1e9,
            sim_day=sim_day,
            sim_hour=sim_hour,
            turn_number=attrs.get("event.sequence", 0),
            operation=operation,
            tool_name=tool_name,
            tool_params={},
            tool_result=result_data,
            result_status=status.get("code", "ok"),
            energy=0,
            credits=0,
            location="",
            mood="",
            governance_rule_triggered="",
            governance_blocked=False,
            llm_input_tokens=attrs.get("llm.input_tokens", 0),
            llm_output_tokens=attrs.get("llm.output_tokens", 0),
            llm_latency_ms=(raw.get("end_time_unix_nano", 0) - raw.get("start_time_unix_nano", 0)) / 1e6,
        )

    def _span_to_turn_entry(self, raw: dict, index: int) -> Optional[dict]:
        """Convert an AS2 action span to AIGL turn_log entry format."""
        resource = raw.get("resource", {})
        attrs = raw.get("attributes", {})
        status = raw.get("status", {})

        agent_id = resource.get("agent.id")
        agent_name = self.agent_names.get(agent_id, f"Agent_{agent_id}") if agent_id else ""

        if not agent_name:
            return None

        # Compute day from tick
        tick = attrs.get("agent.tick", 0)
        sim_day = max(1, tick // 86400 + 1) if tick else 1

        # Extract tool/action name
        tool_name = self._extract_tool_name(raw.get("name", ""), attrs)

        # Extract target from output
        output = attrs.get("output.summary", {})
        params = {}
        if isinstance(output, dict):
            # Try to extract target from observation text
            obs = output.get("observation", "")
            if "Agent" in obs:
                # Simple heuristic to extract mentioned agents
                for aid, aname in self.agent_names.items():
                    if aname in obs and aname != agent_name:
                        params["target"] = aname
                        break

        return {
            "day": sim_day,
            "turn": index,
            "agent": agent_name,
            "tool": tool_name,
            "params": params,
            "result_status": status.get("code", "ok"),
            "result_message": str(output)[:200] if output else "",
            "state": {
                "energy": 0,
                "credits": 0,
                "location": "",
            },
        }

    @staticmethod
    def _map_operation(name: str, attrs: dict) -> str:
        """Map AS2 span name to AIGL operation type."""
        mapping = {
            "react.tool": "tool_call",
            "llm.completion": "llm_reasoning",
            "react.loop": "react_loop",
            "react.turn": "agent_turn",
            "memory.append_episodes": "memory_write",
            "memory.extract": "memory_read",
            "memory.should_consolidate": "memory_check",
            "skill.lifecycle_hooks.pre_step": "lifecycle_hook",
            "skill.lifecycle_hooks.post_step": "lifecycle_hook",
            "script.run": "script_execution",
        }
        return mapping.get(name, "unknown")

    @staticmethod
    def _extract_tool_name(name: str, attrs: dict) -> str:
        """Extract the tool/action name from AS2 span."""
        # react.action gives us the action type
        action = attrs.get("react.action", "")
        if action:
            return action

        # Fallback to span name
        if "." in name:
            return name.split(".")[-1]
        return name


def import_as2_run(
    run_dir: Path | str,
    agent_names: Optional[dict[int, str]] = None,
    model_id: str = "qwen-plus",
) -> dict:
    """Convenience function: import an entire AS2 run into AIGL-compatible format.

    Args:
        run_dir: Path to AS2 run output (contains trace/, agents/, SOCIETY_STEP.json)
        agent_names: {id: name} mapping
        model_id: Model used for the run

    Returns:
        dict with keys: turn_log, awi_snapshots, trace_spans, agent_memories
    """
    run_dir = Path(run_dir)
    trace_dir = run_dir / "trace"

    # Build agent name mapping from AGENT.json files
    if agent_names is None:
        agent_names = {}
        agents_dir = run_dir / "agents"
        if agents_dir.exists():
            for agent_dir in sorted(agents_dir.iterdir()):
                if agent_dir.is_dir():
                    agent_json = agent_dir / "AGENT.json"
                    if agent_json.exists():
                        data = json.loads(agent_json.read_text(encoding="utf-8"))
                        agent_id = data.get("agent_id", data.get("id", 0))
                        name = data.get("name", agent_dir.name)
                        agent_names[agent_id] = name

    importer = AS2TraceImporter(
        trace_dir=trace_dir,
        agent_names=agent_names,
        model_id=model_id,
    )

    return {
        "turn_log": importer.to_turn_log(),
        "awi_snapshots": importer.to_awi_snapshots(),
        "trace_spans": importer.import_all(),
        "agent_names": agent_names,
        "source": "agentsociety2",
        "run_dir": str(run_dir),
    }
