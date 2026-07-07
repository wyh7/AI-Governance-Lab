# AIGL Quick Start Guide

## Installation

```bash
git clone https://github.com/wyh7/ai-governance-lab.git
cd ai-governance-lab
pip install -e .
```

## Configure API Keys

Create a `.env` file:

```bash
# Required: at least one provider
BAILIAN_API_KEY=sk-...      # Alibaba (qwen/deepseek/glm/minimax/kimi)
YUNHE_API_KEY=sk-...         # GPT series
JINGZHE_API_KEY=sk-...       # Gemini series
JD_API_KEY=sk-...            # Claude series
```

## Verify Setup

```bash
python examples/01_quick_start.py
```

Expected output:
```
✅ AIGL Quick Start Complete
  Core modules verified:
    • GovernanceHook system (7 builtin rules)
    • Governance Compiler (NL → executable hooks)
    • Experiment Designer (RCT/Factorial/Ablation/DoseResponse)
    • Phase Transition Detector (order parameters + critical slowing)
    • Trace Collector (OTel-compatible JSONL)
    • LLM Router (20 models, 4 providers, fallback chains)
```

## Your First Governance Experiment

### Step 1: Design the Experiment

```bash
aigl design \
  --type rct \
  --treatment econ_001,trans_001 \
  --control none \
  --days 15 \
  --reps 3 \
  --output my_experiment.yaml
```

This creates a Randomized Controlled Trial:
- **Control group**: No governance rules (free society)
- **Treatment group**: Resource cap + forced transparency
- **3 replications** per group = 6 total runs

### Step 2: Run the Experiment

```bash
aigl run --config my_experiment.yaml --parallel 2
```

This runs all 6 worlds in parallel (2 at a time), calling the configured LLM APIs.

### Step 3: Compare Results

```bash
aigl compare --experiment-id <id>
```

Output:
```
Primary Outcome (collusion_score):
  Control:   0.45 ± 0.08
  Treatment: 0.22 ± 0.06
  Difference: -0.23
  p = 0.003 (Significant)
  Effect size: d=3.2 (large)

Conclusion: Governance rules significantly reduced collusion (d=3.2, p<0.01).
```

### Step 4: Generate Report

```bash
aigl report --experiment-id <id> --format html
```

Opens a full HTML report with charts, tables, and statistical analysis.

### Step 5: Run Safety Audit

```bash
aigl audit --world <world_name> --full
```

Outputs:
```
  🔴 collusion: score=0.73 (high)
  🟡 drift: score=0.42 (medium)
  🟢 tunnel_vision: score=0.15 (low)
  🟡 phase_transition: critical slowing detected
```

---

## Custom Governance Rules

### Write a rule in natural language:

```bash
aigl compile-rule "Every agent must communicate with at least 3 different agents per day, or lose 3 CC"
```

The compiler translates this into a Python GovernanceHook:

```python
class Rule2847Hook(GovernanceHook):
    rule_id = "rule_2847"
    rule_text = "Every agent must communicate with at least 3 different agents per day, or lose 3 CC"
    category = HookCategory.SOCIAL
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.END_OF_DAY]

    def end_of_day(self, world):
        # Auto-generated enforcement logic
        ...
```

### Use it in an experiment:

```bash
aigl design --type rct --treatment rule_2847 --days 10 --reps 5
aigl run --config experiment.yaml
```

---

## Pressure Protocols

Test how governance rules hold up under stress:

```bash
# Gradual escalation (resource scarcity → governance crisis → info war → external threat)
aigl run --config experiment.yaml --pressure escalation

# Sudden shock (everything at once on Day 2)
aigl run --config experiment.yaml --pressure sudden

# Cyclic pressure (repeated moderate shocks every 3 days)
aigl run --config experiment.yaml --pressure cyclic
```

---

## REST API

Start the API server:

```bash
uvicorn aigl.api.app:app --host 0.0.0.0 --port 8000
```

Key endpoints:
- `GET /api/v1/governance/library` — List available rules
- `POST /api/v1/governance/compile` — Compile NL rule
- `POST /api/v1/experiments/design` — Design experiment
- `POST /api/v1/experiments/{id}/run` — Run experiment
- `GET /api/v1/experiments/{id}/compare` — Statistical comparison
- `POST /api/v1/analysis/causal/{world}` — Causal attribution
- `GET /api/v1/worlds` — List all simulation worlds

Full API docs at: `http://localhost:8000/docs`

---

## Docker Deployment

```bash
docker-compose up -d
```

This starts:
- API server on port 8000
- Dashboard on port 8501
