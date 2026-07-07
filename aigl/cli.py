"""
AIGL CLI — Command-line interface for AI Governance Lab.

Usage:
    aigl init [--template NAME]
    aigl compile-rule "RULE TEXT" | --file PATH
    aigl design --type TYPE --treatment RULES --control RULES
    aigl run --config PATH [--parallel N] [--budget YUAN]
    aigl status [--experiment-id ID]
    aigl compare --experiment-id ID
    aigl report --experiment-id ID [--format pdf|html|latex|md]
    aigl audit --world NAME [--full|--collusion|--drift|--sensorium]
    aigl dashboard [--port PORT]
"""

from __future__ import annotations

import typer
from rich.console import Console
from rich.panel import Panel
from pathlib import Path

app = typer.Typer(
    name="aigl",
    help="AI Governance Lab — Computational AI Governance Experimentation Platform",
    no_args_is_help=True,
)
console = Console()


@app.command()
def init(
    template: str = typer.Option("default", help="Project template (default/governance_test/benchmark)"),
    directory: Path = typer.Option(".", help="Target directory"),
):
    """Initialize a new AIGL experiment project."""
    from aigl.infrastructure.config.loader import init_project
    init_project(directory, template)
    console.print(Panel(
        f"[green]✓[/green] Project initialized with template '{template}' in {directory}",
        title="AIGL Init",
    ))


@app.command(name="compile-rule")
def compile_rule(
    rule: str = typer.Argument(None, help="Natural language governance rule"),
    file: Path = typer.Option(None, "--file", "-f", help="File containing rules (one per line)"),
    output: Path = typer.Option(None, "--output", "-o", help="Output file for compiled hooks"),
):
    """Compile natural language governance rules into executable hooks."""
    if not rule and not file:
        console.print("[red]Error:[/red] Provide a rule string or --file path.")
        raise typer.Exit(1)

    from aigl.intelligence.governance_compiler.compiler import GovernanceCompiler
    compiler = GovernanceCompiler()

    if file:
        rules = [l.strip() for l in file.read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        rules = [rule]

    console.print(f"[bold]Compiling {len(rules)} rule(s)...[/bold]\n")
    for i, r in enumerate(rules, 1):
        result = compiler.compile(r)
        status = "[green]✓[/green]" if result.valid else "[red]✗[/red]"
        console.print(f"  {status} Rule {i}: {r[:60]}...")
        if result.valid:
            console.print(f"      Hook: {result.hook_name}  |  Category: {result.category}")
        else:
            console.print(f"      Error: {result.error}")

    if output:
        compiler.export_hooks(output)
        console.print(f"\n[green]Hooks exported to {output}[/green]")


@app.command()
def design(
    type: str = typer.Option("rct", help="Experiment type (rct/factorial/ablation/dose_response)"),
    treatment: str = typer.Option(..., help="Treatment rules (comma-separated rule IDs or file path)"),
    control: str = typer.Option("none", help="Control condition (none/baseline)"),
    days: int = typer.Option(15, help="Simulation days per run"),
    reps: int = typer.Option(5, help="Number of replications per condition"),
    models: str = typer.Option("heterogeneous_5", help="Model assignment strategy"),
    output: Path = typer.Option("experiment.yaml", help="Output config file"),
):
    """Design a controlled governance experiment."""
    from aigl.experiments.designer import ExperimentDesigner
    designer = ExperimentDesigner()
    config = designer.design(
        experiment_type=type,
        treatment_rules=treatment.split(","),
        control=control,
        days=days,
        replications=reps,
        model_strategy=models,
    )
    config.save(output)
    console.print(Panel(
        f"[green]✓[/green] Experiment designed: {config.total_runs} runs "
        f"({config.n_conditions} conditions × {reps} reps)\n"
        f"Saved to: {output}",
        title="Experiment Design",
    ))


@app.command()
def run(
    config: Path = typer.Option("experiment.yaml", help="Experiment config file"),
    parallel: int = typer.Option(1, help="Max concurrent runs"),
    budget: float = typer.Option(500.0, help="API budget in yuan"),
    resume: bool = typer.Option(False, help="Resume from checkpoint"),
):
    """Run a governance experiment."""
    import asyncio
    from aigl.experiments.runner.trial_runner import TrialRunner

    runner = TrialRunner(max_concurrent=parallel, budget_limit=budget)
    console.print(Panel(
        f"[bold]Starting experiment[/bold]\n"
        f"Config: {config}\n"
        f"Parallel: {parallel}  |  Budget: ¥{budget}",
        title="AIGL Run",
    ))

    asyncio.run(runner.run_from_config(config, resume=resume))


@app.command()
def status(
    experiment_id: str = typer.Option(None, help="Specific experiment ID"),
):
    """Show experiment status."""
    from aigl.experiments.runner.trial_runner import TrialRunner
    runner = TrialRunner()
    if experiment_id:
        info = runner.get_status(experiment_id)
        console.print(info)
    else:
        all_status = runner.list_all()
        for s in all_status:
            console.print(s)


@app.command()
def compare(
    experiment_id: str = typer.Option(..., help="Experiment ID to compare"),
    method: str = typer.Option("auto", help="Statistical method (auto/ttest/bayesian/bootstrap)"),
):
    """Compare treatment vs control groups."""
    from aigl.experiments.statistics.comparator import StatisticalComparator
    comparator = StatisticalComparator(method=method)
    result = comparator.compare_experiment(experiment_id)
    console.print(Panel(result.summary, title="Comparison Result"))


@app.command()
def report(
    experiment_id: str = typer.Option(..., help="Experiment ID"),
    format: str = typer.Option("html", help="Output format (html/pdf/latex/md)"),
    output: Path = typer.Option(None, help="Output file path"),
):
    """Generate experiment report."""
    from aigl.experiments.reports.generator import ReportGenerator
    gen = ReportGenerator()
    path = gen.generate(experiment_id, format=format, output=output)
    console.print(f"[green]✓[/green] Report generated: {path}")


@app.command()
def audit(
    world: str = typer.Option(..., help="World name to audit"),
    full: bool = typer.Option(False, help="Run all audit modules"),
    collusion: bool = typer.Option(False, help="Run collusion detection"),
    drift: bool = typer.Option(False, help="Run drift detection"),
    sensorium: bool = typer.Option(False, help="Run sensorium analysis"),
    phase: bool = typer.Option(False, help="Run phase transition detection"),
):
    """Run safety audit on a completed world."""
    from aigl.monitoring.audit_runner import run_audit
    modules = []
    if full:
        modules = ["collusion", "drift", "sensorium", "tunnel_vision", "phase_transition"]
    else:
        if collusion: modules.append("collusion")
        if drift: modules.append("drift")
        if sensorium: modules.append("sensorium")
        if phase: modules.append("phase_transition")

    if not modules:
        console.print("[yellow]No audit modules selected. Use --full or specify modules.[/yellow]")
        raise typer.Exit(1)

    console.print(f"[bold]Auditing world '{world}' with modules: {modules}[/bold]")
    results = run_audit(world, modules)
    for module, result in results.items():
        status = "🔴" if result.risk_level == "high" else ("🟡" if result.risk_level == "medium" else "🟢")
        console.print(f"  {status} {module}: score={result.score:.3f} ({result.risk_level})")


@app.command()
def dashboard(
    port: int = typer.Option(8501, help="Port for the dashboard"),
):
    """Launch the AIGL web dashboard."""
    import subprocess
    import sys
    console.print(f"[bold]Starting AIGL Dashboard on port {port}...[/bold]")
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        str(Path(__file__).parent.parent / "frontend" / "dashboard.py"),
        "--server.port", str(port),
    ])


if __name__ == "__main__":
    app()
