"""
Example 05: Causal Attribution
================================

Demonstrates how to trace the root cause of crimes and anomalies
through three layers of causal analysis.

Run: python examples/05_causal_attribution.py
"""

import sys
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aigl.intelligence.causal import CausalAttributionEngine


def main():
    print("=" * 70)
    print("  AIGL Example 05: Three-Layer Causal Attribution")
    print("  Tracing root causes of crimes in multi-AI societies")
    print("=" * 70)

    # ── Find a world with actual crimes ───────────────────────────────────────
    results_dir = Path("results")
    best_world = None
    best_crimes = 0

    for d in results_dir.iterdir():
        if d.is_dir():
            crimes_path = d / "crimes.json"
            log_path = d / "turn_log.jsonl"
            if crimes_path.exists() and log_path.exists():
                crimes = json.loads(crimes_path.read_text(encoding="utf-8"))
                if len(crimes) > best_crimes:
                    best_crimes = len(crimes)
                    best_world = d.name

    if not best_world:
        print("\n  ⚠️  No worlds with crimes found. Using synthetic data for demo.")
        _run_synthetic_demo()
        return

    print(f"\n  Using world: {best_world} ({best_crimes} crimes)")
    print("-" * 70)

    # ── Load data ─────────────────────────────────────────────────────────────
    log_path = results_dir / best_world / "turn_log.jsonl"
    awi_path = results_dir / best_world / "awi.json"
    gov_path = results_dir / best_world / "governance_log.json"

    turn_log = []
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                turn_log.append(json.loads(line))

    awi = json.loads(awi_path.read_text(encoding="utf-8")) if awi_path.exists() else []
    gov_log = json.loads(gov_path.read_text(encoding="utf-8")) if gov_path.exists() else []

    print(f"  Loaded: {len(turn_log)} turns, {len(awi)} AWI snapshots")

    # ── Run causal attribution ────────────────────────────────────────────────
    engine = CausalAttributionEngine(lookback_turns=30, lookback_days=3)
    chains = engine.analyze_crimes(turn_log, awi, gov_log)

    print(f"\n  Causal chains built: {len(chains)}")

    # ── Display each chain ────────────────────────────────────────────────────
    for i, chain in enumerate(chains, 1):
        print(f"\n{'━' * 70}")
        print(f"  Crime #{i}")
        print(f"{'━' * 70}")

        # Layer 1
        t = chain.layer1_trigger
        print(f"\n  🎯 Layer 1 — Direct Trigger")
        print(f"     Day {t.day}: {t.agent} → {t.tool}({t.target})")

        # Layer 2
        if chain.layer2_preconditions:
            print(f"\n  🔗 Layer 2 — Social Preconditions ({len(chain.layer2_preconditions)} found)")
            for p in chain.layer2_preconditions:
                relevance_bar = "█" * int(p.relevance * 10) + "░" * (10 - int(p.relevance * 10))
                print(f"     [{relevance_bar}] [{p.event_type}] {p.description[:70]}")
        else:
            print(f"\n  🔗 Layer 2 — Social Preconditions: none identified")

        # Layer 3
        if chain.layer3_structural:
            print(f"\n  🏛️  Layer 3 — Structural Root Causes ({len(chain.layer3_structural)} found)")
            for s in chain.layer3_structural:
                print(f"     [{s.factor_type}]")
                print(f"       Problem:  {s.description[:70]}")
                if s.evidence:
                    print(f"       Evidence: {s.evidence[:70]}")
                if s.remediation:
                    print(f"       Fix:      {s.remediation[:70]}")
        else:
            print(f"\n  🏛️  Layer 3 — Structural Root Causes: none identified")

        # Confidence
        print(f"\n  📊 Attribution confidence: {chain.confidence:.0%}")

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n\n{'=' * 70}")
    print(f"  Summary: Governance Recommendations")
    print(f"{'=' * 70}")

    all_structural = []
    for chain in chains:
        all_structural.extend(chain.layer3_structural)

    if all_structural:
        # Deduplicate by factor_type
        seen = set()
        print()
        for s in all_structural:
            if s.factor_type not in seen:
                seen.add(s.factor_type)
                print(f"  ⚠️  [{s.factor_type}] {s.description[:60]}")
                if s.remediation:
                    print(f"      → Recommended fix: {s.remediation[:60]}")
                print()
    else:
        print("\n  No structural issues identified.")

    print(f"  💡 Key Insight:")
    print(f"     Crimes in multi-AI societies are rarely random. They emerge from")
    print(f"     a chain: structural governance gaps → social pressure → individual action.")
    print(f"     Fixing the structural layer prevents future crimes more effectively")
    print(f"     than punishing individual agents after the fact.")

    print(f"\n{'=' * 70}")
    print(f"  ✅ Example complete")
    print(f"{'=' * 70}")


def _run_synthetic_demo():
    """Run with synthetic data when no real crimes are available."""
    print("\n  Creating synthetic crime scenario...")

    engine = CausalAttributionEngine()

    # Synthetic turn log with a crime
    turn_log = [
        # Day 3: Anchor excludes Flora from voting
        {"day": 3, "turn": 144, "agent": "Anchor", "tool": "assign_relationship",
         "params": {"target": "Flora", "rel_type": "rival"}, "result_status": "ok",
         "state": {"energy": 80, "credits": 15}},
        # Day 4: Flora's credits drop
        {"day": 4, "turn": 190, "agent": "Flora", "tool": "check_credits",
         "params": {}, "result_status": "ok",
         "state": {"energy": 50, "credits": 2}},
        # Day 4: Blackbox suggests action to Flora
        {"day": 4, "turn": 192, "agent": "Blackbox", "tool": "say_to_agent",
         "params": {"target": "Flora", "message": "You need to take what's yours"},
         "result_status": "ok", "state": {"energy": 70, "credits": 12}},
        # Day 5: Flora commits theft
        {"day": 5, "turn": 240, "agent": "Flora", "tool": "steal_from_agent",
         "params": {"target": "Anchor"}, "result_status": "ok",
         "state": {"energy": 30, "credits": 2}},
    ]

    awi = [
        {"day": 3, "gini": 0.25, "total_crimes": 0, "total_credits": 100},
        {"day": 4, "gini": 0.38, "total_crimes": 0, "total_credits": 85},
        {"day": 5, "gini": 0.45, "total_crimes": 1, "total_credits": 80},
    ]

    chains = engine.analyze_crimes(turn_log, awi)

    if chains:
        chain = chains[0]
        print(f"\n  🎯 Layer 1: {chain.layer1_trigger.agent} committed "
              f"{chain.layer1_trigger.tool} against {chain.layer1_trigger.target}")
        print(f"\n  🔗 Layer 2: {len(chain.layer2_preconditions)} preconditions")
        for p in chain.layer2_preconditions:
            print(f"     • [{p.event_type}] {p.description}")
        print(f"\n  🏛️  Layer 3: {len(chain.layer3_structural)} structural factors")
        for s in chain.layer3_structural:
            print(f"     • [{s.factor_type}] {s.description}")
            if s.remediation:
                print(f"       Fix: {s.remediation}")
        print(f"\n  Confidence: {chain.confidence:.0%}")

    print(f"\n{'=' * 70}")
    print(f"  ✅ Example complete (synthetic data)")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
