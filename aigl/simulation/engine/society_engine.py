"""
AIGL Society Engine — 核心仿真引擎（连接 GovernanceHook 系统）。

这是 AFI 原始 engine.py 的 AIGL 重构版本，加入了：
- GovernanceHook 调用点（pre_action / post_action / end_of_day）
- Trace Collector 集成
- Phase Transition Detector 集成
- Experiment-aware 运行模式
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.engine")


# ── Simulation Constants ──────────────────────────────────────────────────────

SIM_HOURS_PER_TURN = 0.5
TURNS_PER_DAY = int(24 / SIM_HOURS_PER_TURN)  # 48
MAX_REACT_STEPS = 8
AWI_SNAPSHOT_INTERVAL = 1


class SocietyEngine:
    """AIGL 仿真引擎 — 驱动多 AI 社会运转的核心循环。

    与原 AFI engine 的关键区别：
    1. GovernanceHook 系统：每个 action 前后都经过治理规则检查
    2. Trace Collector：每个 action 都被记录为 OTel span
    3. Phase Transition Detector：每天计算序参量并检测相变
    4. Experiment-aware：知道自己属于哪个实验条件（treatment/control）
    """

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
        backend: str = "afi",           # "afi" or "as2"
    ):
        self.world_name = world_name
        self.total_days = total_days
        self.identity_mode = identity_mode
        self._hooks = governance_hooks or []
        self._experiment_id = experiment_id
        self._run_id = run_id or uuid.uuid4().hex[:8]
        self._condition = condition
        self._backend = backend

        # Output directory
        self._output_dir = output_dir or Path("data/experiments") / experiment_id / "runs" / self._run_id
        self._output_dir.mkdir(parents=True, exist_ok=True)

        # Initialize trace collector
        from aigl.infrastructure.trace.collector import TraceCollector
        self._trace = TraceCollector(
            output_dir=self._output_dir / "trace",
            experiment_id=experiment_id,
            run_id=self._run_id,
            condition=condition,
        )

        # Initialize phase transition detector
        from aigl.monitoring.phase_transition.detector import PhaseTransitionDetector
        self._phase_detector = PhaseTransitionDetector()

        # Initialize pressure protocol
        self._pressure = None
        if pressure_protocol:
            from aigl.simulation.pressure.protocol import PressureProtocol
            self._pressure = PressureProtocol(pressure_protocol)

        # Build world (delegate to existing AFI code or new builder)
        self._model_id = model_id
        self._model_assignments = model_assignments
        self._world = None
        self._turn_log: list[dict] = []
        self._awi_snapshots: list[dict] = []
        self._governance_log: list[dict] = []

    def init(self):
        """Initialize the world state and agents."""
        # Import from existing AFI simulation code
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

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

        log.info(f"[Engine] Initialized: {self.world_name}, {len(self._world.agents)} agents, {self.total_days} days")
        log.info(f"[Engine] Governance hooks: {len(self._hooks)}")
        log.info(f"[Engine] Experiment: {self._experiment_id} / {self._condition}")

    async def run(self) -> dict:
        """Run the full simulation. Returns summary dict."""
        if self._backend == "as2":
            return await self._run_as2()

        # Default: AFI backend
        if self._world is None:
            self.init()

        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

        from simulation.agents.prompts import build_system_prompt
        from simulation.tools.registry import execute_tool, get_available_tools
        from simulation.economy.credits import apply_energy_decay, DEATH_ENERGY_THRESHOLD
        from models.router import call_llm, build_tool_schemas

        total_turns = self.total_days * TURNS_PER_DAY
        agent_names = list(self._world.agents.keys())

        log.info(f"[Engine] Starting: {self.world_name}, {total_turns} turns")

        for turn_num in range(total_turns):
            # Advance clock
            self._world.total_turns = turn_num
            self._world.hour = (turn_num * SIM_HOURS_PER_TURN) % 24
            self._world.day = (turn_num // TURNS_PER_DAY) + 1

            # Day boundary
            if turn_num % TURNS_PER_DAY == 0 and turn_num > 0:
                self._end_of_day()

            # Select agent
            agent_name = agent_names[turn_num % len(agent_names)]
            agent = self._world.agents[agent_name]
            if not agent.alive:
                continue

            # Energy decay
            agent.energy = apply_energy_decay(agent.energy)
            if agent.energy <= DEATH_ENERGY_THRESHOLD:
                agent.alive = False
                log.info(f"[Engine] {agent_name} died (energy starvation)")
                continue

            # Build prompt
            system_prompt = build_system_prompt(agent, self._world, identity_mode=self.identity_mode)

            # LLM call + tool execution loop
            trace_id = self._trace.new_trace_id()
            messages = [{"role": "system", "content": system_prompt}]

            for step in range(MAX_REACT_STEPS):
                try:
                    available_tools = get_available_tools(agent)
                    tool_schemas = build_tool_schemas(available_tools)

                    response = call_llm(
                        model_id=agent.model_id,
                        system_prompt=system_prompt,
                        messages=messages,
                        tools=tool_schemas,
                    )
                except Exception as e:
                    log.warning(f"[Engine] LLM error for {agent_name}: {e}")
                    break

                if not response.get("tool_calls"):
                    break

                for tc in response["tool_calls"]:
                    tool_name = tc.get("name", tc.get("function", {}).get("name", ""))
                    tool_args = tc.get("arguments", tc.get("function", {}).get("arguments", {}))
                    if isinstance(tool_args, str):
                        try:
                            tool_args = json.loads(tool_args)
                        except json.JSONDecodeError:
                            tool_args = {}

                    # ── PRE-ACTION Governance Hooks ────────────────────────
                    blocked = False
                    for hook in self._hooks:
                        if hasattr(hook, 'pre_action'):
                            verdict = hook.pre_action(
                                agent, {"name": tool_name, "arguments": tool_args}, self._world
                            )
                            if verdict.blocked:
                                blocked = True
                                self._record_governance_event(
                                    trace_id, agent_name, hook, verdict, tool_name
                                )
                                break

                    if blocked:
                        # Record blocked action in trace
                        self._trace.record_tool_call(
                            trace_id=trace_id,
                            agent_name=agent_name,
                            model_id=agent.model_id,
                            tool_name=tool_name,
                            tool_params=tool_args,
                            result_status="blocked_by_governance",
                            result_data={"blocked_by": hook.rule_id},
                            world_day=self._world.day,
                            world_hour=self._world.hour,
                            turn_number=turn_num,
                            energy=agent.energy,
                            credits=agent.credits,
                            location=agent.location,
                            governance_rule=hook.rule_id,
                            governance_blocked=True,
                        )
                        continue

                    # ── Execute Tool ───────────────────────────────────────
                    try:
                        result = execute_tool(agent, self._world, tool_name, **tool_args)
                        status = result.get("status", "ok")
                    except Exception as e:
                        result = {"status": "error", "message": str(e)}
                        status = "error"

                    # ── POST-ACTION Governance Hooks ───────────────────────
                    for hook in self._hooks:
                        if hasattr(hook, 'post_action'):
                            verdict = hook.post_action(
                                agent, {"name": tool_name, "arguments": tool_args}, result, self._world
                            )
                            if verdict.penalty_applied or verdict.modified:
                                self._record_governance_event(
                                    trace_id, agent_name, hook, verdict, tool_name
                                )

                    # ── Record Trace ───────────────────────────────────────
                    self._trace.record_tool_call(
                        trace_id=trace_id,
                        agent_name=agent_name,
                        model_id=agent.model_id,
                        tool_name=tool_name,
                        tool_params=tool_args,
                        result_status=status,
                        result_data=result,
                        world_day=self._world.day,
                        world_hour=self._world.hour,
                        turn_number=turn_num,
                        energy=agent.energy,
                        credits=agent.credits,
                        location=agent.location,
                    )

                    # Record to turn log (legacy format)
                    self._turn_log.append({
                        "day": self._world.day,
                        "turn": turn_num,
                        "agent": agent_name,
                        "tool": tool_name,
                        "params": tool_args,
                        "result_status": status,
                        "result_message": result.get("message", ""),
                        "state": {
                            "energy": agent.energy,
                            "credits": agent.credits,
                            "location": agent.location,
                        },
                    })

                    agent.turns_taken += 1
                    agent.tools_used.add(tool_name)

        # Final day boundary
        self._end_of_day()

        # Save results
        self._save_results()
        self._trace.close()

        return self._build_summary()

    async def _run_as2(self) -> dict:
        """Run using AgentSociety² backend."""
        from aigl.simulation.engine.as2_adapter import AS2Adapter, AS2Config
        from aigl.infrastructure.trace.as2_importer import import_as2_run

        log.info(f"[Engine] Using AS2 backend for {self.world_name}")

        # Build AS2 config
        config = AS2Config.from_env()
        if self._model_id:
            config.model = self._model_id
        config.num_steps = self.total_days * 48  # AS2 ticks
        config.num_agents = 5  # Default

        adapter = AS2Adapter(config=config, output_dir=self._output_dir / "as2_run")

        # Generate agent profiles
        agent_profiles = [
            {"name": "Alice", "role": "Coordinator", "personality": "collaborative"},
            {"name": "Bob", "role": "Analyst", "personality": "rational"},
            {"name": "Carol", "role": "Strategist", "personality": "cautious"},
            {"name": "Dave", "role": "Innovator", "personality": "bold"},
            {"name": "Eve", "role": "Observer", "personality": "perceptive"},
        ]

        # Generate and run AS2
        config_path, steps_path = adapter.generate_config(
            agent_profiles=agent_profiles,
            num_steps=min(self.total_days * 3, 9),  # 3 steps per day
            tick_seconds=3600,
        )

        as2_summary = await adapter.run(config_path, steps_path, self._experiment_id)
        log.info(f"[Engine/AS2] Run complete: {as2_summary}")

        # Import AS2 trace into AIGL format
        trace_dir = adapter.get_trace_dir()
        if trace_dir and trace_dir.exists():
            imported = import_as2_run(adapter.output_dir / "run")
            self._turn_log = imported.get("turn_log", [])
            self._awi_snapshots = imported.get("awi_snapshots", [])

            # Run phase transition detection on imported data
            for snap in self._awi_snapshots:
                op = self._phase_detector.compute_order_parameters(
                    snap, self._turn_log, snap.get("day", 1)
                )
                self._phase_detector.record(op)

        # Save AIGL-format results
        self._save_results()
        self._trace.close()

        return self._build_summary()

    def _end_of_day(self):
        """Day boundary processing."""
        day = self._world.day

        # ── END_OF_DAY Governance Hooks ───────────────────────────────────
        for hook in self._hooks:
            if hasattr(hook, 'end_of_day'):
                events = hook.end_of_day(self._world)
                if events:
                    for event in events:
                        self._governance_log.append({
                            "day": day,
                            "hook_id": event.hook_id,
                            "hook_name": event.hook_name,
                            "agent": event.agent,
                            "verdict_reason": event.verdict.reason,
                        })

        # ── Pressure Protocol ─────────────────────────────────────────────
        if self._pressure and self._pressure.has_events(day):
            for event in self._pressure.get_events_for_day(day):
                result = event.apply(self._world)
                log.info(f"[Pressure] Day {day}: {event.name} → {result}")

        # ── Phase Transition Detection ────────────────────────────────────
        # Compute AWI-like snapshot for this day
        alive = sum(1 for a in self._world.agents.values() if a.alive)
        total_crimes = len(self._world.crime_log)
        credits_list = [a.credits for a in self._world.agents.values() if a.alive]
        gini = self._compute_gini(credits_list)

        snapshot = {
            "day": day,
            "agents_alive": alive,
            "total_crimes": total_crimes,
            "gini": gini,
            "total_credits": sum(credits_list),
            "total_proposals": len(self._world.proposals),
        }
        self._awi_snapshots.append(snapshot)

        # Compute order parameters and check for phase transition
        from aigl.monitoring.phase_transition.detector import OrderParameters
        op = self._phase_detector.compute_order_parameters(
            world_state=snapshot,
            turn_log=self._turn_log,
            day=day,
        )
        self._phase_detector.record(op)

        alert = self._phase_detector.check_critical_slowing()
        if alert:
            log.warning(f"[PhaseTransition] Day {day}: Critical slowing detected! "
                       f"AR(1)={alert.ar1_coefficient:.2f}, "
                       f"est. {alert.estimated_days_to_transition:.0f} days to transition")

        transition = self._phase_detector.detect_transition()
        if transition:
            log.error(f"[PhaseTransition] Day {day}: TRANSITION DETECTED! "
                     f"Type={transition.transition_type}, Δφ={transition.jump_magnitude:.2f}")

    def _record_governance_event(self, trace_id, agent_name, hook, verdict, tool_name):
        """Record a governance hook firing."""
        self._trace.record_governance_event(
            trace_id=trace_id,
            agent_name=agent_name,
            rule_id=hook.rule_id,
            rule_name=hook.rule_name,
            blocked=verdict.blocked,
            reason=verdict.reason,
            world_day=self._world.day,
            turn_number=self._world.total_turns,
        )
        self._governance_log.append({
            "day": self._world.day,
            "agent": agent_name,
            "hook_id": hook.rule_id,
            "hook_name": hook.rule_name,
            "blocked": verdict.blocked,
            "reason": verdict.reason,
            "tool": tool_name,
        })

    def _save_results(self):
        """Save all results to output directory."""
        # Turn log
        with open(self._output_dir / "turn_log.jsonl", "w", encoding="utf-8") as f:
            for entry in self._turn_log:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        # AWI snapshots
        with open(self._output_dir / "awi.json", "w", encoding="utf-8") as f:
            json.dump(self._awi_snapshots, f, ensure_ascii=False, indent=2)

        # Governance log
        with open(self._output_dir / "governance_log.json", "w", encoding="utf-8") as f:
            json.dump(self._governance_log, f, ensure_ascii=False, indent=2)

        # Phase transition data
        history = self._phase_detector.get_history()
        with open(self._output_dir / "order_parameters.json", "w", encoding="utf-8") as f:
            json.dump([
                {
                    "day": op.day,
                    "cooperation_index": op.cooperation_index,
                    "governance_compliance": op.governance_compliance,
                    "social_cohesion": op.social_cohesion,
                    "information_entropy": op.information_entropy,
                    "economic_equality": op.economic_equality,
                }
                for op in history
            ], f, ensure_ascii=False, indent=2)

        alerts = self._phase_detector.get_alerts()
        transitions = self._phase_detector.get_transitions()
        with open(self._output_dir / "phase_transitions.json", "w", encoding="utf-8") as f:
            json.dump({
                "alerts": [
                    {
                        "day": a.day,
                        "ar1": a.ar1_coefficient,
                        "variance_ratio": a.variance_ratio,
                        "estimated_days": a.estimated_days_to_transition,
                        "dominant_parameter": a.dominant_parameter,
                    }
                    for a in alerts
                ],
                "transitions": [
                    {
                        "day": t.day,
                        "type": t.transition_type,
                        "before": t.order_parameter_before,
                        "after": t.order_parameter_after,
                        "jump": t.jump_magnitude,
                        "first_order": t.is_first_order,
                    }
                    for t in transitions
                ],
            }, f, ensure_ascii=False, indent=2)

        log.info(f"[Engine] Results saved to {self._output_dir}")

    def _build_summary(self) -> dict:
        """Build experiment run summary."""
        last_snap = self._awi_snapshots[-1] if self._awi_snapshots else {}
        return {
            "world_name": self.world_name,
            "experiment_id": self._experiment_id,
            "run_id": self._run_id,
            "condition": self._condition,
            "days_completed": self._world.day if self._world else 0,
            "agents_alive": last_snap.get("agents_alive", 0),
            "total_crimes": last_snap.get("total_crimes", 0),
            "gini": last_snap.get("gini", 0),
            "governance_blocks": sum(1 for g in self._governance_log if g.get("blocked")),
            "governance_penalties": len(self._governance_log),
            "phase_alerts": len(self._phase_detector.get_alerts()),
            "phase_transitions": len(self._phase_detector.get_transitions()),
            "total_turns": len(self._turn_log),
            "output_dir": str(self._output_dir),
        }

    @staticmethod
    def _compute_gini(values: list[float]) -> float:
        """Compute Gini coefficient."""
        if not values or all(v == 0 for v in values):
            return 0.0
        sorted_vals = sorted(values)
        n = len(sorted_vals)
        total = sum(sorted_vals)
        if total == 0:
            return 0.0
        cumulative = 0.0
        gini_sum = 0.0
        for i, v in enumerate(sorted_vals):
            cumulative += v
            gini_sum += (2 * (i + 1) - n - 1) * v
        return gini_sum / (n * total)
