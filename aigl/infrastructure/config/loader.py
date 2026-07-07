"""
AIGL Config Loader — 项目初始化和配置管理。
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Optional

log = logging.getLogger("aigl.config")

TEMPLATES_DIR = Path(__file__).parent.parent.parent.parent / "configs" / "templates"


def init_project(directory: Path | str = ".", template: str = "default") -> None:
    """Initialize a new AIGL experiment project.

    Creates:
    - experiment.yaml (from template)
    - .env.example
    - data/ directory
    - governance_rules/ directory
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    # Copy template config
    template_map = {
        "default": "quick_start.yaml",
        "governance_test": "transparency_experiment.yaml",
        "benchmark": "quick_start.yaml",
    }
    template_file = template_map.get(template, "quick_start.yaml")
    src = TEMPLATES_DIR / template_file

    if src.exists():
        shutil.copy(src, directory / "experiment.yaml")
        log.info(f"Created experiment.yaml from template '{template}'")
    else:
        # Write minimal config
        (directory / "experiment.yaml").write_text(
            "experiment:\n  id: my_experiment\n  name: My First Experiment\n  type: rct\n",
            encoding="utf-8",
        )

    # Create .env.example
    env_example = """# AIGL API Keys Configuration
# Copy this file to .env and fill in your keys

# Alibaba Bailian (qwen/deepseek/glm/minimax/kimi)
BAILIAN_API_KEY=sk-...

# Yunhe (GPT series)
YUNHE_API_KEY=sk-...

# Jingzhe/UniAPI (Gemini series)
JINGZHE_API_KEY=sk-...

# JD (Claude series)
JD_API_KEY=sk-...
"""
    (directory / ".env.example").write_text(env_example, encoding="utf-8")

    # Create directories
    (directory / "data").mkdir(exist_ok=True)
    (directory / "governance_rules").mkdir(exist_ok=True)

    log.info(f"Project initialized in {directory}")


def load_env(env_path: Path | str = ".env") -> dict[str, str]:
    """Load environment variables from .env file."""
    import os
    env_path = Path(env_path)
    loaded = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                os.environ[key] = value
                loaded[key] = value
    return loaded
