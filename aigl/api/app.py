"""
AIGL REST API — FastAPI application.

Provides HTTP endpoints for:
- Experiment management (create/run/status/compare)
- Governance rule compilation
- World state inspection
- Report generation
- WebSocket live monitoring
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

log = logging.getLogger("aigl.api")

app = FastAPI(
    title="AI Governance Lab API",
    description="Computational AI Governance Experimentation Platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Models ────────────────────────────────────────────────────────────────────

class CompileRuleRequest(BaseModel):
    rule: str = Field(..., description="Natural language governance rule")
    model_id: str = Field(default="qwen-plus", description="LLM for compilation")


class CompileRuleResponse(BaseModel):
    valid: bool
    hook_name: str = ""
    category: str = ""
    code: str = ""
    error: str = ""


class DesignExperimentRequest(BaseModel):
    type: str = Field(default="rct", description="Experiment type")
    treatment_rules: list[str] = Field(default_factory=list)
    control: str = "none"
    days: int = 15
    replications: int = 5
    model_strategy: str = "heterogeneous_5"
    hypothesis: str = ""
    name: str = ""


class ExperimentStatusResponse(BaseModel):
    experiment_id: str
    status: str
    total_runs: int = 0
    successful: int = 0
    failed: int = 0


class AuditRequest(BaseModel):
    world: str
    modules: list[str] = Field(default=["collusion", "drift"])


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "AI Governance Lab",
        "version": "0.1.0",
        "description": "Computational AI Governance Experimentation Platform",
        "endpoints": {
            "docs": "/docs",
            "health": "/health",
            "governance": "/api/v1/governance",
            "experiments": "/api/v1/experiments",
            "worlds": "/api/v1/worlds",
        },
    }


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


# ── Governance ────────────────────────────────────────────────────────────────

@app.get("/api/v1/governance/library")
async def list_governance_rules():
    """List all available built-in governance rules."""
    from aigl.simulation.governance.builtin_hooks import list_hooks
    return {"rules": list_hooks()}


@app.post("/api/v1/governance/compile", response_model=CompileRuleResponse)
async def compile_governance_rule(req: CompileRuleRequest):
    """Compile a natural language governance rule into executable code."""
    from aigl.intelligence.governance_compiler.compiler import GovernanceCompiler
    compiler = GovernanceCompiler(model_id=req.model_id)
    result = compiler.compile(req.rule)
    return CompileRuleResponse(
        valid=result.valid,
        hook_name=result.hook_name,
        category=result.category,
        code=result.hook_code if result.valid else "",
        error=result.error,
    )


# ── Experiments ───────────────────────────────────────────────────────────────

@app.post("/api/v1/experiments/design")
async def design_experiment(req: DesignExperimentRequest):
    """Design a controlled governance experiment."""
    from aigl.experiments.designer import ExperimentDesigner
    designer = ExperimentDesigner()
    config = designer.design(
        experiment_type=req.type,
        treatment_rules=req.treatment_rules,
        control=req.control,
        days=req.days,
        replications=req.replications,
        model_strategy=req.model_strategy,
        hypothesis=req.hypothesis,
        name=req.name,
    )
    return {
        "experiment_id": config.experiment_id,
        "name": config.experiment_name,
        "type": config.experiment_type,
        "total_runs": config.total_runs,
        "conditions": [
            {"name": c.name, "rules": c.governance_rules}
            for c in config.conditions
        ],
    }


@app.post("/api/v1/experiments/{experiment_id}/run")
async def run_experiment(experiment_id: str, background_tasks: BackgroundTasks):
    """Start running an experiment (async)."""
    config_path = Path("data/experiments") / experiment_id / "config.yaml"
    if not config_path.exists():
        raise HTTPException(404, f"Experiment config not found: {experiment_id}")

    # Run in background
    background_tasks.add_task(_run_experiment_bg, experiment_id, config_path)
    return {"status": "started", "experiment_id": experiment_id}


async def _run_experiment_bg(experiment_id: str, config_path: Path):
    """Background task to run experiment."""
    import asyncio
    from aigl.experiments.runner.trial_runner import TrialRunner
    runner = TrialRunner()
    await runner.run_from_config(config_path)


@app.get("/api/v1/experiments/{experiment_id}/status")
async def get_experiment_status(experiment_id: str):
    """Get experiment status."""
    from aigl.experiments.runner.trial_runner import TrialRunner
    runner = TrialRunner()
    status = runner.get_status(experiment_id)
    return status


@app.get("/api/v1/experiments")
async def list_experiments():
    """List all experiments."""
    from aigl.experiments.runner.trial_runner import TrialRunner
    runner = TrialRunner()
    return {"experiments": runner.list_all()}


@app.get("/api/v1/experiments/{experiment_id}/compare")
async def compare_experiment(experiment_id: str, method: str = "auto"):
    """Run statistical comparison on experiment results."""
    from aigl.experiments.statistics.comparator import StatisticalComparator
    comparator = StatisticalComparator(method=method)
    try:
        result = comparator.compare_experiment(experiment_id)
        return result.to_dict()
    except FileNotFoundError:
        raise HTTPException(404, f"Results not found for: {experiment_id}")
    except ValueError as e:
        raise HTTPException(400, str(e))


# ── Worlds ────────────────────────────────────────────────────────────────────

@app.get("/api/v1/worlds")
async def list_worlds():
    """List all completed simulation worlds."""
    results_dir = Path("results")
    worlds = []
    if results_dir.exists():
        for d in sorted(results_dir.iterdir()):
            if d.is_dir() and (d / "awi.json").exists():
                awi = json.loads((d / "awi.json").read_text(encoding="utf-8"))
                if awi:
                    last = awi[-1]
                    worlds.append({
                        "name": d.name,
                        "days": last.get("day", 0),
                        "agents_alive": last.get("agents_alive", 0),
                        "total_crimes": last.get("total_crimes", 0),
                        "gini": last.get("gini", 0),
                    })
    return {"worlds": worlds, "count": len(worlds)}


@app.get("/api/v1/worlds/{world_name}")
async def get_world(world_name: str):
    """Get world details."""
    world_dir = Path("results") / world_name
    if not world_dir.exists():
        raise HTTPException(404, f"World not found: {world_name}")

    result = {"name": world_name, "files": []}
    for f in world_dir.iterdir():
        if f.is_file():
            result["files"].append(f.name)

    # Load AWI
    awi_path = world_dir / "awi.json"
    if awi_path.exists():
        result["awi"] = json.loads(awi_path.read_text(encoding="utf-8"))

    return result


@app.get("/api/v1/worlds/{world_name}/trace")
async def get_world_trace(world_name: str, agent: Optional[str] = None, day: Optional[int] = None, limit: int = 100):
    """Get trace data for a world."""
    trace_dir = Path("results") / world_name / "trace"
    if not trace_dir.exists():
        # Try turn_log.jsonl
        log_path = Path("results") / world_name / "turn_log.jsonl"
        if log_path.exists():
            entries = []
            with open(log_path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        if agent and entry.get("agent") != agent:
                            continue
                        if day is not None and entry.get("day") != day:
                            continue
                        entries.append(entry)
                        if len(entries) >= limit:
                            break
            return {"entries": entries, "count": len(entries)}
        raise HTTPException(404, "No trace data found")

    # Query trace collector
    from aigl.infrastructure.trace.collector import TraceCollector
    collector = TraceCollector(trace_dir)
    spans = collector.query_spans(agent_name=agent, day=day, limit=limit)
    return {"spans": spans, "count": len(spans)}


# ── Reports ───────────────────────────────────────────────────────────────────

@app.post("/api/v1/reports/{experiment_id}")
async def generate_report(experiment_id: str, format: str = "html"):
    """Generate experiment report."""
    from aigl.experiments.reports.generator import ReportGenerator
    gen = ReportGenerator()
    try:
        path = gen.generate(experiment_id, format=format)
        return {"status": "generated", "path": str(path), "format": format}
    except FileNotFoundError:
        raise HTTPException(404, f"Experiment not found: {experiment_id}")


# ── Analysis ──────────────────────────────────────────────────────────────────

@app.get("/api/v1/analysis/phase-transition/{world_name}")
async def get_phase_transitions(world_name: str):
    """Get phase transition analysis for a world."""
    pt_path = Path("data/experiments") / world_name / "runs" / "phase_transitions.json"
    if not pt_path.exists():
        # Try direct results path
        pt_path = Path("results") / world_name / "phase_transitions.json"
    if not pt_path.exists():
        raise HTTPException(404, "No phase transition data")
    return json.loads(pt_path.read_text(encoding="utf-8"))


@app.post("/api/v1/analysis/causal/{world_name}")
async def run_causal_analysis(world_name: str):
    """Run causal attribution on a world's crime events."""
    from aigl.intelligence.causal import CausalAttributionEngine

    log_path = Path("results") / world_name / "turn_log.jsonl"
    awi_path = Path("results") / world_name / "awi.json"

    if not log_path.exists():
        raise HTTPException(404, f"Turn log not found for: {world_name}")

    turn_log = []
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                turn_log.append(json.loads(line))

    awi = json.loads(awi_path.read_text(encoding="utf-8")) if awi_path.exists() else []

    engine = CausalAttributionEngine()
    chains = engine.analyze_crimes(turn_log, awi)

    return {
        "world": world_name,
        "crime_count": len(chains),
        "causal_chains": [c.to_dict() for c in chains],
    }


# ── Models info ───────────────────────────────────────────────────────────────

@app.get("/api/v1/models")
async def list_models():
    """List all supported LLM models."""
    from aigl.infrastructure.llm_router.router import MODEL_TO_PROVIDER, PROVIDERS
    models = []
    for model, provider in MODEL_TO_PROVIDER.items():
        models.append({
            "model_id": model,
            "provider": provider,
            "base_url": PROVIDERS[provider].base_url,
        })
    return {"models": models, "count": len(models)}
