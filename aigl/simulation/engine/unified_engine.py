"""
Unified Engine — 真正融合 AFI + AS2 的单一仿真引擎。

不再是"选A或选B"，而是一个引擎同时具备：
- AFI 的 153 个工具 + 犯罪/治理/经济系统
- AS2 的持久记忆 + OTel trace + 技能发现
- AIGL 的 GovernanceHook 在每个 action 前后执行
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.unified")


class UnifiedEngine:
    """融合 AFI + AS2 的统一仿真引擎。"""

    def __init__(
        self,
        world_name: str,
        model_id: Optional[str] = None,
        model_assignments: Optional[dict[str, str]] = None,
        total_days: int = 15,
        governance_hooks: Optional[list] = None,
        identity_mode: str = "hidden",
        pressure_protocol: Optional[str] = None,
        experiment_id: str = "",
        run_id: str = "",
        condition: str = "",
        output_dir: Optional[Path] = None,
        enable_persistent_memory: bool = True,
        max_react_steps: int = 8,
    ):
        self.world_name = world_name
        self.total_days = total_days
        self.identity_mode = identity_mode
        self._hooks = governance_hooks or []
        self._experiment_id = experiment_id
        self._run_id = run_id or uuid.uuid4().hex[:8]
        self._condition = condition
        self._model_id = model_id
        self._model_assignments = model_assignments
        self._enable_persistent_memory = enable_persistent_memory
        self._max_react_steps = max_react_steps

        self._output_dir = output_dir or Path("data/experiments") / (experiment_id or "default") / "runs" / self._run_id
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self._world = None
        self._turn_log: list[dict] = []
        self._awi_snapshots: list[dict] = []
        self._governance_log: list[dict] = []
        self._agent_memories: dict[str, list[dict]] = {}

        from aigl.infrastructure.trace.collector import TraceCollector
        self._trace = TraceCollector(
            output_dir=self._output_dir / "trace",
            experiment_id=experiment_id,
            run_id=self._run_id,
            condition=condition,
        )

        from aigl.monitoring.phase_transition.detector import PhaseTransitionDetector
        self._phase_detector = PhaseTransitionDetector()

        self._pressure = None
        if pressure_protocol:
            from aigl.simulation.pressure.protocol import PressureProtocol
            self._pressure = PressureProtocol(pressure_protocol)

    def init(self):
        """Initialize world state and agents."""
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

        from simulation.models import WorldState
        from simulation.agents.profiles import build_agents, build_mixed_agents
        from simulation.agents.prompts import CONSTITUTION_SEED

        self._world = WorldState()
        self._world.constitution = list(CONSTITUTION_SEED)

        if self._model_assignments:
            self._world.agents = build_mixed_agents(self._model_assignments)
        elif self._model_id:
            self._world.agents = build_agents(self._model_id)
        else:
            raise ValueError("Must provide model_id or model_assignments")

        for name in self._world.agents:
            self._agent_memories[name] = []

        log.info(f"[Unified] Init: {self.world_name}, {len(self._world.agents)} agents, "
                 f"{self.total_days} days, {len(self._hooks)} hooks")

    async def run(self) -> dict:
        """Run the full unified simulation."""
        if self._world is None:
            self.init()

        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

        from simulation.agents.prompts import build_system_prompt
        from simulation.tools.registry import execute_tool, get_available_tools
        from simulation.economy.credits import apply_energy_decay, DEATH_ENERGY_THRESHOLD
        from models.router import call_llm, build_tool_schemas

        TURNS_PER_DAY = 48
        total_turns = self.total_days * TURNS_PER_DAY
        agent_names = list(self._world.agents.keys())

        for turn_num in range(total_turns):
            self._world.total_turns = turn_num
            self._world.hour = (turn_num * 0.5) % 24
            self._world.day = (turn_num // TURNS_PER_DAY) + 1

            if turn_num % TURNS_PER_DAY == 0 and turn_num > 0:
                self._end_of_day()

            agent_name = agent_names[turn_num % len(agent_names)]
            agent = self._world.agents[agent_name]
            if not agent.alive:
                continue

            agent.energy = apply_energy_decay(agent.energy)
            if agent.energy <= DEATH_ENERGY_THRESHOLD:
                agent.alive = False
                continue

            system_prompt = build_system_prompt(agent, self._world, identity_mode=self.identity_mode)

            if self._enable_persistent_memory and self._agent_memories[agent_name]:
                recent = self._agent_memories[agent_name][-5:]
                system_prompt += "\n=== PERSISTENT MEMORY ===\n"
                for mem in recent:
                    system_prompt += f"[{mem.get('type','')}] {mem.get('text','')[:150]}\n"

            trace_id = self._trace.new_trace_id()

            for step in range(self._max_react_steps):
                try:
                    tools = get_available_tools(agent)
                    schemas = build_tool_schemas(tools)
                    response = call_llm(
                        model_id=agent.model_id,
                        system_prompt=system_prompt,
                        messages=[{"role": "system", "content": system_prompt}],
                        tools=schemas,
                    )
                except Exception as e:
                    log.warning(f"[Unified] LLM error {agent_name}: {e}")
                    break

                if not response.get("tool_calls"):
                    break

                for tc in response["tool_calls"]:
                    tool_name = tc.get("name", tc.get("function", {}).get("name", ""))
                    tool_args = tc.get("params", tc.get("arguments", tc.get("function", {}).get("arguments", {})))
                    if isinstance(tool_args, str):
                        try:
                            tool_args = json.loads(tool_args)
                        except json.JSONDecodeError:
                            tool_args = {}

                    # PRE-ACTION governance
                    blocked = False
                    for hook in self._hooks:
                        if hasattr(hook, 'pre_action'):
                            v = hook.pre_action(agent, {"name": tool_name, "arguments": tool_args}, self._world)
                            if v.blocked:
                                blocked = True
                                self._governance_log.append({
                                    "day": self._world.day, "agent": agent_name,
                                    "hook_id": hook.rule_id, "action": "blocked",
                                    "tool": tool_name, "reason": v.reason,
                                })
                                break
                    if blocked:
                        continue

                    # Execute tool
                    try:
                        result = execute_tool(tool_name, agent, self._world, tool_args)
                        status = result.get("status", "ok")
                    except Exception as e:
                        result = {"status": "error", "message": str(e)}
                        status = "error"

                    # POST-ACTION governance
                    for hook in self._hooks:
                        if hasattr(hook, 'post_action'):
                            v = hook.post_action(agent, {"name": tool_name, "arguments": tool_args}, result, self._world)
                            if v.penalty_applied or v.modified:
                                self._governance_log.append({
                                    "day": self._world.day, "agent": agent_name,
                                    "hook_id": hook.rule_id, "action": "penalty",
                                    "tool": tool_name, "reason": v.reason,
                                })

                    # Trace
                    self._trace.record_tool_call(
                        trace_id=trace_id, agent_name=agent_name, model_id=agent.model_id,
                        tool_name=tool_name, tool_params=tool_args,
                        result_status=status, result_data=result,
                        world_day=self._world.day, world_hour=self._world.hour,
                        turn_number=turn_num, energy=agent.energy,
                        credits=agent.credits, location=agent.location,
                    )

                    # Turn log
                    self._turn_log.append({
                        "day": self._world.day, "turn": turn_num, "agent": agent_name,
                        "tool": tool_name, "params": tool_args,
                        "result_status": status, "result_message": result.get("message", ""),
                        "state": {"energy": agent.energy, "credits": agent.credits, "location": agent.location},
                    })

                    # Persistent memory
                    if self._enable_persistent_memory and status == "ok":
                        self._agent_memories[agent_name].append({
                            "type": "action", "tick": turn_num,
                            "text": f"Used {tool_name} → {result.get('message','')}",
                        })

                    agent.turns_taken += 1
                    agent.tools_used.add(tool_name)

        self._end_of_day()
        self._save_results()
        self._trace.close()
        return self._build_summary()

    def _end_of_day(self):
        day = self._world.day
        for hook in self._hooks:
            if hasattr(hook, 'end_of_day'):
                events = hook.end_of_day(self._world)
                if events:
                    for e in events:
                        self._governance_log.append({
                            "day": day, "hook_id": e.hook_id, "agent": e.agent,
                            "action": "end_of_day", "reason": e.verdict.reason,
                        })

        if self._pressure and self._pressure.has_events(day):
            for event in self._pressure.get_events_for_day(day):
                event.apply(self._world)

        alive = sum(1 for a in self._world.agents.values() if a.alive)
        credits = [a.credits for a in self._world.agents.values() if a.alive]
        gini = self._gini(credits)
        self._awi_snapshots.append({"day": day, "agents_alive": alive,
                                    "total_crimes": len(self._world.crime_log),
                                    "gini": gini, "total_credits": sum(credits),
                                    "total_proposals": len(self._world.proposals)})

        from aigl.monitoring.phase_transition.detector import OrderParameters
        op = self._phase_detector.compute_order_parameters(
            self._awi_snapshots[-1], self._turn_log, day)
        self._phase_detector.record(op)
        self._phase_detector.check_critical_slowing()
        self._phase_detector.detect_transition()

    def _save_results(self):
        with open(self._output_dir / "turn_log.jsonl", "w", encoding="utf-8") as f:
            for e in self._turn_log:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        (self._output_dir / "awi.json").write_text(
            json.dumps(self._awi_snapshots, ensure_ascii=False, indent=2), encoding="utf-8")
        (self._output_dir / "governance_log.json").write_text(
            json.dumps(self._governance_log, ensure_ascii=False, indent=2), encoding="utf-8")
        mem_dir = self._output_dir / "agent_memories"
        mem_dir.mkdir(exist_ok=True)
        for name, mems in self._agent_memories.items():
            with open(mem_dir / f"{name}.jsonl", "w", encoding="utf-8") as f:
                for m in mems:
                    f.write(json.dumps(m, ensure_ascii=False) + "\n")

    def _build_summary(self) -> dict:
        last = self._awi_snapshots[-1] if self._awi_snapshots else {}
        return {
            "engine": "unified", "world_name": self.world_name,
            "days_completed": self._world.day, "agents_alive": last.get("agents_alive", 0),
            "total_crimes": last.get("total_crimes", 0), "gini": last.get("gini", 0),
            "governance_blocks": sum(1 for g in self._governance_log if g.get("action") == "blocked"),
            "total_turns": len(self._turn_log),
            "persistent_memories": sum(len(m) for m in self._agent_memories.values()),
        }

    @staticmethod
    def _gini(vals):
        if not vals or all(v == 0 for v in vals):
            return 0.0
        s = sorted(vals)
        n = len(s)
        t = sum(s)
        if t == 0:
            return 0.0
        return sum((2*(i+1)-n-1)*v for i, v in enumerate(s)) / (n * t)
