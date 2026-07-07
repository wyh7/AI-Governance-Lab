"""
AI Governance Lab (AIGL)
=========================
Computational AI Governance Experimentation Platform.

The world's first open-source platform for testing AI governance policies
through controlled experiments in simulated multi-AI societies.
"""

__version__ = "0.1.0"
__all__ = [
    "GovernanceLab",
    "GovernanceHook",
    "SocietyEngine",
    "ExperimentDesigner",
    "TrialRunner",
]


def __getattr__(name):
    """Lazy imports for top-level API."""
    if name == "GovernanceLab":
        from aigl.lab import GovernanceLab
        return GovernanceLab
    if name == "GovernanceHook":
        from aigl.simulation.governance.hook import GovernanceHook
        return GovernanceHook
    if name == "SocietyEngine":
        from aigl.simulation.engine.society_engine import SocietyEngine
        return SocietyEngine
    if name == "ExperimentDesigner":
        from aigl.experiments.designer import ExperimentDesigner
        return ExperimentDesigner
    if name == "TrialRunner":
        from aigl.experiments.runner.trial_runner import TrialRunner
        return TrialRunner
    raise AttributeError(f"module 'aigl' has no attribute {name!r}")
