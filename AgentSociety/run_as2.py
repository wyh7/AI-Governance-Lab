"""
AgentSociety² — CLI wrapper for Windows
先设环境变量再调 CLI main
"""
import os

os.environ["AGENTSOCIETY_LLM_API_KEY"]  = "sk-ws-H.REMYHRE.ZD7Q.MEUCIQDVi7UrOa9kPnzQpcJCGvjENc7kHSpqCibE6p_9QzgH3gIgR-Z1nLIi3BAb47aoWx4AinXkOOUO6ko7wdK_HwC7ZqI"
os.environ["AGENTSOCIETY_LLM_API_BASE"] = "https://dashscope.aliyuncs.com/compatible-mode/v1"
os.environ["AGENTSOCIETY_LLM_MODEL"]    = "qwen-plus"
os.environ["MEM0_TELEMETRY"]            = "False"
os.environ["ANONYMIZED_TELEMETRY"]      = "False"
# 限制 Ray object store，避免内存不足
os.environ["RAY_memory_monitor_refresh_ms"] = "0"

import ray
if not ray.is_initialized():
    ray.init(
        object_store_memory=150 * 1024 * 1024,   # 150 MB
        _memory=300 * 1024 * 1024,               # 300 MB for tasks/actors
        ignore_reinit_error=True,
        logging_level="WARNING",
        log_to_driver=False,
    )

import sys
sys.argv = [
    "agentsociety2.society.cli",
    "--config",   "run_init/init_config.json",
    "--steps",    "run_init/steps.yaml",
    "--run-dir",  "run_output",
    "--experiment-id", "quickstart",
    "--log-level", "INFO",
    "--replay-disable",
]

from agentsociety2.society.cli import main
main()
