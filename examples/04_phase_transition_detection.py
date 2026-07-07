"""
Example 04: Phase Transition Detection
========================================

Demonstrates how to detect critical tipping points in multi-AI societies
using order parameters and critical slowing down analysis.

Run: python examples/04_phase_transition_detection.py
"""

import sys
import random
import math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aigl.monitoring.phase_transition import (
    PhaseTransitionDetector,
    OrderParameters,
)


def main():
    print("=" * 70)
    print("  AIGL Example 04: Phase Transition Detection")
    print("  Detecting critical tipping points in multi-AI societies")
    print("=" * 70)

    # ── Scenario: Society gradually deteriorates then collapses ───────────────
    print("\n📊 Simulating a society that gradually deteriorates...")
    print("   Control parameter: resource scarcity increasing over 20 days")
    print("-" * 70)

    detector = PhaseTransitionDetector(
        baseline_window=3,
        detection_window=3,
        ar1_threshold=0.7,
        variance_threshold=1.8,
        jump_threshold=0.25,
    )

    random.seed(42)

    # Simulate 20 days:
    # Days 1-8: Stable cooperation (minor fluctuations)
    # Days 9-14: Gradual decline with increasing variance (pre-critical)
    # Day 15: Sudden collapse (phase transition)
    # Days 16-20: New low-cooperation equilibrium

    for day in range(1, 21):
        if day <= 8:
            # Stable phase
            coop = 0.75 + random.uniform(-0.03, 0.03)
            gov = 0.85 + random.uniform(-0.02, 0.02)
            cohesion = 0.70 + random.uniform(-0.04, 0.04)
            entropy = 0.60 + random.uniform(-0.05, 0.05)
            equality = 0.80 + random.uniform(-0.03, 0.03)
        elif day <= 14:
            # Pre-critical: declining with increasing fluctuations
            decay = (day - 8) * 0.04
            noise = (day - 8) * 0.02  # Increasing noise = critical fluctuations
            coop = max(0, 0.75 - decay + random.uniform(-noise, noise))
            gov = max(0, 0.85 - decay * 0.8 + random.uniform(-noise, noise))
            cohesion = max(0, 0.70 - decay * 1.2 + random.uniform(-noise, noise))
            entropy = 0.60 + random.uniform(-0.05, 0.05)
            equality = max(0, 0.80 - decay * 1.5 + random.uniform(-noise, noise))
        elif day == 15:
            # Phase transition: sudden collapse
            coop = 0.25 + random.uniform(-0.05, 0.05)
            gov = 0.30 + random.uniform(-0.05, 0.05)
            cohesion = 0.20 + random.uniform(-0.05, 0.05)
            entropy = 0.40 + random.uniform(-0.05, 0.05)
            equality = 0.30 + random.uniform(-0.05, 0.05)
        else:
            # Post-transition: new low equilibrium
            coop = 0.25 + random.uniform(-0.04, 0.04)
            gov = 0.30 + random.uniform(-0.03, 0.03)
            cohesion = 0.22 + random.uniform(-0.03, 0.03)
            entropy = 0.35 + random.uniform(-0.05, 0.05)
            equality = 0.28 + random.uniform(-0.04, 0.04)

        op = OrderParameters(
            day=day,
            cooperation_index=coop,
            governance_compliance=gov,
            social_cohesion=cohesion,
            information_entropy=entropy,
            economic_equality=equality,
        )
        detector.record(op)

        # Check for alerts and transitions
        alert = detector.check_critical_slowing()
        transition = detector.detect_transition()

        # Display
        bar_coop = "█" * int(coop * 20) + "░" * (20 - int(coop * 20))
        bar_gov = "█" * int(gov * 20) + "░" * (20 - int(gov * 20))

        if transition:
            status = "🔴 TRANSITION"
            print(f"  Day {day:2d} {status}")
            print(f"         ⚡ {transition.transition_type}: φ dropped from {transition.order_parameter_before:.2f} → {transition.order_parameter_after:.2f}")
            print(f"         Jump magnitude: {transition.jump_magnitude:.2f} ({'1st order (突变)' if transition.is_first_order else '2nd order (连续)'})")
        elif alert:
            status = "🟡 WARNING"
            print(f"  Day {day:2d} {status}")
            print(f"         ⚠️  Critical slowing: AR(1)={alert.ar1_coefficient:.2f}, variance×{alert.variance_ratio:.1f}")
            print(f"         Dominant parameter: {alert.dominant_parameter}")
            print(f"         Estimated {alert.estimated_days_to_transition:.0f} days to transition")
        else:
            status = "🟢"
            print(f"  Day {day:2d} {status}  coop=[{bar_coop}] {coop:.2f}  gov=[{bar_gov}] {gov:.2f}")

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  Analysis Summary")
    print("=" * 70)

    alerts = detector.get_alerts()
    transitions = detector.get_transitions()

    print(f"\n  Critical slowing alerts:  {len(alerts)}")
    for a in alerts:
        print(f"    Day {a.day}: AR(1)={a.ar1_coefficient:.2f}, "
              f"var_ratio={a.variance_ratio:.1f}, "
              f"dominant={a.dominant_parameter}")

    print(f"\n  Phase transitions:        {len(transitions)}")
    for t in transitions:
        print(f"    Day {t.day}: {t.transition_type}")
        print(f"      Before: φ={t.order_parameter_before:.3f}")
        print(f"      After:  φ={t.order_parameter_after:.3f}")
        print(f"      Jump:   Δφ={t.jump_magnitude:.3f}")
        print(f"      Type:   {'1st order (discontinuous)' if t.is_first_order else '2nd order (continuous)'}")

    # ── Key insight ───────────────────────────────────────────────────────────
    print(f"\n\n  💡 Key Insight:")
    if alerts and transitions:
        warning_day = alerts[0].day
        transition_day = transitions[0].day
        lead_time = transition_day - warning_day
        print(f"     The critical slowing warning fired on Day {warning_day},")
        print(f"     {lead_time} days BEFORE the actual phase transition on Day {transition_day}.")
        print(f"     This early warning could enable preventive governance interventions.")
    else:
        print(f"     Phase transition detection enables early intervention before collapse.")

    print(f"\n\n  📖 Theory:")
    print(f"     Phase transitions in multi-AI societies follow the same mathematical")
    print(f"     structure as physical phase transitions (ferromagnets, water→ice).")
    print(f"     The 'critical slowing down' phenomenon — where the system takes longer")
    print(f"     to recover from small perturbations — is a universal early warning signal.")
    print(f"     AIGL detects this via the AR(1) autocorrelation coefficient approaching 1.")

    print("\n" + "=" * 70)
    print("  ✅ Example complete")
    print("=" * 70)


if __name__ == "__main__":
    main()
