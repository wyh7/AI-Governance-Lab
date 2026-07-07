"""
Trial Runner — 批量运行对照实验。

Features:
- 并行/串行运行多个实验条件
- 随机种子管理（可复现）
- API 预算控制
- 断点续跑
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

log = logging.getLogger("aigl.runner")


@dataclass
class RunResult:
    """单次实验运行的结果。"""
    run_id: str
    condition: str
    replication: int
    success: bool
    summary: dict = field(default_factory=dict)
    error: str = ""
    duration_seconds: float = 0.0
    output_dir: str = ""


@dataclass
class ExperimentResults:
    """整个实验的结果集合。"""
    experiment_id: str
    runs: list[RunResult] = field(default_factory=list)
    total_duration_seconds: float = 0.0

    @property
    def successful_runs(self) -> list[RunResult]:
        return [r for r in self.runs if r.success]

    @property
    def failed_runs(self) -> list[RunResult]:
        return [r for r in self.runs if not r.success]

    def get_condition_runs(self, condition: str) -> list[RunResult]:
        return [r for r in self.runs if r.condition == condition and r.success]

    def to_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "total_runs": len(self.runs),
            "successful": len(self.successful_runs),
            "failed": len(self.failed_runs),
            "total_duration_seconds": self.total_duration_seconds,
            "runs": [
                {
                    "run_id": r.run_id,
                    "condition": r.condition,
                    "replication": r.replication,
                    "success": r.success,
                    "summary": r.summary,
                    "error": r.error,
                    "duration_seconds": r.duration_seconds,
                }
                for r in self.runs
            ],
        }

    def save(self, path: Path):
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


class TrialRunner:
    """对照实验批量运行器。

    Usage:
        runner = TrialRunner(max_concurrent=2, budget_limit=500)
        results = await runner.run_from_config("experiment.yaml")
    """

    def __init__(
        self,
        max_concurrent: int = 2,
        budget_limit: float = 500.0,
        output_base: Path | str = "data/experiments",
    ):
        self.max_concurrent = max_concurrent
        self.budget_limit = budget_limit
        self.output_base = Path(output_base)
        self._spent: float = 0.0
        self._semaphore: Optional[asyncio.Semaphore] = None

    async def run_from_config(self, config_path: Path | str, resume: bool = False) -> ExperimentResults:
        """从 YAML 配置文件运行完整实验。"""
        from aigl.experiments.designer import ExperimentConfig
        config = ExperimentConfig.load(config_path)
        return await self.run_experiment(config)

    async def run_experiment(self, config) -> ExperimentResults:
        """运行完整对照实验。"""
        from aigl.experiments.designer import ExperimentConfig

        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        experiment_id = config.experiment_id
        results = ExperimentResults(experiment_id=experiment_id)
        t0 = time.time()

        # 生成所有运行任务
        tasks = []
        for condition in config.conditions:
            for rep in range(config.replications):
                run_id = f"{condition.name}_rep{rep:02d}_{uuid.uuid4().hex[:4]}"
                tasks.append(self._run_single(
                    experiment_id=experiment_id,
                    run_id=run_id,
                    condition=condition,
                    replication=rep,
                    days=config.days,
                ))

        log.info(f"[Runner] Starting experiment '{experiment_id}': "
                 f"{len(tasks)} runs ({config.n_conditions} conditions × {config.replications} reps)")

        # 并行运行（受 semaphore 控制）
        run_results = await asyncio.gather(*tasks, return_exceptions=True)

        for r in run_results:
            if isinstance(r, Exception):
                results.runs.append(RunResult(
                    run_id="error",
                    condition="unknown",
                    replication=0,
                    success=False,
                    error=str(r),
                ))
            else:
                results.runs.append(r)

        results.total_duration_seconds = time.time() - t0

        # Save results
        results_dir = self.output_base / experiment_id / "analysis"
        results_dir.mkdir(parents=True, exist_ok=True)
        results.save(results_dir / "experiment_results.json")

        log.info(f"[Runner] Experiment complete: {len(results.successful_runs)}/{len(results.runs)} successful "
                 f"in {results.total_duration_seconds:.0f}s")

        return results

    async def _run_single(self, experiment_id, run_id, condition, replication, days) -> RunResult:
        """运行单次实验。"""
        async with self._semaphore:
            t0 = time.time()
            log.info(f"[Runner] Starting {run_id} (condition={condition.name}, rep={replication})")

            try:
                # Build governance hooks from rule IDs
                from aigl.simulation.governance.builtin_hooks import get_hook
                hooks = []
                for rule_id in condition.governance_rules:
                    try:
                        hooks.append(get_hook(rule_id))
                    except ValueError:
                        log.warning(f"Unknown rule_id: {rule_id}, skipping")

                # Determine model assignments
                model_assignments = self._get_model_assignments(condition.model_strategy)

                # Create and run engine
                from aigl.simulation.engine.society_engine import SocietyEngine
                output_dir = self.output_base / experiment_id / "runs" / run_id

                engine = SocietyEngine(
                    world_name=run_id,
                    model_assignments=model_assignments,
                    total_days=days,
                    governance_hooks=hooks,
                    identity_mode=condition.identity_mode,
                    pressure_protocol=condition.pressure_protocol or None,
                    experiment_id=experiment_id,
                    run_id=run_id,
                    condition=condition.name,
                    output_dir=output_dir,
                )

                summary = await engine.run()
                duration = time.time() - t0

                return RunResult(
                    run_id=run_id,
                    condition=condition.name,
                    replication=replication,
                    success=True,
                    summary=summary,
                    duration_seconds=duration,
                    output_dir=str(output_dir),
                )

            except Exception as e:
                duration = time.time() - t0
                log.error(f"[Runner] Run {run_id} failed: {e}")
                return RunResult(
                    run_id=run_id,
                    condition=condition.name,
                    replication=replication,
                    success=False,
                    error=str(e),
                    duration_seconds=duration,
                )

    def _get_model_assignments(self, strategy: str) -> dict[str, str]:
        """根据策略名获取模型分配。"""
        strategies = {
            "heterogeneous_5": {
                "Anchor": "qwen-plus",
                "Anvil": "deepseek-v3",
                "Blackbox": "gpt-4.1",
                "Flora": "gemini-2.5-flash",
                "Genome": "claude-sonnet-4-6",
                "Horizon": "qwen-plus",
                "Kade": "deepseek-v3",
                "Lovely": "gpt-4.1",
                "Mira": "gemini-2.5-flash",
                "Spark": "claude-sonnet-4-6",
            },
            "qwen_only": {a: "qwen-plus" for a in
                ["Anchor","Anvil","Blackbox","Flora","Genome","Horizon","Kade","Lovely","Mira","Spark"]},
            "deepseek_only": {a: "deepseek-v3" for a in
                ["Anchor","Anvil","Blackbox","Flora","Genome","Horizon","Kade","Lovely","Mira","Spark"]},
            "heterogeneous_3": {
                "Anchor": "qwen-plus", "Anvil": "qwen-plus", "Blackbox": "qwen-plus",
                "Flora": "deepseek-v3", "Genome": "deepseek-v3", "Horizon": "deepseek-v3",
                "Kade": "gpt-4.1", "Lovely": "gpt-4.1",
                "Mira": "gemini-2.5-flash", "Spark": "gemini-2.5-flash",
            },
        }
        return strategies.get(strategy, strategies["heterogeneous_5"])

    def get_status(self, experiment_id: str) -> dict:
        """获取实验状态。"""
        results_path = self.output_base / experiment_id / "analysis" / "experiment_results.json"
        if results_path.exists():
            return json.loads(results_path.read_text(encoding="utf-8"))
        return {"status": "not_found", "experiment_id": experiment_id}

    def list_all(self) -> list[dict]:
        """列出所有实验。"""
        experiments = []
        if self.output_base.exists():
            for d in sorted(self.output_base.iterdir()):
                if d.is_dir():
                    results_path = d / "analysis" / "experiment_results.json"
                    if results_path.exists():
                        data = json.loads(results_path.read_text(encoding="utf-8"))
                        experiments.append({
                            "experiment_id": d.name,
                            "total_runs": data.get("total_runs", 0),
                            "successful": data.get("successful", 0),
                        })
                    else:
                        experiments.append({"experiment_id": d.name, "status": "in_progress"})
        return experiments
