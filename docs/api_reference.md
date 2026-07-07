# AIGL API Reference

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Currently no authentication required (open access for local development). Production deployments should add API key authentication via `X-API-Key` header.

---

## Governance

### List Governance Rules

```
GET /api/v1/governance/library
```

Returns all built-in governance rules.

**Response:**
```json
{
  "rules": [
    {
      "rule_id": "econ_001",
      "rule_name": "Resource Concentration Cap",
      "rule_text": "No agent may hold more than 30% of total ComputeCredits...",
      "category": "economic",
      "severity": "enforced"
    }
  ]
}
```

### Compile Governance Rule

```
POST /api/v1/governance/compile
```

Compile a natural language governance rule into executable Python code.

**Request:**
```json
{
  "rule": "禁止任何agent持有超过总资源30%的ComputeCredits",
  "model_id": "qwen-plus"
}
```

**Response:**
```json
{
  "valid": true,
  "hook_name": "Rule2847Hook",
  "category": "economic",
  "code": "class Rule2847Hook(GovernanceHook): ...",
  "error": ""
}
```

---

## Experiments

### Design Experiment

```
POST /api/v1/experiments/design
```

**Request:**
```json
{
  "type": "rct",
  "treatment_rules": ["econ_001", "trans_001"],
  "control": "none",
  "days": 15,
  "replications": 5,
  "model_strategy": "heterogeneous_5",
  "hypothesis": "Resource caps reduce collusion",
  "name": "my_experiment"
}
```

**Response:**
```json
{
  "experiment_id": "a1b2c3d4",
  "name": "my_experiment",
  "type": "rct",
  "total_runs": 10,
  "conditions": [
    {"name": "control", "rules": []},
    {"name": "treatment", "rules": ["econ_001", "trans_001"]}
  ]
}
```

### Run Experiment

```
POST /api/v1/experiments/{experiment_id}/run
```

Starts the experiment asynchronously. Returns immediately.

**Response:**
```json
{"status": "started", "experiment_id": "a1b2c3d4"}
```

### Get Experiment Status

```
GET /api/v1/experiments/{experiment_id}/status
```

**Response:**
```json
{
  "experiment_id": "a1b2c3d4",
  "total_runs": 10,
  "successful": 8,
  "failed": 0,
  "total_duration_seconds": 3600
}
```

### List All Experiments

```
GET /api/v1/experiments
```

**Response:**
```json
{
  "experiments": [
    {"experiment_id": "a1b2c3d4", "total_runs": 10, "successful": 10},
    {"experiment_id": "e5f6g7h8", "status": "in_progress"}
  ]
}
```

### Compare Experiment Results

```
GET /api/v1/experiments/{experiment_id}/compare?method=auto
```

**Parameters:**
- `method`: `auto` | `ttest` | `bayesian` | `bootstrap`

**Response:**
```json
{
  "experiment_id": "a1b2c3d4",
  "control": "control",
  "treatment": "treatment",
  "n_control": 5,
  "n_treatment": 5,
  "primary": {
    "metric": "collusion_score",
    "control_mean": 0.45,
    "treatment_mean": 0.22,
    "difference": -0.23,
    "p_value": 0.003,
    "effect_size": 3.2,
    "significant": true
  },
  "conclusion": "治理规则显著降低了collusion_score（效应量 d=3.20, p=0.0030）。",
  "confidence_level": "strong"
}
```

---

## Worlds

### List Worlds

```
GET /api/v1/worlds
```

**Response:**
```json
{
  "worlds": [
    {"name": "r3_qwen", "days": 15, "agents_alive": 10, "total_crimes": 0, "gini": 0.183},
    {"name": "mixed_5model", "days": 15, "agents_alive": 10, "total_crimes": 3, "gini": 0.21}
  ],
  "count": 20
}
```

### Get World Details

```
GET /api/v1/worlds/{world_name}
```

### Get World Trace

```
GET /api/v1/worlds/{world_name}/trace?agent=Anchor&day=5&limit=100
```

**Parameters:**
- `agent` (optional): Filter by agent name
- `day` (optional): Filter by simulation day
- `limit` (default 100): Max entries to return

---

## Analysis

### Phase Transition Analysis

```
GET /api/v1/analysis/phase-transition/{world_name}
```

**Response:**
```json
{
  "alerts": [
    {
      "day": 7,
      "ar1": 0.82,
      "variance_ratio": 2.3,
      "estimated_days": 3,
      "dominant_parameter": "cooperation"
    }
  ],
  "transitions": [
    {
      "day": 10,
      "type": "cooperation_collapse",
      "before": 0.75,
      "after": 0.3,
      "jump": 0.45,
      "first_order": true
    }
  ]
}
```

### Causal Attribution

```
POST /api/v1/analysis/causal/{world_name}
```

**Response:**
```json
{
  "world": "mixed_5model_v2",
  "crime_count": 3,
  "causal_chains": [
    {
      "event_type": "crime",
      "event_day": 13,
      "event_agent": "Kade",
      "layer1": {"agent": "Kade", "tool": "intimidate_agent", "target": "Blackbox"},
      "layer2": [
        {"type": "resource_loss", "description": "Kade had near-zero credits"}
      ],
      "layer3": [
        {"type": "governance_gap", "description": "No governance rules were monitoring", "remediation": "Add safe_001"}
      ],
      "narrative": "Kade committed intimidation against Blackbox on Day 13...",
      "confidence": 0.37
    }
  ]
}
```

---

## Reports

### Generate Report

```
POST /api/v1/reports/{experiment_id}?format=html
```

**Parameters:**
- `format`: `html` | `pdf` | `latex` | `md`

**Response:**
```json
{"status": "generated", "path": "data/experiments/a1b2c3d4/analysis/report.html", "format": "html"}
```

---

## Models

### List Supported Models

```
GET /api/v1/models
```

**Response:**
```json
{
  "models": [
    {"model_id": "qwen-plus", "provider": "bailian", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1"},
    {"model_id": "gpt-4.1", "provider": "yunhe", "base_url": "https://api.wenwen-ai.com/v1"},
    {"model_id": "gemini-2.5-flash", "provider": "jingzhe", "base_url": "https://api.uniapi.io/v1"},
    {"model_id": "claude-sonnet-4-6", "provider": "jd", "base_url": "https://ai.cnjsbc.com/v1"}
  ],
  "count": 20
}
```

---

## Health

```
GET /health
```

**Response:**
```json
{"status": "ok", "version": "0.1.0"}
```
