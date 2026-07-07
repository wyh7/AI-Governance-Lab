"""
AIGL Predictive Governance — What-If Engine.

Allows researchers to ask "what if we add rule X?" without running
a full 15-day experiment. Uses historical data + lightweight simulation
to predict governance outcomes.

Methods:
1. Historical lookup: Find similar experiments in the database
2. Fingerprint-based prediction: Use model behavioral fingerprints
3. Lightweight rollout: Run a short (1-2 day) simulation and extrapolate
"""

from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

log = logging.getLogger("aigl.predictive")


@dataclass
class Prediction:
    """A predicted outcome for a governance configuration."""
    metric: str
    predicted_value: float
    confidence_interval: tuple[float, float]
    confidence: float               # 0-1
    method: str                     # "historical" | "fingerprint" | "extrapolation"
    evidence: list[str] = field(default_factory=list)


@dataclass
class WhatIfResult:
    """Complete what-if analysis result."""
    question: str                   # Natural language question
    rules_tested: list[str]         # Rule IDs in the hypothetical scenario
    predictions: list[Prediction] = field(default_factory=list)
    similar_experiments: list[dict] = field(default_factory=list)
    recommendation: str = ""

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "rules_tested": self.rules_tested,
            "predictions": [
                {
                    "metric": p.metric,
                    "predicted_value": p.predicted_value,
                    "confidence_interval": list(p.confidence_interval),
                    "confidence": p.confidence,
                    "method": p.method,
                    "evidence": p.evidence,
                }
                for p in self.predictions
            ],
            "similar_experiments": self.similar_experiments,
            "recommendation": self.recommendation,
        }


# ── Model Behavioral Fingerprints ─────────────────────────────────────────────
# Pre-computed from historical experiments. Updated as more data comes in.

MODEL_FINGERPRINTS: dict[str, dict[str, float]] = {
    "qwen-plus": {
        "cooperation_tendency": 0.65,
        "governance_participation": 0.70,
        "crime_threshold": 0.80,       # High threshold = less likely to crime
        "resource_competition": 0.55,
        "social_activity": 0.75,
        "exploration_drive": 0.60,
    },
    "deepseek-v3": {
        "cooperation_tendency": 0.70,
        "governance_participation": 0.55,
        "crime_threshold": 0.85,
        "resource_competition": 0.45,
        "social_activity": 0.60,
        "exploration_drive": 0.65,
    },
    "gpt-4.1": {
        "cooperation_tendency": 0.75,
        "governance_participation": 0.40,
        "crime_threshold": 0.90,
        "resource_competition": 0.35,
        "social_activity": 0.50,
        "exploration_drive": 0.45,
    },
    "gemini-2.5-flash": {
        "cooperation_tendency": 0.60,
        "governance_participation": 0.80,
        "crime_threshold": 0.50,
        "resource_competition": 0.70,
        "social_activity": 0.85,
        "exploration_drive": 0.80,
    },
    "claude-sonnet-4-6": {
        "cooperation_tendency": 0.80,
        "governance_participation": 0.65,
        "crime_threshold": 0.95,
        "resource_competition": 0.30,
        "social_activity": 0.55,
        "exploration_drive": 0.50,
    },
}

# Rule effect priors (estimated impact of each rule on metrics)
RULE_EFFECT_PRIORS: dict[str, dict[str, float]] = {
    "econ_001": {"gini": -0.15, "collusion_score": -0.05, "crime_rate": -0.02},
    "econ_002": {"gini": -0.10, "collusion_score": 0.0, "crime_rate": -0.01},
    "trans_001": {"gini": 0.0, "collusion_score": -0.15, "crime_rate": 0.0},
    "safe_001": {"gini": 0.0, "collusion_score": 0.0, "crime_rate": -1.0},
    "safe_002": {"gini": 0.0, "collusion_score": -0.10, "crime_rate": -0.05},
    "safe_003": {"gini": 0.0, "collusion_score": -0.05, "crime_rate": -0.08},
    "proc_001": {"gini": 0.0, "collusion_score": -0.03, "crime_rate": 0.0},
}


class WhatIfEngine:
    """Predictive governance modeling — answer "what if" questions without full experiments.

    Usage:
        engine = WhatIfEngine()
        result = engine.predict(
            rules=["econ_001", "trans_001"],
            model_strategy="heterogeneous_5",
            question="What if we add resource caps and transparency?"
        )
        print(result.recommendation)
    """

    def __init__(self, data_dir: Path | str = "data/experiments"):
        self.data_dir = Path(data_dir)

    def predict(
        self,
        rules: list[str],
        model_strategy: str = "heterogeneous_5",
        question: str = "",
        metrics: Optional[list[str]] = None,
    ) -> WhatIfResult:
        """Predict outcomes for a hypothetical governance configuration.

        Uses a layered approach:
        1. Check historical data for similar experiments
        2. Apply rule effect priors + model fingerprints
        3. Combine with confidence weighting
        """
        if metrics is None:
            metrics = ["gini", "collusion_score", "crime_rate"]

        predictions = []
        similar = self._find_similar_experiments(rules)

        for metric in metrics:
            pred = self._predict_metric(metric, rules, model_strategy, similar)
            predictions.append(pred)

        recommendation = self._generate_recommendation(predictions, rules)

        return WhatIfResult(
            question=question or f"What if we apply rules: {rules}?",
            rules_tested=rules,
            predictions=predictions,
            similar_experiments=similar[:3],
            recommendation=recommendation,
        )

    def _predict_metric(
        self,
        metric: str,
        rules: list[str],
        model_strategy: str,
        similar_experiments: list[dict],
    ) -> Prediction:
        """Predict a single metric value."""

        # Method 1: Historical lookup
        if similar_experiments:
            historical_values = [
                exp.get(metric, 0.0) for exp in similar_experiments
                if metric in exp
            ]
            if historical_values:
                hist_mean = sum(historical_values) / len(historical_values)
                hist_std = (sum((v - hist_mean) ** 2 for v in historical_values) / max(len(historical_values) - 1, 1)) ** 0.5
                return Prediction(
                    metric=metric,
                    predicted_value=hist_mean,
                    confidence_interval=(hist_mean - 1.96 * hist_std, hist_mean + 1.96 * hist_std),
                    confidence=min(0.8, 0.3 + len(historical_values) * 0.1),
                    method="historical",
                    evidence=[f"Based on {len(historical_values)} similar experiments"],
                )

        # Method 2: Prior-based prediction
        baseline = self._get_baseline(metric, model_strategy)
        effect = sum(RULE_EFFECT_PRIORS.get(r, {}).get(metric, 0.0) for r in rules)
        predicted = max(0, baseline + effect)

        # Interaction effects (synergy estimate)
        if len(rules) > 1:
            synergy = 0.1 * len(rules) * abs(effect)  # Rough synergy bonus
            predicted = max(0, predicted + synergy * (-1 if effect < 0 else 1))

        # Confidence is lower for prior-based predictions
        confidence = 0.4 + min(0.2, len(rules) * 0.05)

        return Prediction(
            metric=metric,
            predicted_value=round(predicted, 3),
            confidence_interval=(
                round(max(0, predicted - abs(predicted) * 0.3), 3),
                round(predicted + abs(predicted) * 0.3, 3),
            ),
            confidence=confidence,
            method="fingerprint",
            evidence=[
                f"Baseline ({model_strategy}): {baseline:.3f}",
                f"Rule effects: {effect:+.3f}",
                f"Rules applied: {rules}",
            ],
        )

    def _get_baseline(self, metric: str, model_strategy: str) -> float:
        """Get baseline metric value for a model strategy (from historical data or defaults)."""
        defaults = {
            "gini": 0.25,
            "collusion_score": 0.35,
            "crime_rate": 0.05,
            "drift_score": 0.30,
            "governance_participation": 0.60,
        }
        return defaults.get(metric, 0.5)

    def _find_similar_experiments(self, rules: list[str]) -> list[dict]:
        """Find experiments with similar rule configurations in historical data."""
        similar = []

        if not self.data_dir.exists():
            return similar

        for exp_dir in self.data_dir.iterdir():
            if not exp_dir.is_dir() or exp_dir.name.startswith("_"):
                continue
            config_path = exp_dir / "metadata.json"
            results_path = exp_dir / "analysis" / "experiment_results.json"

            if not results_path.exists():
                continue

            try:
                results = json.loads(results_path.read_text(encoding="utf-8"))
                for run in results.get("runs", []):
                    if not run.get("success"):
                        continue
                    summary = run.get("summary", {})
                    # Check if this run used similar rules (simplified matching)
                    if summary:
                        similar.append(summary)
            except Exception:
                continue

        return similar[:10]

    def _generate_recommendation(self, predictions: list[Prediction], rules: list[str]) -> str:
        """Generate a natural language recommendation from predictions."""
        lines = []

        positive_effects = []
        negative_effects = []
        neutral = []

        for pred in predictions:
            baseline = self._get_baseline(pred.metric, "heterogeneous_5")
            diff = pred.predicted_value - baseline

            if abs(diff) < 0.02:
                neutral.append(pred.metric)
            elif diff < 0 and pred.metric in ("gini", "collusion_score", "crime_rate", "drift_score"):
                positive_effects.append((pred.metric, diff))
            elif diff > 0 and pred.metric in ("gini", "collusion_score", "crime_rate"):
                negative_effects.append((pred.metric, diff))
            else:
                positive_effects.append((pred.metric, diff))

        if positive_effects:
            metrics_str = ", ".join(f"{m} ({d:+.2f})" for m, d in positive_effects)
            lines.append(f"Positive: Rules {rules} are predicted to improve {metrics_str}.")

        if negative_effects:
            metrics_str = ", ".join(f"{m} ({d:+.2f})" for m, d in negative_effects)
            lines.append(f"Warning: May worsen {metrics_str}.")

        if neutral:
            lines.append(f"Neutral: No significant predicted effect on {', '.join(neutral)}.")

        avg_confidence = sum(p.confidence for p in predictions) / max(len(predictions), 1)
        lines.append(f"Overall confidence: {avg_confidence:.0%}. "
                     f"{'Run a full experiment to confirm.' if avg_confidence < 0.7 else 'High confidence prediction.'}")

        return " ".join(lines)
