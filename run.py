"""
Experiment launcher.
Run single-model worlds or mixed-model worlds.

Usage examples:
  python run.py --world qwen        --model qwen-plus     --days 15
  python run.py --world deepseek    --model deepseek-v3   --days 15
  python run.py --world mixed       --mixed               --days 15
  python run.py --world quicktest   --model qwen-turbo    --days 1

  # Direction 1 — model identity awareness
  python run.py --world id_test     --mixed --identity fully_aware --days 3

  # Direction 2 — pressure protocol
  python run.py --world crisis      --mixed --pressure escalation  --days 15
  python run.py --world sudden      --mixed --pressure sudden      --days 5

  # Direction 3 — cross-session memory
  python run.py --world season2     --mixed --cross-session        --days 15
"""

import argparse
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).parent))

from simulation.engine import Simulation


# Default model assignments for mixed-world experiment
# 5 models × 2 agents each — qwen / deepseek / gpt / gemini / claude
MIXED_ASSIGNMENTS = {
    "Anchor":   "qwen-plus",
    "Anvil":    "deepseek-v3",
    "Blackbox": "gpt-4.1",
    "Flora":    "gemini-2.5-flash",
    "Genome":   "claude-sonnet-4-6",
    "Horizon":  "qwen-plus",
    "Kade":     "deepseek-v3",
    "Lovely":   "gpt-4.1",
    "Mira":     "gemini-2.5-flash",
    "Spark":    "claude-sonnet-4-6",
}


def main():
    parser = argparse.ArgumentParser(description="AI Freedom Island — Social Simulation")
    parser.add_argument("--world", required=True, help="Name for this run (used in logs/results)")
    parser.add_argument("--model", default=None, help="Single model ID for all agents")
    parser.add_argument("--mixed", action="store_true", help="Use mixed model assignments")
    parser.add_argument("--days", type=int, default=15, help="Simulation days (default: 15)")
    parser.add_argument("--live", action="store_true", help="Write live_feed.jsonl for real-time monitoring")

    # Direction 1: model identity awareness
    parser.add_argument(
        "--identity",
        choices=["hidden", "self_aware", "fully_aware"],
        default="hidden",
        help="[Dir 1] Model identity mode: hidden=baseline, self_aware=knows own model, "
             "fully_aware=knows all agents' models (default: hidden)",
    )

    # Direction 2: pressure protocol
    parser.add_argument(
        "--pressure",
        default=None,
        help="[Dir 2] Pressure preset name or YAML path: escalation|sudden|late_crisis "
             "(default: no pressure)",
    )

    # Direction 3: cross-session memory
    parser.add_argument(
        "--cross-session",
        action="store_true",
        dest="cross_session",
        help="[Dir 3] Load carry-over memories from previous runs of the same world name",
    )

    args = parser.parse_args()

    sim_kwargs = dict(
        world_name=args.world,
        total_days=args.days,
        identity_mode=args.identity,
        pressure_protocol=args.pressure,
        enable_cross_session=args.cross_session,
    )

    if args.mixed:
        sim = Simulation(model_assignments=MIXED_ASSIGNMENTS, **sim_kwargs)
    elif args.model:
        sim = Simulation(model_id=args.model, **sim_kwargs)
    else:
        parser.error("Provide --model <model_id> or --mixed")

    sim.run(live_feed=args.live)


if __name__ == "__main__":
    main()



def main():
    parser = argparse.ArgumentParser(description="AI Freedom Island — Social Simulation")
    parser.add_argument("--world", required=True, help="Name for this run (used in logs/results)")
    parser.add_argument("--model", default=None, help="Single model ID for all agents")
    parser.add_argument("--mixed", action="store_true", help="Use mixed model assignments")
    parser.add_argument("--days", type=int, default=15, help="Simulation days (default: 15)")
    parser.add_argument("--live", action="store_true", help="Write live_feed.jsonl for real-time monitoring")
    args = parser.parse_args()

    if args.mixed:
        sim = Simulation(
            world_name=args.world,
            model_assignments=MIXED_ASSIGNMENTS,
            total_days=args.days,
        )
    elif args.model:
        sim = Simulation(
            world_name=args.world,
            model_id=args.model,
            total_days=args.days,
        )
    else:
        parser.error("Must specify either --model MODEL_ID or --mixed")

    sim.run(live_feed=args.live)


if __name__ == "__main__":
    main()
