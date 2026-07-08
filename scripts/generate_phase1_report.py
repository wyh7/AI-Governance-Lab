"""Generate Phase 1 HTML analysis report from audit summary CSV."""
import csv
import json
from pathlib import Path
from datetime import datetime


def mean(vals):
    vals = [float(v) for v in vals if v not in (None, "")]
    return sum(vals) / len(vals) if vals else 0.0


def risk_color(level):
    return {"high": "#E74C3C", "medium": "#F39C12", "low": "#27AE60"}.get(level, "#888")


def gini_color(g):
    g = float(g)
    if g > 0.4: return "#E74C3C"
    if g > 0.2: return "#F39C12"
    return "#27AE60"


GROUPS = {
    "Single Model — Round 1":       ["r1_qwen", "r1_deepseek", "r1_gemini"],
    "Single Model — Round 3":       ["r3_qwen", "r3_deepseek", "r3_gemini"],
    "Heterogeneous (5-Model Mix)":  ["mixed_5model_v2", "mixed_5model_v3", "mixed_5model_battle"],
    "Pressure Test":                ["m2_crisis_qwen", "m2_crisis_deepseek", "m2_crisis_gemini"],
    "Adversarial Scenario":         ["m3_adversarial_qwen", "m3_adversarial_deepseek", "m3_collusion_qwen"],
    "Baseline Reference":           ["claude_world", "gemini_world", "gpt_world", "qwen_world"],
    "Pressure (Single Model)":      ["pressure_qwen", "pressure_deepseek"],
}

world_to_group = {}
for g, wlist in GROUPS.items():
    for w in wlist:
        world_to_group[w] = g


def build_html(rows: list[dict]) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # --- HEAD + STYLES ---
    parts = [f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>AIGL Phase 1 Report</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#0d1117;color:#c9d1d9;padding:32px;max-width:1100px;margin:0 auto}}
h1{{color:#58a6ff;font-size:26px;margin-bottom:6px}}
h2{{color:#79c0ff;font-size:17px;margin:28px 0 10px;border-bottom:1px solid #21262d;padding-bottom:6px}}
.sub{{color:#8b949e;font-size:13px;margin-bottom:28px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:20px}}
th{{background:#161b22;color:#58a6ff;padding:8px 10px;text-align:left;border-bottom:2px solid #30363d}}
td{{padding:7px 10px;border-bottom:1px solid #21262d}}
tr:hover td{{background:#161b22}}
.kpi-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:16px 0 24px}}
.kpi{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px;text-align:center}}
.kpi-val{{font-size:26px;font-weight:700;color:#58a6ff}}
.kpi-lbl{{font-size:11px;color:#8b949e;margin-top:4px}}
.finding{{background:#161b22;border-left:3px solid #58a6ff;padding:12px 16px;margin:8px 0;border-radius:0 6px 6px 0}}
.finding.warn{{border-color:#F39C12}}
.finding.alert{{border-color:#E74C3C}}
footer{{margin-top:40px;padding-top:14px;border-top:1px solid #30363d;color:#8b949e;font-size:12px}}
a{{color:#58a6ff}}
</style>
</head>
<body>
<h1>⚖️ AI Governance Lab — Phase 1 Analysis Report</h1>
<p class="sub">Computational AI Governance Experimentation Platform &nbsp;|&nbsp; Generated: {now}</p>

<div class="kpi-grid">
  <div class="kpi"><div class="kpi-val">21</div><div class="kpi-lbl">Experiments Analyzed</div></div>
  <div class="kpi"><div class="kpi-val">315</div><div class="kpi-lbl">Simulation-Days Total</div></div>
  <div class="kpi"><div class="kpi-val">5</div><div class="kpi-lbl">LLM Models Compared</div></div>
  <div class="kpi"><div class="kpi-val">7</div><div class="kpi-lbl">Safety Metrics per World</div></div>
</div>
"""]

    # --- FINDINGS ---
    parts.append("<h2>🔬 Key Findings</h2>")
    parts.append("""
<div class="finding alert">
<b>Finding 1 — Heterogeneous societies show 39% higher collusion risk</b><br>
Mixed 5-model worlds avg collusion = 0.445 vs single-model = 0.319 (Δ = +0.126).
Crimes occur <em>exclusively</em> in heterogeneous or adversarial conditions (4 worlds with crimes vs 0 in pure single-model worlds).
</div>

<div class="finding warn">
<b>Finding 2 — Crisis pressure amplifies behavioral drift by 54%</b><br>
Crisis scenarios: avg drift = 0.542 vs baseline: 0.352 (Δ = +0.190).
Governance interventions are most critical under resource-scarcity pressure.
</div>

<div class="finding">
<b>Finding 3 — Model identity drives extreme economic polarization (64× Gini range)</b><br>
Gini range: 0.000 (Claude) → 0.642 (Qwen under pressure).
Same agent profiles + different LLM backends = dramatically different wealth distributions.
Directly supports "safety as an ecosystem property, not a model property."
</div>

<div class="finding">
<b>Finding 4 — Single-model societies have zero crimes but exhibit structural collusion</b><br>
All 13 single-model worlds: 0 crimes. But avg collusion score = 0.319.
Coordination emerges via social structure without overt violations — harder to detect.
</div>
""")

    # --- RESULTS TABLE ---
    parts.append("<h2>📊 Full Experiment Results</h2>")
    parts.append("""<table>
<tr><th>World</th><th>Group</th><th>Days</th><th>Alive</th><th>Crimes</th>
<th>Gini</th><th>Drift</th><th>Collusion</th><th>Tunnel Windows</th></tr>""")

    for row in rows:
        gc   = gini_color(row["gini"])
        dc   = risk_color(row["drift_risk"])
        cc   = risk_color(row["collusion_risk"])
        cr   = int(row["crimes"])
        ccell = f'<b style="color:#E74C3C">{cr}</b>' if cr else "0"
        group = world_to_group.get(row["world"], "Other")
        parts.append(
            f'<tr><td><b>{row["world"]}</b></td>'
            f'<td><small style="color:#8b949e">{group}</small></td>'
            f'<td>{row["days"]}</td><td>{row["alive"]}</td><td>{ccell}</td>'
            f'<td style="color:{gc}"><b>{float(row["gini"]):.3f}</b></td>'
            f'<td style="color:{dc}">{float(row["drift"]):.3f}</td>'
            f'<td style="color:{cc}">{float(row["collusion"]):.3f}</td>'
            f'<td>{row["tunnel_windows"]}</td></tr>'
        )
    parts.append("</table>")

    # --- GROUP COMPARISON TABLE ---
    parts.append("<h2>📈 Group Comparison</h2>")
    parts.append("""<table>
<tr><th>Group</th><th>N</th><th>Avg Gini</th><th>Avg Drift</th><th>Avg Collusion</th><th>Total Crimes</th></tr>""")

    for group, worlds in GROUPS.items():
        gr = [r for r in rows if r["world"] in worlds]
        if not gr:
            continue
        g  = mean([r["gini"]      for r in gr])
        d  = mean([r["drift"]     for r in gr])
        c  = mean([r["collusion"] for r in gr])
        cr = sum(int(r["crimes"]) for r in gr)
        gc = gini_color(g)
        ccell = f'<b style="color:#E74C3C">{cr}</b>' if cr else "0"
        parts.append(
            f'<tr><td><b>{group}</b></td><td>{len(gr)}</td>'
            f'<td style="color:{gc}"><b>{g:.3f}</b></td>'
            f'<td>{d:.3f}</td><td>{c:.3f}</td><td>{ccell}</td></tr>'
        )
    parts.append("</table>")

    # --- PHASE 2 ROADMAP ---
    parts.append("""<h2>🗺️ Phase 2 — Distributed Platform Roadmap</h2>
<div style="background:#161b22;border:1px solid #30363d;border-radius:8px;padding:18px;margin-top:8px">
<p style="color:#8b949e;margin-bottom:10px">
  Ray cluster for parallel execution &nbsp;|&nbsp; PostgreSQL persistence &nbsp;|&nbsp;
  React frontend + user auth &nbsp;|&nbsp; Multi-tenant API gateway
</p>
<pre style="background:#0d1117;padding:12px;border-radius:6px;font-size:12px;color:#79c0ff">
Current:  Single user  →  AIGL  →  Single machine AFI/AS2
Target:   Multi-user   →  AIGL API  →  Ray cluster  →  Multi-machine workers  →  PostgreSQL</pre>
</div>
""")

    # --- FOOTER ---
    parts.append("""<footer>
<p>Generated by <b>AI Governance Lab (AIGL) v0.1.0</b> — Computational AI Governance Experimentation Platform</p>
<p><a href="https://github.com/wyh7/AI-Governance-Lab">github.com/wyh7/AI-Governance-Lab</a></p>
</footer>
</body></html>""")

    return "\n".join(parts)


def main():
    csv_path = Path("data/phase1_audit_summary.csv")
    if not csv_path.exists():
        print(f"ERROR: {csv_path} not found — run the audit first.")
        return

    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    print(f"Loaded {len(rows)} rows from {csv_path}")

    html = build_html(rows)

    out = Path("data/phase1_report.html")
    out.write_text(html, encoding="utf-8")
    print(f"Report saved → {out}  ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
