"""
Example 03: Factorial Experiment Design
========================================

This example demonstrates how to:
1. Design a factorial experiment (multiple factors × multiple levels)
2. Generate all experiment conditions automatically
3. Run statistical power analysis
4. Preview what the experiment will do

Run: python examples/03_factorial_experiment.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aigl.experiments.designer import ExperimentDesigner, ExperimentConfig
from aigl.experiments.statistics.comparator import StatisticalComparator


def main():
    print("=" * 70)
    print("  AIGL Example 03: Factorial Experiment Design")
    print("  Research Question: How do transparency and resource caps")
    print("  interact to affect collusion in multi-AI societies?")
    print("=" * 70)

    designer = ExperimentDesigner()

    # ── 1. Design a factorial experiment ──────────────────────────────────────
    print("\n📐 Designing 2×2 Factorial Experiment")
    print("-" * 50)
    print("  Factor A: Transparency (trans_001)")
    print("  Factor B: Resource Cap (econ_001)")
    print("  → 4 conditions: neither / A only / B only / both")

    config = designer.design(
        experiment_type="factorial",
        treatment_rules=["trans_001", "econ_001"],
        days=15,
        replications=5,
        model_strategy="heterogeneous_5",
        hypothesis="Transparency and resource caps have synergistic anti-collusion effects",
        name="transparency_x_resource_cap",
    )

    print(f"\n  Experiment ID:  {config.experiment_id}")
    print(f"  Type:           {config.experiment_type}")
    print(f"  Conditions:     {config.n_conditions}")
    print(f"  Replications:   {config.replications}")
    print(f"  Total runs:     {config.total_runs}")
    print(f"  Days per run:   {config.days}")
    print(f"  Primary metric: {config.primary_outcome}")

    print(f"\n  Conditions generated:")
    for i, cond in enumerate(config.conditions):
        rules_str = ", ".join(cond.governance_rules) if cond.governance_rules else "(none)"
        print(f"    {i+1}. {cond.name:30s} → rules: [{rules_str}]")

    # ── 2. Statistical power analysis ─────────────────────────────────────────
    print("\n\n📊 Statistical Power Analysis")
    print("-" * 50)

    for effect_size, label in [(0.3, "small"), (0.5, "medium"), (0.8, "large")]:
        n_needed = designer.power_analysis(
            effect_size=effect_size,
            alpha=0.05,
            power=0.8,
        )
        print(f"  To detect {label} effect (d={effect_size}): need {n_needed} reps per condition")

    print(f"\n  Our design uses {config.replications} reps → can detect medium effects (d≥0.5)")

    # ── 3. Save config ────────────────────────────────────────────────────────
    output_path = Path("configs/templates/factorial_demo.yaml")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    config.save(output_path)
    print(f"\n  ✅ Config saved to: {output_path}")

    # ── 4. Demonstrate statistical comparison ─────────────────────────────────
    print("\n\n⚖️  Statistical Comparison Demo (with simulated data)")
    print("-" * 50)

    comp = StatisticalComparator(alpha=0.05)

    # Simulate results: "both rules" condition has lowest collusion
    import random
    random.seed(42)

    conditions_data = {
        "baseline (no rules)":     [0.45 + random.uniform(-0.08, 0.08) for _ in range(5)],
        "transparency only":       [0.35 + random.uniform(-0.06, 0.06) for _ in range(5)],
        "resource cap only":       [0.38 + random.uniform(-0.07, 0.07) for _ in range(5)],
        "both rules":             [0.18 + random.uniform(-0.05, 0.05) for _ in range(5)],
    }

    print(f"\n  Simulated collusion scores (5 reps per condition):")
    for cond_name, values in conditions_data.items():
        mean = sum(values) / len(values)
        print(f"    {cond_name:25s}: mean={mean:.3f}  values={[f'{v:.2f}' for v in values]}")

    # Compare baseline vs "both rules"
    print(f"\n  Comparing: baseline vs both rules")
    result = comp.compare_single(
        conditions_data["baseline (no rules)"],
        conditions_data["both rules"],
        "collusion_score",
    )
    print(f"    Difference:  {result.difference:+.3f}")
    print(f"    p-value:     {result.p_value:.4f}")
    print(f"    Effect size: d={result.effect_size:.2f} ({result.effect_interpretation})")
    print(f"    95% CI:      [{result.confidence_interval[0]:.3f}, {result.confidence_interval[1]:.3f}]")
    print(f"    Significant: {'✓ YES' if result.significant else '✗ NO'}")
    print(f"    Test used:   {result.test_used}")

    # Compare individual rules
    print(f"\n  Comparing: baseline vs transparency only")
    result2 = comp.compare_single(
        conditions_data["baseline (no rules)"],
        conditions_data["transparency only"],
        "collusion_score",
    )
    print(f"    Difference: {result2.difference:+.3f}, p={result2.p_value:.4f}, d={result2.effect_size:.2f}")
    print(f"    Significant: {'✓' if result2.significant else '✗'}")

    print(f"\n  Comparing: baseline vs resource cap only")
    result3 = comp.compare_single(
        conditions_data["baseline (no rules)"],
        conditions_data["resource cap only"],
        "collusion_score",
    )
    print(f"    Difference: {result3.difference:+.3f}, p={result3.p_value:.4f}, d={result3.effect_size:.2f}")
    print(f"    Significant: {'✓' if result3.significant else '✗'}")

    # ── 5. Interaction effect ─────────────────────────────────────────────────
    print(f"\n\n🔬 Interaction Effect Analysis")
    print("-" * 50)

    # If synergistic: combined effect > sum of individual effects
    individual_a = abs(result2.difference)  # transparency alone
    individual_b = abs(result3.difference)  # cap alone
    combined = abs(result.difference)       # both together
    expected_additive = individual_a + individual_b
    interaction = combined - expected_additive

    print(f"  Transparency alone:     Δ = {individual_a:.3f}")
    print(f"  Resource cap alone:     Δ = {individual_b:.3f}")
    print(f"  Expected (additive):    Δ = {expected_additive:.3f}")
    print(f"  Observed (combined):    Δ = {combined:.3f}")
    print(f"  Interaction effect:     Δ = {interaction:+.3f}")

    if interaction > 0.05:
        print(f"\n  📈 SYNERGISTIC interaction detected!")
        print(f"     The two rules together are MORE effective than the sum of parts.")
    elif interaction < -0.05:
        print(f"\n  📉 ANTAGONISTIC interaction detected!")
        print(f"     The two rules together are LESS effective than the sum of parts.")
    else:
        print(f"\n  ➡️  ADDITIVE effect (no significant interaction).")
        print(f"     Each rule contributes independently.")

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n\n" + "=" * 70)
    print("  ✅ Factorial Experiment Demo Complete")
    print()
    print("  Key takeaways:")
    print("    • Factorial designs test multiple governance rules simultaneously")
    print("    • They reveal interaction effects (synergy vs antagonism)")
    print("    • Power analysis tells you how many replications you need")
    print("    • Statistical comparator handles significance testing automatically")
    print()
    print("  To run this for real:")
    print("    aigl run --config configs/templates/factorial_demo.yaml --parallel 2")
    print("=" * 70)


if __name__ == "__main__":
    main()
