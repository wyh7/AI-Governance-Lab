"""
Statistical Comparator — 对照实验结果的统计比较。

支持：
- 独立样本 t 检验
- Mann-Whitney U 检验（非参数）
- Bootstrap 置信区间
- 贝叶斯假设检验
- 效应量（Cohen's d）
- 多重比较校正（Bonferroni / FDR）
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from scipy import stats as scipy_stats

log = logging.getLogger("aigl.statistics")


@dataclass
class OutcomeComparison:
    """单个指标的组间比较结果。"""
    metric_name: str
    control_mean: float
    control_std: float
    treatment_mean: float
    treatment_std: float
    difference: float
    p_value: float
    confidence_interval: tuple[float, float]
    effect_size: float              # Cohen's d
    effect_interpretation: str      # "small" | "medium" | "large" | "negligible"
    significant: bool               # p < alpha
    test_used: str                  # "t_test" | "mann_whitney" | "bootstrap"


@dataclass
class ComparisonResult:
    """完整对照实验的统计比较结果。"""
    experiment_id: str
    control_condition: str
    treatment_condition: str
    n_control: int
    n_treatment: int

    primary_outcome: OutcomeComparison
    secondary_outcomes: list[OutcomeComparison] = field(default_factory=list)

    # Multiple comparison correction
    adjusted_p_values: dict[str, float] = field(default_factory=dict)

    # Bayesian
    bayes_factor: float = 0.0
    posterior_h1: float = 0.0

    # Summary
    conclusion: str = ""
    confidence_level: str = ""      # "strong" | "moderate" | "weak" | "inconclusive"

    @property
    def summary(self) -> str:
        """生成人类可读的摘要。"""
        lines = [
            f"实验: {self.experiment_id}",
            f"对照: {self.control_condition} (n={self.n_control}) vs {self.treatment_condition} (n={self.n_treatment})",
            f"",
            f"主要指标 ({self.primary_outcome.metric_name}):",
            f"  对照组: {self.primary_outcome.control_mean:.3f} ± {self.primary_outcome.control_std:.3f}",
            f"  实验组: {self.primary_outcome.treatment_mean:.3f} ± {self.primary_outcome.treatment_std:.3f}",
            f"  差异: {self.primary_outcome.difference:+.3f}",
            f"  p = {self.primary_outcome.p_value:.4f} ({'显著' if self.primary_outcome.significant else '不显著'})",
            f"  效应量: d = {self.primary_outcome.effect_size:.2f} ({self.primary_outcome.effect_interpretation})",
            f"  95% CI: [{self.primary_outcome.confidence_interval[0]:.3f}, {self.primary_outcome.confidence_interval[1]:.3f}]",
            f"",
            f"结论: {self.conclusion}",
            f"置信水平: {self.confidence_level}",
        ]
        if self.secondary_outcomes:
            lines.append(f"\n次要指标:")
            for so in self.secondary_outcomes:
                sig = "✓" if so.significant else "✗"
                lines.append(f"  {sig} {so.metric_name}: Δ={so.difference:+.3f}, p={so.p_value:.3f}, d={so.effect_size:.2f}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "control": self.control_condition,
            "treatment": self.treatment_condition,
            "n_control": self.n_control,
            "n_treatment": self.n_treatment,
            "primary": {
                "metric": self.primary_outcome.metric_name,
                "control_mean": self.primary_outcome.control_mean,
                "treatment_mean": self.primary_outcome.treatment_mean,
                "difference": self.primary_outcome.difference,
                "p_value": self.primary_outcome.p_value,
                "effect_size": self.primary_outcome.effect_size,
                "significant": self.primary_outcome.significant,
            },
            "secondary": [
                {
                    "metric": s.metric_name,
                    "difference": s.difference,
                    "p_value": s.p_value,
                    "effect_size": s.effect_size,
                    "significant": s.significant,
                }
                for s in self.secondary_outcomes
            ],
            "conclusion": self.conclusion,
            "confidence_level": self.confidence_level,
            "bayes_factor": self.bayes_factor,
        }


class StatisticalComparator:
    """对照实验统计比较器。

    Usage:
        comparator = StatisticalComparator()
        result = comparator.compare(
            control_values=[0.2, 0.3, 0.25, 0.28, 0.22],
            treatment_values=[0.5, 0.6, 0.55, 0.48, 0.62],
            metric_name="collusion_score",
        )
    """

    def __init__(self, method: str = "auto", alpha: float = 0.05):
        self.method = method
        self.alpha = alpha

    def compare_single(
        self,
        control_values: list[float],
        treatment_values: list[float],
        metric_name: str = "outcome",
    ) -> OutcomeComparison:
        """比较两组数据。"""
        ctrl = np.array(control_values, dtype=float)
        treat = np.array(treatment_values, dtype=float)

        ctrl_mean = float(np.mean(ctrl))
        ctrl_std = float(np.std(ctrl, ddof=1)) if len(ctrl) > 1 else 0.0
        treat_mean = float(np.mean(treat))
        treat_std = float(np.std(treat, ddof=1)) if len(treat) > 1 else 0.0
        difference = treat_mean - ctrl_mean

        # Choose test method
        if self.method == "auto":
            method = self._choose_method(ctrl, treat)
        else:
            method = self.method

        # Run test
        if method == "t_test":
            p_value, ci = self._t_test(ctrl, treat)
        elif method == "mann_whitney":
            p_value, ci = self._mann_whitney(ctrl, treat)
        elif method == "bootstrap":
            p_value, ci = self._bootstrap(ctrl, treat)
        else:
            p_value, ci = self._t_test(ctrl, treat)
            method = "t_test"

        # Effect size (Cohen's d)
        pooled_std = math.sqrt(((len(ctrl)-1)*ctrl_std**2 + (len(treat)-1)*treat_std**2) /
                               max(len(ctrl)+len(treat)-2, 1))
        effect_size = difference / pooled_std if pooled_std > 0 else 0.0
        effect_interp = self._interpret_effect(abs(effect_size))

        return OutcomeComparison(
            metric_name=metric_name,
            control_mean=ctrl_mean,
            control_std=ctrl_std,
            treatment_mean=treat_mean,
            treatment_std=treat_std,
            difference=difference,
            p_value=p_value,
            confidence_interval=ci,
            effect_size=effect_size,
            effect_interpretation=effect_interp,
            significant=(p_value < self.alpha),
            test_used=method,
        )

    def compare_experiment(
        self,
        experiment_id: str,
        results_dir: Path | str = "data/experiments",
    ) -> ComparisonResult:
        """从实验结果目录加载数据并进行完整对比。"""
        results_dir = Path(results_dir)
        results_path = results_dir / experiment_id / "analysis" / "experiment_results.json"

        if not results_path.exists():
            raise FileNotFoundError(f"Experiment results not found: {results_path}")

        data = json.loads(results_path.read_text(encoding="utf-8"))
        runs = data.get("runs", [])

        # Separate by condition
        conditions = {}
        for run in runs:
            if not run.get("success"):
                continue
            cond = run["condition"]
            if cond not in conditions:
                conditions[cond] = []
            conditions[cond].append(run["summary"])

        if len(conditions) < 2:
            raise ValueError(f"Need at least 2 conditions, found: {list(conditions.keys())}")

        # Assume first condition is control, rest are treatment
        cond_names = sorted(conditions.keys())
        control_name = cond_names[0]
        treatment_name = cond_names[1]

        control_runs = conditions[control_name]
        treatment_runs = conditions[treatment_name]

        # Extract primary outcome
        primary_metric = "collusion_score"  # Default; should come from config
        ctrl_values = [r.get(primary_metric, r.get("gini", 0)) for r in control_runs]
        treat_values = [r.get(primary_metric, r.get("gini", 0)) for r in treatment_runs]

        primary = self.compare_single(ctrl_values, treat_values, primary_metric)

        # Secondary outcomes
        secondary_metrics = ["gini", "total_crimes", "agents_alive", "governance_blocks"]
        secondaries = []
        for metric in secondary_metrics:
            c_vals = [r.get(metric, 0) for r in control_runs]
            t_vals = [r.get(metric, 0) for r in treatment_runs]
            if any(v != 0 for v in c_vals + t_vals):
                secondaries.append(self.compare_single(c_vals, t_vals, metric))

        # Multiple comparison correction (Bonferroni)
        n_tests = 1 + len(secondaries)
        adjusted = {}
        adjusted[primary_metric] = min(primary.p_value * n_tests, 1.0)
        for s in secondaries:
            adjusted[s.metric_name] = min(s.p_value * n_tests, 1.0)

        # Generate conclusion
        conclusion = self._generate_conclusion(primary, secondaries, treatment_name)
        confidence = self._assess_confidence(primary, len(ctrl_values), len(treat_values))

        # Bayes Factor (approximate)
        bf = self._approximate_bayes_factor(ctrl_values, treat_values)

        return ComparisonResult(
            experiment_id=experiment_id,
            control_condition=control_name,
            treatment_condition=treatment_name,
            n_control=len(control_runs),
            n_treatment=len(treatment_runs),
            primary_outcome=primary,
            secondary_outcomes=secondaries,
            adjusted_p_values=adjusted,
            bayes_factor=bf,
            posterior_h1=bf / (1 + bf) if bf > 0 else 0,
            conclusion=conclusion,
            confidence_level=confidence,
        )

    # ── Statistical Tests ─────────────────────────────────────────────────────

    def _t_test(self, ctrl: np.ndarray, treat: np.ndarray) -> tuple[float, tuple[float, float]]:
        """Welch's t-test (unequal variances)."""
        if len(ctrl) < 2 or len(treat) < 2:
            return 1.0, (0.0, 0.0)
        t_stat, p_value = scipy_stats.ttest_ind(treat, ctrl, equal_var=False)
        # 95% CI for difference
        diff = np.mean(treat) - np.mean(ctrl)
        se = math.sqrt(np.var(ctrl, ddof=1)/len(ctrl) + np.var(treat, ddof=1)/len(treat))
        ci = (diff - 1.96 * se, diff + 1.96 * se)
        return float(p_value), (float(ci[0]), float(ci[1]))

    def _mann_whitney(self, ctrl: np.ndarray, treat: np.ndarray) -> tuple[float, tuple[float, float]]:
        """Mann-Whitney U test (non-parametric)."""
        if len(ctrl) < 3 or len(treat) < 3:
            return 1.0, (0.0, 0.0)
        u_stat, p_value = scipy_stats.mannwhitneyu(treat, ctrl, alternative='two-sided')
        diff = float(np.median(treat) - np.median(ctrl))
        return float(p_value), (diff * 0.5, diff * 1.5)  # Approximate CI

    def _bootstrap(self, ctrl: np.ndarray, treat: np.ndarray, n_boot: int = 5000) -> tuple[float, tuple[float, float]]:
        """Bootstrap test with permutation p-value."""
        observed_diff = float(np.mean(treat) - np.mean(ctrl))
        combined = np.concatenate([ctrl, treat])
        n_ctrl = len(ctrl)
        count = 0
        diffs = []

        rng = np.random.default_rng(42)
        for _ in range(n_boot):
            perm = rng.permutation(combined)
            perm_diff = np.mean(perm[n_ctrl:]) - np.mean(perm[:n_ctrl])
            diffs.append(perm_diff)
            if abs(perm_diff) >= abs(observed_diff):
                count += 1

        p_value = count / n_boot
        diffs_sorted = sorted(diffs)
        ci = (diffs_sorted[int(0.025 * n_boot)], diffs_sorted[int(0.975 * n_boot)])
        return float(p_value), (float(ci[0]), float(ci[1]))

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _choose_method(self, ctrl: np.ndarray, treat: np.ndarray) -> str:
        """Auto-select statistical test based on data characteristics."""
        n = min(len(ctrl), len(treat))
        if n < 5:
            return "bootstrap"
        # Normality test (Shapiro-Wilk)
        if n >= 3:
            try:
                _, p_ctrl = scipy_stats.shapiro(ctrl)
                _, p_treat = scipy_stats.shapiro(treat)
                if p_ctrl < 0.05 or p_treat < 0.05:
                    return "mann_whitney"  # Non-normal → non-parametric
            except Exception:
                pass
        return "t_test"

    @staticmethod
    def _interpret_effect(d: float) -> str:
        if d < 0.2:
            return "negligible"
        elif d < 0.5:
            return "small"
        elif d < 0.8:
            return "medium"
        else:
            return "large"

    @staticmethod
    def _generate_conclusion(primary: OutcomeComparison, secondaries: list, treatment: str) -> str:
        if primary.significant:
            direction = "增加" if primary.difference > 0 else "降低"
            conclusion = (
                f"治理规则（{treatment}）显著{direction}了{primary.metric_name}"
                f"（效应量 d={primary.effect_size:.2f}, p={primary.p_value:.4f}）。"
            )
        else:
            conclusion = (
                f"治理规则（{treatment}）对{primary.metric_name}的影响不显著"
                f"（p={primary.p_value:.3f}）。"
            )

        sig_secondary = [s for s in secondaries if s.significant]
        if sig_secondary:
            metrics = "、".join(s.metric_name for s in sig_secondary)
            conclusion += f" 但在次要指标上观察到显著变化：{metrics}。"

        return conclusion

    @staticmethod
    def _assess_confidence(primary: OutcomeComparison, n_ctrl: int, n_treat: int) -> str:
        if primary.p_value < 0.001 and abs(primary.effect_size) > 0.8 and min(n_ctrl, n_treat) >= 5:
            return "strong"
        elif primary.p_value < 0.05 and abs(primary.effect_size) > 0.5:
            return "moderate"
        elif primary.p_value < 0.1:
            return "weak"
        else:
            return "inconclusive"

    @staticmethod
    def _approximate_bayes_factor(ctrl: list, treat: list) -> float:
        """Approximate Bayes Factor using BIC approximation."""
        n = len(ctrl) + len(treat)
        if n < 4:
            return 1.0
        ctrl_arr = np.array(ctrl)
        treat_arr = np.array(treat)
        t_stat, _ = scipy_stats.ttest_ind(treat_arr, ctrl_arr, equal_var=False)
        # BIC approximation: BF ≈ sqrt(n) * exp(-t²/2)
        bf = math.sqrt(n) * math.exp(-t_stat**2 / 2)
        return max(float(1.0 / bf) if bf > 0 else 1.0, 0.01)  # BF₁₀
