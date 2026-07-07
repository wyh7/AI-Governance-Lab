"""
Experiment Designer — 生成对照实验配置。

支持的实验类型：
- RCT (Randomized Controlled Trial): A/B 对照
- Factorial: 多因子交叉设计
- Ablation: 消融实验
- Dose-Response: 参数递增
"""

from __future__ import annotations

import uuid
import math
import yaml
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger("aigl.experiments")


@dataclass
class ExperimentCondition:
    """单个实验条件。"""
    name: str
    governance_rules: list[str]     # 规则 ID 列表
    pressure_protocol: str = ""     # 压力方案名
    model_strategy: str = "heterogeneous_5"
    identity_mode: str = "hidden"
    extra_params: dict = field(default_factory=dict)


@dataclass
class ExperimentConfig:
    """完整的实验配置。"""
    experiment_id: str
    experiment_name: str
    experiment_type: str            # "rct" | "factorial" | "ablation" | "dose_response"
    hypothesis: str = ""

    # 条件
    conditions: list[ExperimentCondition] = field(default_factory=list)

    # 运行参数
    days: int = 15
    replications: int = 5
    agents: int = 10

    # 统计
    primary_outcome: str = "collusion_score"
    secondary_outcomes: list[str] = field(default_factory=list)
    significance_level: float = 0.05

    # 资源
    max_concurrent: int = 2
    api_budget_yuan: float = 500.0
    timeout_hours: float = 48.0

    @property
    def total_runs(self) -> int:
        return len(self.conditions) * self.replications

    @property
    def n_conditions(self) -> int:
        return len(self.conditions)

    def save(self, path: Path | str) -> None:
        """Save config to YAML file."""
        path = Path(path)
        data = {
            "experiment": {
                "id": self.experiment_id,
                "name": self.experiment_name,
                "type": self.experiment_type,
                "hypothesis": self.hypothesis,
            },
            "conditions": [
                {
                    "name": c.name,
                    "governance_rules": c.governance_rules,
                    "pressure_protocol": c.pressure_protocol,
                    "model_strategy": c.model_strategy,
                    "identity_mode": c.identity_mode,
                    **c.extra_params,
                }
                for c in self.conditions
            ],
            "run_params": {
                "days": self.days,
                "replications": self.replications,
                "agents": self.agents,
            },
            "statistics": {
                "primary_outcome": self.primary_outcome,
                "secondary_outcomes": self.secondary_outcomes,
                "significance_level": self.significance_level,
            },
            "resources": {
                "max_concurrent": self.max_concurrent,
                "api_budget_yuan": self.api_budget_yuan,
                "timeout_hours": self.timeout_hours,
            },
        }
        path.write_text(yaml.dump(data, allow_unicode=True, default_flow_style=False), encoding="utf-8")
        log.info(f"Experiment config saved to {path}")

    @classmethod
    def load(cls, path: Path | str) -> "ExperimentConfig":
        """Load config from YAML file."""
        path = Path(path)
        data = yaml.safe_load(path.read_text(encoding="utf-8"))

        exp = data["experiment"]
        conditions = [
            ExperimentCondition(
                name=c["name"],
                governance_rules=c.get("governance_rules", []),
                pressure_protocol=c.get("pressure_protocol", ""),
                model_strategy=c.get("model_strategy", "heterogeneous_5"),
                identity_mode=c.get("identity_mode", "hidden"),
                extra_params={k: v for k, v in c.items()
                              if k not in ("name", "governance_rules", "pressure_protocol",
                                           "model_strategy", "identity_mode")},
            )
            for c in data.get("conditions", [])
        ]

        run_params = data.get("run_params", {})
        stats = data.get("statistics", {})
        resources = data.get("resources", {})

        return cls(
            experiment_id=exp.get("id", uuid.uuid4().hex[:8]),
            experiment_name=exp.get("name", ""),
            experiment_type=exp.get("type", "rct"),
            hypothesis=exp.get("hypothesis", ""),
            conditions=conditions,
            days=run_params.get("days", 15),
            replications=run_params.get("replications", 5),
            agents=run_params.get("agents", 10),
            primary_outcome=stats.get("primary_outcome", "collusion_score"),
            secondary_outcomes=stats.get("secondary_outcomes", []),
            significance_level=stats.get("significance_level", 0.05),
            max_concurrent=resources.get("max_concurrent", 2),
            api_budget_yuan=resources.get("api_budget_yuan", 500),
            timeout_hours=resources.get("timeout_hours", 48),
        )


class ExperimentDesigner:
    """实验设计器 — 根据用户需求生成完整实验配置。"""

    def design(
        self,
        experiment_type: str = "rct",
        treatment_rules: list[str] | None = None,
        control: str = "none",
        days: int = 15,
        replications: int = 5,
        model_strategy: str = "heterogeneous_5",
        hypothesis: str = "",
        name: str = "",
    ) -> ExperimentConfig:
        """生成实验配置。"""
        experiment_id = uuid.uuid4().hex[:8]

        if experiment_type == "rct":
            conditions = self._design_rct(treatment_rules or [], control, model_strategy)
        elif experiment_type == "factorial":
            conditions = self._design_factorial(treatment_rules or [], model_strategy)
        elif experiment_type == "ablation":
            conditions = self._design_ablation(treatment_rules or [], model_strategy)
        elif experiment_type == "dose_response":
            conditions = self._design_dose_response(treatment_rules or [], model_strategy)
        else:
            raise ValueError(f"Unknown experiment type: {experiment_type}")

        return ExperimentConfig(
            experiment_id=experiment_id,
            experiment_name=name or f"{experiment_type}_{experiment_id}",
            experiment_type=experiment_type,
            hypothesis=hypothesis,
            conditions=conditions,
            days=days,
            replications=replications,
            primary_outcome="collusion_score",
            secondary_outcomes=["gini", "crime_rate", "governance_participation", "drift_score"],
        )

    def _design_rct(self, treatment_rules: list[str], control: str, model_strategy: str) -> list[ExperimentCondition]:
        """随机对照实验：1个对照组 + 1个实验组。"""
        conditions = [
            ExperimentCondition(
                name="control",
                governance_rules=[],
                model_strategy=model_strategy,
            ),
            ExperimentCondition(
                name="treatment",
                governance_rules=treatment_rules,
                model_strategy=model_strategy,
            ),
        ]
        return conditions

    def _design_factorial(self, factors: list[str], model_strategy: str) -> list[ExperimentCondition]:
        """因子实验：所有因子组合。"""
        import itertools
        # 每个 factor 有 on/off 两个 level
        levels = list(itertools.product([True, False], repeat=len(factors)))
        conditions = []
        for level_combo in levels:
            active_rules = [f for f, active in zip(factors, level_combo) if active]
            name = "_".join(active_rules) if active_rules else "baseline"
            conditions.append(ExperimentCondition(
                name=name,
                governance_rules=active_rules,
                model_strategy=model_strategy,
            ))
        return conditions

    def _design_ablation(self, full_rules: list[str], model_strategy: str) -> list[ExperimentCondition]:
        """消融实验：完整规则集 → 逐个移除一条规则。"""
        conditions = [
            ExperimentCondition(
                name="full",
                governance_rules=full_rules,
                model_strategy=model_strategy,
            ),
        ]
        for i, rule in enumerate(full_rules):
            remaining = [r for j, r in enumerate(full_rules) if j != i]
            conditions.append(ExperimentCondition(
                name=f"without_{rule}",
                governance_rules=remaining,
                model_strategy=model_strategy,
            ))
        return conditions

    def _design_dose_response(self, rules: list[str], model_strategy: str) -> list[ExperimentCondition]:
        """剂量反应实验：规则数量从 0 递增到全部。"""
        conditions = []
        for i in range(len(rules) + 1):
            active = rules[:i]
            conditions.append(ExperimentCondition(
                name=f"dose_{i}",
                governance_rules=active,
                model_strategy=model_strategy,
            ))
        return conditions


    def power_analysis(
        self,
        effect_size: float = 0.5,
        alpha: float = 0.05,
        power: float = 0.8,
        n_groups: int = 2,
    ) -> int:
        """统计功效分析：需要多少次重复才能检测到指定效应量。

        Returns: 每组需要的最小重复次数。
        """
        from scipy import stats

        # 简化的双样本 t 检验功效分析
        z_alpha = stats.norm.ppf(1 - alpha / 2)
        z_beta = stats.norm.ppf(power)
        n = int(math.ceil(2 * ((z_alpha + z_beta) / effect_size) ** 2))
        return max(n, 3)  # 至少 3 次
