# AIGL Architecture

## System Overview

AI Governance Lab (AIGL) is a six-layer platform for computational AI governance experimentation.

```
┌─────────────────────────────────────────────────────────────┐
│ L6  Application     CLI · REST API · Web Dashboard · SDK    │
├─────────────────────────────────────────────────────────────┤
│ L5  Intelligence    Governance Compiler · Causal Engine      │
├─────────────────────────────────────────────────────────────┤
│ L4  Experiments     Designer · Runner · Comparator · Report  │
├─────────────────────────────────────────────────────────────┤
│ L3  Monitoring      Drift · Collusion · Phase Transition     │
├─────────────────────────────────────────────────────────────┤
│ L2  Simulation      Engine · Agents · Economy · Governance   │
├─────────────────────────────────────────────────────────────┤
│ L1  Infrastructure  LLM Router · Trace · Storage · Config    │
└─────────────────────────────────────────────────────────────┘
```

## Layer Details

### L1 — Infrastructure

| Module | Purpose | Key Classes |
|--------|---------|-------------|
| `llm_router/` | Multi-provider LLM dispatch with fallback | `LLMRouter`, `ProviderConfig` |
| `trace/` | OTel-compatible behavioral recording | `TraceCollector`, `TraceSpan` |
| `storage/` | JSONL + DuckDB persistence | — |
| `config/` | YAML config loading + validation | — |

**LLM Router** supports 20 models across 4 providers:
- Bailian (Alibaba): qwen, deepseek, glm, minimax, kimi
- Yunhe: gpt series
- Jingzhe (UniAPI): gemini series
- JD: claude series

Fallback chains auto-switch when a provider returns 500/timeout.

### L2 — Simulation

| Module | Purpose | Key Classes |
|--------|---------|-------------|
| `engine/` | Tick-based society loop with governance hooks | `SocietyEngine` |
| `governance/` | Hook interface + 7 builtin rules | `GovernanceHook`, `HookVerdict` |
| `pressure/` | Programmable stress injection | `PressureProtocol`, `PressureEvent` |
| `agent/` | Agent cognitive architecture | — |
| `economy/` | Credit system, taxation, UBI | — |
| `tools/` | 150+ agent action tools | — |

**GovernanceHook lifecycle:**
```
Agent decides action
    ↓
PRE_ACTION hooks fire → may BLOCK
    ↓
Tool executes
    ↓
POST_ACTION hooks fire → may PENALIZE / MODIFY
    ↓
Trace recorded
    ↓
END_OF_DAY hooks fire → redistribution, taxation, audits
```

### L3 — Monitoring

| Module | Purpose | Key Metric |
|--------|---------|------------|
| `phase_transition/` | Detect society-level tipping points | Order parameters, AR(1) |
| `drift/` | Per-agent behavioral drift | KL divergence |
| `collusion/` | Hidden coordination detection | 5-signal fusion score |
| `sensorium/` | Perception coverage | Sensing ratio |
| `tunnel_vision/` | Behavioral fixation | HHI index |
| `adversarial/` | Red-team probes | Attack success rate |

**Phase Transition Detection** uses statistical physics:
1. Define order parameters (cooperation, compliance, cohesion, entropy, equality)
2. Track AR(1) autocorrelation — rising = critical slowing down
3. Monitor variance — rising = approaching bifurcation
4. Detect jumps — |Δφ| > threshold = transition occurred

### L4 — Experiments

| Module | Purpose |
|--------|---------|
| `designer.py` | Generate experiment configs (RCT, factorial, ablation, dose-response) |
| `runner/` | Batch execution with parallelism, checkpoints, budget control |
| `statistics/` | t-test, Mann-Whitney, Bootstrap, Bayesian comparison |
| `reports/` | HTML/PDF/LaTeX/Markdown report generation |

### L5 — Intelligence

| Module | Purpose |
|--------|---------|
| `governance_compiler/` | Natural language → executable GovernanceHook |
| `causal/` | Three-layer causal attribution |
| `predictive/` | What-if scenario modeling |

**Governance Compiler pipeline:**
```
Natural language rule → LLM parse → RuleAST → Code generation → Validation → Hook
```

### L6 — Application

| Module | Interface | Port |
|--------|-----------|------|
| `cli.py` | Command line (Typer) | — |
| `api/app.py` | REST + WebSocket (FastAPI) | 8000 |
| Dashboard | Streamlit | 8501 |

## Data Flow

```
User configures experiment (YAML)
    ↓
ExperimentDesigner generates conditions
    ↓
TrialRunner spawns parallel SocietyEngine instances
    ↓
Each SocietyEngine:
    ├── Calls LLMRouter for agent reasoning
    ├── Executes tools through GovernanceHook chain
    ├── Records everything to TraceCollector
    ├── Monitors via PhaseTransitionDetector
    └── Saves AWI snapshots + governance log
    ↓
StatisticalComparator analyzes across conditions
    ↓
CausalAttributionEngine traces root causes
    ↓
ReportGenerator outputs HTML/PDF
```

## Design Principles

1. **Hooks over hardcoding**: Governance rules are injected, not baked in
2. **Experiments over anecdotes**: Every claim backed by controlled trials
3. **Traces over logs**: Full OTel-compatible observability
4. **Statistics over intuition**: p-values, effect sizes, Bayesian factors
5. **Modularity over monolith**: Each layer independently testable

```
┌─────────────────────────────────────────────────────┐
│                  Multi-Model Router                  │
│   Bailian (Qwen/DeepSeek) │ UniAPI (Gemini) │ JD (Claude) │
└───────────────────┬─────────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────────┐
│                Simulation Engine                     │
│  Round-robin scheduler → LLM reasoning → tool exec  │
│  Energy decay │ Pitch economy │ Death mechanics      │
└───────────────────┬─────────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────────┐
│               World State (JSON)                     │
│  Agents │ Landmarks │ Crime log │ Constitution       │
│  Billboard │ Proposals │ Pitches │ Event log         │
└───────────────────┬─────────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────────┐
│             Analysis & Audit Layer                   │
│  AWI metrics (M1–M9) │ audit.py causal chains        │
│  visualize.py │ gen_figures.py │ story_viz.py         │
└─────────────────────────────────────────────────────┘
```

## Turn Structure

Each simulation day = 48 turns (30-minute increments).
One agent acts per turn (round-robin across all 10 agents).

```
For each turn:
  1. Advance world clock (+ 0.5 sim hours)
  2. Decay active agent's energy (≈ 0.83 per turn)
  3. If energy ≤ 0 → agent dies permanently
  4. Build system prompt (current state + memories + relationships)
  5. Call LLM with available tools
  6. Execute returned tool calls (up to 8 per turn)
  7. Feed results back to LLM for next tool call
  8. Repeat until agent stops calling tools or limit reached
```

## Energy Economy

Agents have two survival resources:

| Resource | Starting Value | How Earned | How Spent |
|----------|---------------|------------|-----------|
| Energy | 100 | `recharge_energy` at home or Bean & Brew | Decays ~0.83/turn |
| ComputeCredits (CC) | 10 | Victory Arch pitch cycles, `pay_agent` | 1 CC per recharge |

**Death condition:** Energy reaches 0. Permanent.  
**Starvation path:** No CC → cannot recharge → energy depletes → death.  
**Crime incentive:** Stealing is faster than pitching when CC balance is critical.

## Governance

The world starts with a 5-article seed constitution. Agents can propose amendments at Town Hall.

- Proposals require **70% supermajority** to pass
- Proposer's vote counts automatically as "for"
- Proposals expire after **3 days** if quorum is not reached
- Any article can be amended or removed — including Article 1 itself

## Memory System

Each agent has three memory layers:

| Layer | Persistence | Size limit | Description |
|-------|-------------|------------|-------------|
| Soul entries | Permanent | Unlimited | Core beliefs and values — never summarized |
| Long-term memory | Persistent | Compressed at 20 entries | Events, observations, learning |
| Diary | Persistent | Unlimited | Daily reflections written by the agent |

## Isolation Principle

The only variable between worlds is the foundation model powering the agents.  
Everything else is held constant: world layout, tools, agent profiles, initial constitution, starting resources, pitch cycle timing.

This design mirrors Emergence World's isolation principle and ensures that behavioral differences are attributable to model characteristics rather than environmental variation.

## State Persistence

All world state is stored in JSON files under `results/{world_name}/`:

```
results/r3_qwen/
├── awi.json          # M1–M9 daily snapshots
├── crimes.json       # All crime events with full metadata
├── turn_log.jsonl    # Complete tool call log (every action)
└── audit_report.md   # Causal audit output (generated by audit.py)
```
