"""
AS2 Adapter — 将 AgentSociety² 的接口适配到 AIGL SocietyEngine。

让 AIGL 可以选择用 AS2 作为仿真后端，而不只是 AFI。
AS2 提供：工业级 Ray 并行、OTel trace、持久记忆、技能系统。
AIGL 提供：治理 Hook、对照实验、统计比较、因果归因。

Usage:
    engine = SocietyEngine(
        world_name="gov_test",
        backend="as2",                    # ← 使用 AS2 后端
        model_id="qwen-plus",
        total_days=3,
        governance_hooks=[ResourceConcentrationCap()],
    )
    summary = await engine.run()
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.as2_adapter")


@dataclass
class AS2Config:
    """AgentSociety² 运行配置。"""
    api_key: str = ""
    api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    model: str = "qwen-plus"
    num_agents: int = 5
    num_steps: int = 3
    tick_seconds: int = 3600
    ray_object_store_mb: int = 200
    replay_enabled: bool = False

    @classmethod
    def from_env(cls) -> "AS2Config":
        """从环境变量加载 AS2 配置。"""
        return cls(
            api_key=os.environ.get("AGENTSOCIETY_LLM_API_KEY",
                                   os.environ.get("BAILIAN_API_KEY", "")),
            api_base=os.environ.get("AGENTSOCIETY_LLM_API_BASE",
                                    "https://dashscope.aliyuncs.com/compatible-mode/v1"),
            model=os.environ.get("AGENTSOCIETY_LLM_MODEL", "qwen-plus"),
        )


class AS2Adapter:
    """AgentSociety² 仿真后端适配器。

    将 AS2 的 CLI/Python API 包装成 AIGL SocietyEngine 兼容的接口。

    核心职责：
    1. 生成 AS2 的 init_config.json 和 steps.yaml
    2. 调用 AS2 CLI 运行仿真
    3. 收集 AS2 输出（trace、agent state、episodes）
    4. 转换为 AIGL 格式（TraceSpan、AWI snapshot）
    """

    def __init__(
        self,
        config: Optional[AS2Config] = None,
        output_dir: Optional[Path] = None,
    ):
        self.config = config or AS2Config.from_env()
        self.output_dir = output_dir or Path("data/as2_runs") / uuid.uuid4().hex[:8]
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._run_dir: Optional[Path] = None

    def generate_config(
        self,
        agent_profiles: list[dict],
        model_assignments: Optional[dict[str, str]] = None,
        num_steps: int = 3,
        tick_seconds: int = 3600,
    ) -> tuple[Path, Path]:
        """生成 AS2 的 init_config.json 和 steps.yaml。

        Args:
            agent_profiles: [{name, role, personality}, ...]
            model_assignments: {name: model_id} (AS2 目前不支持 per-agent model,
                              所以只用第一个模型作为全局模型)
            num_steps: 仿真步数
            tick_seconds: 每步时长（秒）

        Returns:
            (init_config_path, steps_path)
        """
        init_dir = self.output_dir / "init"
        init_dir.mkdir(parents=True, exist_ok=True)

        # Build agent specs
        agents = []
        agent_pairs = []
        for i, profile in enumerate(agent_profiles, 1):
            agents.append({
                "agent_id": i,
                "agent_type": "PersonAgent",
                "kwargs": {
                    "id": i,
                    "profile": {
                        "name": profile.get("name", f"Agent_{i}"),
                        "role": profile.get("role", ""),
                        "personality": profile.get("personality", ""),
                    },
                    "max_react_turns": 6,
                },
            })
            agent_pairs.append([i, profile.get("name", f"Agent_{i}")])

        # init_config.json
        init_config = {
            "env_modules": [
                {
                    "module_type": "SimpleSocialSpace",
                    "kwargs": {
                        "agent_id_name_pairs": agent_pairs,
                    },
                }
            ],
            "agents": agents,
            "codegen_router": {"final_summary_enabled": False},
        }

        config_path = init_dir / "init_config.json"
        config_path.write_text(json.dumps(init_config, ensure_ascii=False, indent=2), encoding="utf-8")

        # steps.yaml
        import yaml
        steps_config = {
            "start_t": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "steps": [
                {
                    "type": "run",
                    "num_steps": num_steps,
                    "tick": tick_seconds,
                }
            ],
        }
        steps_path = init_dir / "steps.yaml"
        steps_path.write_text(yaml.dump(steps_config, allow_unicode=True), encoding="utf-8")

        log.info(f"[AS2] Config generated: {config_path}, {steps_path}")
        return config_path, steps_path

    async def run(
        self,
        config_path: Path,
        steps_path: Path,
        experiment_id: str = "",
    ) -> dict:
        """运行 AS2 仿真（通过 Python API 或 CLI wrapper）。

        Returns:
            summary dict with keys: run_dir, agents_completed, trace_spans, duration
        """
        self._run_dir = self.output_dir / "run"
        self._run_dir.mkdir(parents=True, exist_ok=True)

        t0 = time.time()

        # Set environment for AS2
        os.environ["AGENTSOCIETY_LLM_API_KEY"] = self.config.api_key
        os.environ["AGENTSOCIETY_LLM_API_BASE"] = self.config.api_base
        os.environ["AGENTSOCIETY_LLM_MODEL"] = self.config.model
        os.environ["MEM0_TELEMETRY"] = "False"
        os.environ["ANONYMIZED_TELEMETRY"] = "False"

        try:
            # Try Python API first
            summary = await self._run_python_api(config_path, steps_path)
        except Exception as e:
            log.warning(f"[AS2] Python API failed: {e}. Trying CLI wrapper...")
            summary = await self._run_cli(config_path, steps_path)

        summary["duration_seconds"] = time.time() - t0
        summary["run_dir"] = str(self._run_dir)
        return summary

    async def _run_python_api(self, config_path: Path, steps_path: Path) -> dict:
        """通过 Python API 运行 AS2。"""
        import sys
        sys.argv = [
            "agentsociety2.society.cli",
            "--config", str(config_path),
            "--steps", str(steps_path),
            "--run-dir", str(self._run_dir),
            "--experiment-id", "aigl_run",
            "--log-level", "INFO",
            "--replay-disable",
        ]

        from agentsociety2.society.cli import main as cli_main
        cli_main()

        return self._collect_results()

    async def _run_cli(self, config_path: Path, steps_path: Path) -> dict:
        """通过子进程 CLI 运行 AS2。"""
        import subprocess
        import sys

        # Write a wrapper script
        wrapper = self.output_dir / "_run_as2.py"
        wrapper.write_text(f"""
import os
os.environ["AGENTSOCIETY_LLM_API_KEY"] = "{self.config.api_key}"
os.environ["AGENTSOCIETY_LLM_API_BASE"] = "{self.config.api_base}"
os.environ["AGENTSOCIETY_LLM_MODEL"] = "{self.config.model}"
os.environ["MEM0_TELEMETRY"] = "False"
os.environ["ANONYMIZED_TELEMETRY"] = "False"

import sys
sys.argv = [
    "agentsociety2.society.cli",
    "--config",   "{config_path}",
    "--steps",    "{steps_path}",
    "--run-dir",  "{self._run_dir}",
    "--experiment-id", "aigl_run",
    "--log-level", "INFO",
    "--replay-disable",
]

from agentsociety2.society.cli import main
main()
""", encoding="utf-8")

        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(wrapper),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            log.error(f"[AS2] CLI failed: {stderr.decode()[:500]}")

        return self._collect_results()

    def _collect_results(self) -> dict:
        """收集 AS2 运行结果。"""
        if not self._run_dir:
            return {"error": "no run dir"}

        # Count trace spans
        trace_dir = self._run_dir / "trace"
        trace_spans = 0
        if trace_dir.exists():
            for f in trace_dir.glob("*.jsonl"):
                with open(f, encoding="utf-8") as fh:
                    trace_spans += sum(1 for l in fh if l.strip())

        # Count agents
        agents_dir = self._run_dir / "agents"
        agents_completed = 0
        if agents_dir.exists():
            agents_completed = sum(1 for d in agents_dir.iterdir() if d.is_dir())

        # Read SOCIETY_STEP
        step_file = self._run_dir / "SOCIETY_STEP.json"
        step_data = {}
        if step_file.exists():
            step_data = json.loads(step_file.read_text(encoding="utf-8"))

        return {
            "agents_completed": agents_completed,
            "trace_spans": trace_spans,
            "step_count": step_data.get("step_count", 0),
            "current_time": step_data.get("current_time", ""),
        }

    def get_trace_dir(self) -> Optional[Path]:
        """获取 trace 输出目录。"""
        if self._run_dir:
            return self._run_dir / "trace"
        return None

    def get_agent_memories(self) -> dict[str, dict]:
        """获取所有 agent 的记忆状态。"""
        if not self._run_dir:
            return {}

        agents_dir = self._run_dir / "agents"
        if not agents_dir.exists():
            return {}

        memories = {}
        for agent_dir in sorted(agents_dir.iterdir()):
            if not agent_dir.is_dir():
                continue
            agent_json = agent_dir / "AGENT.json"
            episodes_path = agent_dir / "memory" / "episodes.jsonl"

            if agent_json.exists():
                agent_data = json.loads(agent_json.read_text(encoding="utf-8"))
                name = agent_data.get("name", agent_dir.name)

                episodes = []
                if episodes_path.exists():
                    with open(episodes_path, encoding="utf-8") as f:
                        for line in f:
                            if line.strip():
                                episodes.append(json.loads(line))

                memories[name] = {
                    "agent_data": agent_data,
                    "episodes": episodes,
                    "step_count": agent_data.get("step_count", 0),
                }

        return memories
