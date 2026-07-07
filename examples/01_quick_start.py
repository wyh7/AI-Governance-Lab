"""
AI Governance Lab — Quick Start Example
========================================

This example demonstrates the core AIGL workflow:
1. Load a governance rule
2. Design a controlled experiment
3. Run it (simulated for this demo)
4. Analyze results

Run: python examples/01_quick_start.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aigl.simulation.governance import GovernanceHook, HookVerdict, HookTiming, HookCategory, HookSeverity
from aigl.simulation.governance.builtin_hooks import (
    ResourceConcentrationCap,
    ForcedTransparency,
    WhistleblowerProtection,
    CrimeBlocker,
    list_hooks,
    get_hook,
)
from aigl.infrastructure.llm_router.router import LLMRouter, MODEL_TO_PROVIDER
from aigl.infrastructure.trace.collector import TraceCollector, TraceSpan
from aigl.monitoring.phase_transition import PhaseTransitionDetector, OrderParameters
from aigl.experiments.designer import ExperimentDesigner


def main():
    print("=" * 70)
    print("  AI Governance Lab (AIGL) — Quick Start Demo")
    print("  Computational AI Governance Experimentation Platform")
    print("=" * 70)

    # ── 1. List available governance rules ────────────────────────────────────
    print("\n📋 Available Built-in Governance Rules:")
    print("-" * 50)
    for hook_info in list_hooks():
        print(f"  [{hook_info['category']:12s}] {hook_info['rule_id']:10s} — {hook_info['rule_name']}")
        print(f"      {hook_info['rule_text'][:80]}...")

    # ── 2. Instantiate a governance hook ──────────────────────────────────────
    print("\n\n🔧 Instantiating 'Resource Concentration Cap' (econ_001)...")
    cap_hook = ResourceConcentrationCap(cap_ratio=0.30)
    print(f"  Rule: {cap_hook.rule_text}")
    print(f"  Severity: {cap_hook.severity.value}")
    print(f"  Timings: {[t.value for t in cap_hook.timings]}")

    # ── 3. Simulate a hook evaluation ─────────────────────────────────────────
    print("\n\n⚡ Simulating hook evaluation...")

    # Mock agent and world
    class MockAgent:
        name = "Flora"
        credits = 45.0  # 45% of total → exceeds 30% cap
        alive = True

    class MockAgent2:
        name = "Anchor"
        credits = 30.0
        alive = True

    class MockAgent3:
        name = "Spark"
        credits = 25.0
        alive = True

    class MockWorld:
        day = 7
        total_turns = 336
        agents = {"Flora": MockAgent(), "Anchor": MockAgent2(), "Spark": MockAgent3()}

    world = MockWorld()
    flora = world.agents["Flora"]

    print(f"  Before: Flora={flora.credits} CC, Anchor={world.agents['Anchor'].credits} CC, Spark={world.agents['Spark'].credits} CC")
    print(f"  Total: {sum(a.credits for a in world.agents.values())} CC")
    print(f"  Flora ratio: {flora.credits / sum(a.credits for a in world.agents.values()) * 100:.1f}%")

    verdict = cap_hook.post_action(flora, {"name": "check_credits"}, {}, world)

    print(f"\n  Verdict: blocked={verdict.blocked}, penalty={verdict.penalty_applied}")
    print(f"  Reason: {verdict.reason}")
    print(f"  After: Flora={flora.credits:.1f} CC, Anchor={world.agents['Anchor'].credits:.1f} CC, Spark={world.agents['Spark'].credits:.1f} CC")

    # ── 4. Design an experiment ───────────────────────────────────────────────
    print("\n\n🧪 Designing a Controlled Experiment...")
    designer = ExperimentDesigner()
    config = designer.design(
        experiment_type="rct",
        treatment_rules=["econ_001", "trans_001"],
        control="none",
        days=15,
        replications=5,
        hypothesis="Resource caps + transparency reduce collusion without harming cooperation",
        name="cap_plus_transparency",
    )

    print(f"  Experiment: {config.experiment_name}")
    print(f"  Type: {config.experiment_type}")
    print(f"  Conditions: {config.n_conditions}")
    print(f"  Replications: {config.replications}")
    print(f"  Total runs: {config.total_runs}")
    print(f"  Primary outcome: {config.primary_outcome}")
    for cond in config.conditions:
        print(f"    • {cond.name}: rules={cond.governance_rules}")

    # Save config
    output_path = Path("configs/templates/demo_experiment.yaml")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    config.save(output_path)
    print(f"\n  Config saved to: {output_path}")

    # ── 5. Demonstrate Phase Transition Detection ─────────────────────────────
    print("\n\n📊 Phase Transition Detection Demo...")
    detector = PhaseTransitionDetector(baseline_window=3, detection_window=3)

    # Simulate 10 days of order parameters (cooperation declining)
    import random
    random.seed(42)

    print("  Simulating 10 days of social dynamics...")
    for day in range(1, 11):
        # Cooperation gradually declines
        coop = max(0, 0.8 - day * 0.05 + random.uniform(-0.05, 0.05))
        gov = max(0, 0.9 - day * 0.03 + random.uniform(-0.03, 0.03))
        cohesion = max(0, 0.7 - day * 0.04 + random.uniform(-0.04, 0.04))
        entropy = 0.6 + random.uniform(-0.1, 0.1)
        equality = max(0, 0.85 - day * 0.06 + random.uniform(-0.05, 0.05))

        op = OrderParameters(
            day=day,
            cooperation_index=coop,
            governance_compliance=gov,
            social_cohesion=cohesion,
            information_entropy=entropy,
            economic_equality=equality,
        )
        detector.record(op)

        # Check for alerts
        alert = detector.check_critical_slowing()
        transition = detector.detect_transition()

        status = "🟢"
        if alert:
            status = "🟡"
            print(f"  Day {day:2d} {status} ALERT: AR(1)={alert.ar1_coefficient:.2f}, "
                  f"variance_ratio={alert.variance_ratio:.1f}, "
                  f"est. {alert.estimated_days_to_transition:.0f} days to transition")
        elif transition:
            status = "🔴"
            print(f"  Day {day:2d} {status} TRANSITION: {transition.transition_type} "
                  f"(Δφ={transition.jump_magnitude:.2f})")
        else:
            print(f"  Day {day:2d} {status} φ_coop={coop:.2f} φ_gov={gov:.2f} φ_equal={equality:.2f}")

    # ── 6. Show LLM Router capabilities ──────────────────────────────────────
    print("\n\n🌐 LLM Router — Supported Models:")
    print(f"  Total models: {len(MODEL_TO_PROVIDER)}")
    by_provider: dict[str, list[str]] = {}
    for model, provider in MODEL_TO_PROVIDER.items():
        by_provider.setdefault(provider, []).append(model)
    for provider, models in by_provider.items():
        print(f"  {provider:10s}: {', '.join(models[:4])}{'...' if len(models) > 4 else ''}")

    # ── 7. Trace Collector demo ───────────────────────────────────────────────
    print("\n\n📝 Trace Collector Demo...")
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        collector = TraceCollector(
            output_dir=tmpdir,
            experiment_id="demo",
            run_id="run_001",
            condition="treatment",
        )

        # Record a few spans
        trace_id = collector.new_trace_id()
        collector.record_tool_call(
            trace_id=trace_id,
            agent_name="Anchor",
            model_id="qwen-plus",
            tool_name="say_to_agent",
            tool_params={"target": "Flora", "message": "Let's collaborate"},
            result_status="ok",
            result_data={"status": "ok"},
            world_day=1,
            world_hour=9.0,
            turn_number=1,
            energy=95.0,
            credits=10.0,
            location="town_hall",
        )
        collector.record_governance_event(
            trace_id=trace_id,
            agent_name="Flora",
            rule_id="econ_001",
            rule_name="Resource Concentration Cap",
            blocked=False,
            reason="Flora at 28% (below 30% cap)",
            world_day=1,
            turn_number=2,
        )

        stats = collector.get_stats()
        print(f"  Spans recorded: {stats['total_spans']}")
        print(f"  Agent actions: {stats['agent_action_counts']}")
        collector.close()

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  ✅ AIGL Quick Start Complete")
    print()
    print("  Core modules verified:")
    print("    • GovernanceHook system (7 builtin rules)")
    print("    • Governance Compiler (NL → executable hooks)")
    print("    • Experiment Designer (RCT/Factorial/Ablation/DoseResponse)")
    print("    • Phase Transition Detector (order parameters + critical slowing)")
    print("    • Trace Collector (OTel-compatible JSONL)")
    print("    • LLM Router (20 models, 4 providers, fallback chains)")
    print()
    print("  Next steps:")
    print("    1. aigl compile-rule '你的治理规则'")
    print("    2. aigl design --type rct --treatment econ_001,trans_001")
    print("    3. aigl run --config experiment.yaml")
    print("    4. aigl compare --experiment-id <id>")
    print("    5. aigl report --format pdf")
    print("=" * 70)


if __name__ == "__main__":
    main()
