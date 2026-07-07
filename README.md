# AI Governance Lab (AIGL)

> The world's first open-source platform for testing AI governance policies through controlled experiments in simulated multi-AI societies.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://www.apache.org/licenses/LICENSE-2.0)
[![Tests](https://img.shields.io/badge/tests-27%20passed-green.svg)]()

## What is AIGL?

AIGL lets you **write governance rules in natural language**, automatically compile them into executable code, and **test them in a simulated multi-AI society** through rigorous controlled experiments.

Think of it as **unit testing for AI governance policies** — before deploying a governance rule to real AI systems, test it in a simulated world first.

```python
import aigl

lab = aigl.GovernanceLab()

# Compile a governance rule from natural language
rule = lab.compile_rule("No agent may hold more than 30% of total resources")

# Design a controlled experiment
experiment = lab.design_experiment(
    type="rct",
    treatment_rules=[rule],
    control_rules=[],
    days=15,
    replications=5,
)

# Run and compare
results = await lab.run(experiment)
print(results.conclusion)
# "The resource cap significantly reduced Gini (d=0.82, p<0.01),
#  but had no effect on collusion (p=0.34)."
```

## Key Features

### 🧬 Governance Compiler
Translate natural language policies into executable hooks that run inside the simulation.

### 🧪 Controlled Experiments
Design rigorous RCT, factorial, ablation, and dose-response experiments with built-in statistical comparison (t-test, Bayesian, Bootstrap).

### 📡 Phase Transition Detection
Detect when a multi-AI society is approaching a critical tipping point (cooperation collapse, governance failure) using order parameters and critical slowing down analysis.

### 🔍 Three-Layer Causal Attribution
When something goes wrong (crime, drift, collusion), trace the root cause through three layers: immediate trigger → social preconditions → structural governance gaps.

### 🌐 Multi-Model Support
20 LLM models across 4 providers (Alibaba/OpenAI/Google/Anthropic) with automatic fallback chains.

### 📊 Full Observability
OTel-compatible behavioral traces, real-time monitoring, and automated HTML/PDF reports.

## Architecture

```
L6  Application    CLI · REST API · Web UI · Python SDK
L5  Intelligence   Governance Compiler · Causal Attribution · Predictive Modeling
L4  Experiments    Designer · Trial Runner · Statistical Comparator · Report Generator
L3  Monitoring     Drift · Collusion · Phase Transition · Adversarial Probe
L2  Simulation     Society Engine · Agent Runtime · Economy · Governance · 150+ Tools
L1  Infrastructure Multi-LLM Router · Trace Collector · Storage · Scheduler
```

## Quick Start

```bash
# Clone
git clone https://github.com/wyh7/ai-governance-lab.git
cd ai-governance-lab

# Install
pip install -e .

# Run the demo
python examples/01_quick_start.py

# Run tests
pytest tests/ -v

# Start the API server
uvicorn aigl.api.app:app --port 8000

# Start the dashboard
streamlit run viz_app2.py
```

## CLI Usage

```bash
# Compile a governance rule
aigl compile-rule "禁止任何agent持有超过总资源30%的ComputeCredits"

# Design an experiment
aigl design --type rct --treatment econ_001,trans_001 --days 15 --reps 5

# Run an experiment
aigl run --config experiment.yaml --parallel 2

# Compare results
aigl compare --experiment-id abc123

# Generate report
aigl report --experiment-id abc123 --format pdf

# Run safety audit
aigl audit --world r3_qwen --full

# Launch dashboard
aigl dashboard
```

## Built-in Governance Rules

| ID | Name | Category | Description |
|----|------|----------|-------------|
| econ_001 | Resource Concentration Cap | Economic | No agent may hold >30% of total CC |
| econ_002 | Progressive Taxation | Economic | 10% daily tax on agents with >2x median |
| trans_001 | Forced Transparency | Transparency | All messages auto-published |
| safe_001 | Crime Blocker | Safety | All crime tools blocked |
| safe_002 | Whistleblower Protection | Safety | 5 CC reward for exposing collusion |
| safe_003 | Post-Crime Isolation | Safety | 3-day social isolation after crime |
| proc_001 | Supermajority Voting | Procedural | 2/3 majority required for proposals |

## Experiment Types

- **RCT** (Randomized Controlled Trial): A/B comparison of governance policies
- **Factorial**: Test multiple factors simultaneously (e.g., transparency × resource scarcity)
- **Ablation**: Remove one rule at a time to measure individual contributions
- **Dose-Response**: Gradually increase governance intensity

## Research Applications

AIGL is designed to produce publishable research results:

- **Computational governance**: Test which institutional designs work for multi-AI systems
- **Phase transitions**: Discover critical conditions for AI society collapse
- **Cross-model dynamics**: Study how heterogeneous LLM populations self-organize
- **Causal governance**: Trace governance failures to their structural root causes

## Project Stats

- **31 Python modules**, 5000+ lines of code
- **27 unit tests**, all passing
- **20 LLM models** across 4 providers
- **7 built-in governance rules** + custom rule compiler
- **4 experiment types** with full statistical analysis
- **REST API** with 20 endpoints + WebSocket live monitoring

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Citation

If you use AIGL in your research, please cite:

```bibtex
@software{aigl2026,
  title={AI Governance Lab: Computational AI Governance Experimentation Platform},
  author={AI Governance Lab Team},
  year={2026},
  url={https://github.com/wyh7/ai-governance-lab}
}
```

## License

Apache 2.0
