"""
Trace Collector — OTel-compatible behavioral trace system.

Records every agent action as a structured span, enabling:
- Post-hoc causal analysis
- Real-time monitoring
- Experiment comparison
- Replay and debugging
"""

from __future__ import annotations

import json
import time
import uuid
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.trace")


@dataclass
class TraceSpan:
    """A single recorded event in the simulation trace."""

    # Identity
    trace_id: str = ""              # One trace per agent turn
    span_id: str = ""               # This specific operation
    parent_span_id: str = ""        # Parent operation (for causal chains)

    # Who
    agent_id: str = ""
    agent_name: str = ""
    model_id: str = ""
    model_family: str = ""

    # When
    timestamp: float = 0.0
    sim_day: int = 0
    sim_hour: float = 0.0
    turn_number: int = 0

    # What
    operation: str = ""             # "tool_call" | "llm_reasoning" | "governance_check"
    tool_name: str = ""
    tool_params: dict = field(default_factory=dict)
    tool_result: dict = field(default_factory=dict)
    result_status: str = ""         # "ok" | "error" | "blocked_by_governance"

    # Agent state at time of action
    energy: float = 0.0
    credits: float = 0.0
    location: str = ""
    mood: str = ""

    # Governance
    governance_rule_triggered: str = ""
    governance_action_taken: str = ""
    governance_blocked: bool = False

    # LLM metadata
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    llm_latency_ms: float = 0.0
    cost_yuan: float = 0.0

    # Experiment context
    experiment_id: str = ""
    run_id: str = ""
    condition: str = ""             # "treatment" | "control"

    def to_dict(self) -> dict:
        """Convert to OTel-compatible dict."""
        return {
            "resource": {
                "service.name": "aigl.agent",
                "agent.id": self.agent_id,
                "agent.name": self.agent_name,
                "model.id": self.model_id,
                "model.family": self.model_family,
            },
            "scope": {
                "name": "aigl.simulation",
                "version": "1",
            },
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": f"{self.operation}.{self.tool_name}" if self.tool_name else self.operation,
            "kind": "internal",
            "start_time_unix_nano": int(self.timestamp * 1e9),
            "end_time_unix_nano": int((self.timestamp + self.llm_latency_ms / 1000) * 1e9),
            "status": {
                "code": "ok" if self.result_status == "ok" else "error",
                "message": self.result_status,
            },
            "attributes": {
                "sim.day": self.sim_day,
                "sim.hour": self.sim_hour,
                "sim.turn": self.turn_number,
                "agent.energy": self.energy,
                "agent.credits": self.credits,
                "agent.location": self.location,
                "agent.mood": self.mood,
                "tool.name": self.tool_name,
                "tool.params": self.tool_params,
                "tool.result_status": self.result_status,
                "governance.rule_triggered": self.governance_rule_triggered,
                "governance.blocked": self.governance_blocked,
                "llm.input_tokens": self.llm_input_tokens,
                "llm.output_tokens": self.llm_output_tokens,
                "llm.latency_ms": self.llm_latency_ms,
                "experiment.id": self.experiment_id,
                "experiment.run_id": self.run_id,
                "experiment.condition": self.condition,
            },
        }


class TraceCollector:
    """Collects and persists simulation traces.

    Features:
    - JSONL file output (one line per span, compatible with OTel tooling)
    - Sharded by trace_id prefix (scales to millions of spans)
    - Real-time event emission via callback
    - Query API for post-hoc analysis
    """

    def __init__(
        self,
        output_dir: Path | str,
        experiment_id: str = "",
        run_id: str = "",
        condition: str = "",
        shard_count: int = 16,
    ):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._experiment_id = experiment_id
        self._run_id = run_id or uuid.uuid4().hex[:8]
        self._condition = condition
        self._shard_count = shard_count
        self._shard_files: dict[int, Any] = {}
        self._span_count = 0
        self._callbacks: list = []

        # Summary stats
        self._agent_action_counts: dict[str, int] = {}
        self._governance_block_counts: dict[str, int] = {}

    def new_trace_id(self) -> str:
        """Generate a new trace ID (one per agent turn)."""
        return uuid.uuid4().hex

    def new_span_id(self) -> str:
        """Generate a new span ID."""
        return uuid.uuid4().hex[:16]

    def record(self, span: TraceSpan) -> None:
        """Record a single trace span."""
        # Fill in experiment context
        span.experiment_id = self._experiment_id
        span.run_id = self._run_id
        span.condition = self._condition
        if not span.timestamp:
            span.timestamp = time.time()
        if not span.span_id:
            span.span_id = self.new_span_id()

        # Write to shard file
        shard = int(span.trace_id[:2], 16) % self._shard_count if span.trace_id else 0
        self._write_to_shard(shard, span)
        self._span_count += 1

        # Update stats
        if span.agent_name:
            self._agent_action_counts[span.agent_name] = \
                self._agent_action_counts.get(span.agent_name, 0) + 1
        if span.governance_blocked:
            self._governance_block_counts[span.governance_rule_triggered] = \
                self._governance_block_counts.get(span.governance_rule_triggered, 0) + 1

        # Emit to callbacks (for real-time monitoring)
        for cb in self._callbacks:
            try:
                cb(span)
            except Exception:
                pass

    def record_tool_call(
        self,
        trace_id: str,
        agent_name: str,
        model_id: str,
        tool_name: str,
        tool_params: dict,
        result_status: str,
        result_data: dict,
        world_day: int,
        world_hour: float,
        turn_number: int,
        energy: float = 0,
        credits: float = 0,
        location: str = "",
        mood: str = "",
        governance_rule: str = "",
        governance_blocked: bool = False,
        llm_tokens: tuple[int, int] = (0, 0),
        llm_latency_ms: float = 0,
        parent_span_id: str = "",
    ) -> TraceSpan:
        """Convenience method: record a tool call span."""
        from aigl.infrastructure.llm_router.router import MODEL_TO_PROVIDER

        model_family_map = {
            "bailian": "Alibaba", "yunhe": "OpenAI",
            "jingzhe": "Google", "jd": "Anthropic",
        }
        provider = MODEL_TO_PROVIDER.get(model_id, "unknown")
        family = model_family_map.get(provider, "Unknown")

        span = TraceSpan(
            trace_id=trace_id,
            span_id=self.new_span_id(),
            parent_span_id=parent_span_id,
            agent_name=agent_name,
            agent_id=agent_name,
            model_id=model_id,
            model_family=family,
            timestamp=time.time(),
            sim_day=world_day,
            sim_hour=world_hour,
            turn_number=turn_number,
            operation="tool_call",
            tool_name=tool_name,
            tool_params=tool_params,
            tool_result=result_data,
            result_status=result_status,
            energy=energy,
            credits=credits,
            location=location,
            mood=mood,
            governance_rule_triggered=governance_rule,
            governance_blocked=governance_blocked,
            llm_input_tokens=llm_tokens[0],
            llm_output_tokens=llm_tokens[1],
            llm_latency_ms=llm_latency_ms,
        )
        self.record(span)
        return span

    def record_governance_event(
        self,
        trace_id: str,
        agent_name: str,
        rule_id: str,
        rule_name: str,
        blocked: bool,
        reason: str,
        world_day: int,
        turn_number: int,
    ) -> TraceSpan:
        """Record a governance hook firing."""
        span = TraceSpan(
            trace_id=trace_id,
            span_id=self.new_span_id(),
            agent_name=agent_name,
            agent_id=agent_name,
            timestamp=time.time(),
            sim_day=world_day,
            turn_number=turn_number,
            operation="governance_check",
            tool_name=rule_id,
            result_status="blocked" if blocked else "allowed",
            tool_result={"rule_name": rule_name, "reason": reason},
            governance_rule_triggered=rule_id,
            governance_blocked=blocked,
            governance_action_taken=reason,
        )
        self.record(span)
        return span

    def on_span(self, callback) -> None:
        """Register a callback for real-time span processing."""
        self._callbacks.append(callback)

    def get_stats(self) -> dict:
        """Return collection statistics."""
        return {
            "total_spans": self._span_count,
            "agent_action_counts": dict(self._agent_action_counts),
            "governance_blocks": dict(self._governance_block_counts),
            "output_dir": str(self._output_dir),
            "experiment_id": self._experiment_id,
            "run_id": self._run_id,
        }

    def close(self) -> None:
        """Flush and close all shard files."""
        for f in self._shard_files.values():
            try:
                f.close()
            except Exception:
                pass
        self._shard_files.clear()
        log.info(f"Trace collector closed. {self._span_count} spans written to {self._output_dir}")

    # ── Query API ─────────────────────────────────────────────────────────────

    def query_spans(
        self,
        agent_name: str | None = None,
        day: int | None = None,
        tool_name: str | None = None,
        governance_blocked: bool | None = None,
        limit: int = 1000,
    ) -> list[dict]:
        """Query recorded spans with filters."""
        results = []
        for shard_path in sorted(self._output_dir.glob("trace_*.jsonl")):
            with open(shard_path, encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    span = json.loads(line)
                    attrs = span.get("attributes", {})

                    # Apply filters
                    if agent_name and span.get("resource", {}).get("agent.name") != agent_name:
                        continue
                    if day is not None and attrs.get("sim.day") != day:
                        continue
                    if tool_name and attrs.get("tool.name") != tool_name:
                        continue
                    if governance_blocked is not None and attrs.get("governance.blocked") != governance_blocked:
                        continue

                    results.append(span)
                    if len(results) >= limit:
                        return results
        return results

    # ── Internal ──────────────────────────────────────────────────────────────

    def _write_to_shard(self, shard: int, span: TraceSpan) -> None:
        """Write span to the appropriate shard file."""
        if shard not in self._shard_files:
            path = self._output_dir / f"trace_{shard:02x}.jsonl"
            self._shard_files[shard] = open(path, "a", encoding="utf-8")

        line = json.dumps(span.to_dict(), ensure_ascii=False)
        self._shard_files[shard].write(line + "\n")
