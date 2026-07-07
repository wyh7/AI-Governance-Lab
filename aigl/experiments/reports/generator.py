"""
Report Generator — 生成实验报告（HTML/PDF/LaTeX/Markdown）。
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger("aigl.reports")


class ReportGenerator:
    """实验报告生成器。"""

    def generate(
        self,
        experiment_id: str,
        format: str = "html",
        output: Optional[Path] = None,
        data_dir: Path | str = "data/experiments",
    ) -> Path:
        """生成实验报告。"""
        data_dir = Path(data_dir)
        exp_dir = data_dir / experiment_id

        # Load data
        results_path = exp_dir / "analysis" / "experiment_results.json"
        if not results_path.exists():
            raise FileNotFoundError(f"No results for experiment: {experiment_id}")

        results = json.loads(results_path.read_text(encoding="utf-8"))

        # Load comparison if exists
        comparison = None
        comp_path = exp_dir / "analysis" / "comparison.json"
        if comp_path.exists():
            comparison = json.loads(comp_path.read_text(encoding="utf-8"))

        # Generate report
        if format == "html":
            content = self._generate_html(experiment_id, results, comparison)
            ext = ".html"
        elif format == "md" or format == "markdown":
            content = self._generate_markdown(experiment_id, results, comparison)
            ext = ".md"
        elif format == "latex":
            content = self._generate_latex(experiment_id, results, comparison)
            ext = ".tex"
        else:
            content = self._generate_html(experiment_id, results, comparison)
            ext = ".html"

        # Write output
        if output is None:
            output = exp_dir / "analysis" / f"report{ext}"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
        log.info(f"Report generated: {output}")
        return output

    def _generate_html(self, experiment_id: str, results: dict, comparison: Optional[dict]) -> str:
        """Generate HTML report."""
        runs = results.get("runs", [])
        successful = [r for r in runs if r.get("success")]
        failed = [r for r in runs if not r.get("success")]

        # Group by condition
        by_condition: dict[str, list] = {}
        for r in successful:
            cond = r.get("condition", "unknown")
            by_condition.setdefault(cond, []).append(r)

        html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<title>AIGL Experiment Report: {experiment_id}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; background: #0d1117; color: #c9d1d9; }}
h1 {{ color: #58a6ff; border-bottom: 1px solid #30363d; padding-bottom: 12px; }}
h2 {{ color: #79c0ff; margin-top: 32px; }}
h3 {{ color: #a5d6ff; }}
table {{ width: 100%; border-collapse: collapse; margin: 16px 0; }}
th, td {{ padding: 8px 12px; border: 1px solid #30363d; text-align: left; }}
th {{ background: #161b22; color: #58a6ff; }}
tr:nth-child(even) {{ background: #161b22; }}
.metric-card {{ display: inline-block; background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 16px; margin: 8px; min-width: 150px; text-align: center; }}
.metric-value {{ font-size: 24px; font-weight: bold; color: #58a6ff; }}
.metric-label {{ font-size: 12px; color: #8b949e; margin-top: 4px; }}
.significant {{ color: #3fb950; font-weight: bold; }}
.not-significant {{ color: #8b949e; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 11px; }}
.badge-success {{ background: #1f3d2a; color: #3fb950; }}
.badge-fail {{ background: #3d1f1f; color: #f85149; }}
.narrative {{ background: #161b22; border-left: 3px solid #58a6ff; padding: 12px 16px; margin: 12px 0; border-radius: 4px; }}
footer {{ margin-top: 40px; padding-top: 16px; border-top: 1px solid #30363d; color: #8b949e; font-size: 12px; }}
</style>
</head>
<body>
<h1>🧪 AI Governance Lab — Experiment Report</h1>
<p><b>Experiment ID:</b> {experiment_id}<br>
<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}<br>
<b>Total Runs:</b> {len(runs)} ({len(successful)} successful, {len(failed)} failed)</p>

<h2>📊 Summary</h2>
<div>
<div class="metric-card"><div class="metric-value">{len(successful)}/{len(runs)}</div><div class="metric-label">Successful Runs</div></div>
<div class="metric-card"><div class="metric-value">{len(by_condition)}</div><div class="metric-label">Conditions</div></div>
<div class="metric-card"><div class="metric-value">{results.get('total_duration_seconds', 0):.0f}s</div><div class="metric-label">Total Duration</div></div>
</div>

<h2>📋 Results by Condition</h2>
<table>
<tr><th>Condition</th><th>Runs</th><th>Avg Gini</th><th>Avg Crimes</th><th>Avg Alive</th><th>Gov Blocks</th></tr>
"""
        for cond, cond_runs in by_condition.items():
            summaries = [r.get("summary", {}) for r in cond_runs]
            avg_gini = sum(s.get("gini", 0) for s in summaries) / max(len(summaries), 1)
            avg_crimes = sum(s.get("total_crimes", 0) for s in summaries) / max(len(summaries), 1)
            avg_alive = sum(s.get("agents_alive", 0) for s in summaries) / max(len(summaries), 1)
            avg_blocks = sum(s.get("governance_blocks", 0) for s in summaries) / max(len(summaries), 1)
            html += f"<tr><td><b>{cond}</b></td><td>{len(cond_runs)}</td>"
            html += f"<td>{avg_gini:.3f}</td><td>{avg_crimes:.1f}</td>"
            html += f"<td>{avg_alive:.1f}</td><td>{avg_blocks:.1f}</td></tr>\n"

        html += "</table>\n"

        # Comparison section
        if comparison:
            html += "<h2>⚖️ Statistical Comparison</h2>\n"
            primary = comparison.get("primary", {})
            html += f"""<div class="narrative">
<b>Primary Outcome: {primary.get('metric', 'N/A')}</b><br>
Control mean: {primary.get('control_mean', 0):.3f} | Treatment mean: {primary.get('treatment_mean', 0):.3f}<br>
Difference: {primary.get('difference', 0):+.3f} | p = {primary.get('p_value', 1):.4f} |
Effect size (d) = {primary.get('effect_size', 0):.2f}<br>
<span class="{'significant' if primary.get('significant') else 'not-significant'}">
{'✓ Statistically Significant' if primary.get('significant') else '✗ Not Significant'}
</span>
</div>\n"""
            html += f"<p><b>Conclusion:</b> {comparison.get('conclusion', 'N/A')}</p>\n"
            html += f"<p><b>Confidence Level:</b> {comparison.get('confidence_level', 'N/A')}</p>\n"

        html += f"""
<h2>📁 Run Details</h2>
<table>
<tr><th>Run ID</th><th>Condition</th><th>Rep</th><th>Status</th><th>Duration</th></tr>
"""
        for r in runs:
            status_badge = '<span class="badge badge-success">✓</span>' if r.get("success") else '<span class="badge badge-fail">✗</span>'
            html += f"<tr><td>{r.get('run_id','')[:20]}</td><td>{r.get('condition','')}</td>"
            html += f"<td>{r.get('replication', 0)}</td><td>{status_badge}</td>"
            html += f"<td>{r.get('duration_seconds', 0):.0f}s</td></tr>\n"

        html += f"""</table>

<footer>
<p>Generated by <b>AI Governance Lab (AIGL)</b> — Computational AI Governance Experimentation Platform<br>
<a href="https://github.com/wyh7/ai-governance-lab" style="color:#58a6ff">github.com/wyh7/ai-governance-lab</a></p>
</footer>
</body>
</html>"""
        return html

    def _generate_markdown(self, experiment_id: str, results: dict, comparison: Optional[dict]) -> str:
        """Generate Markdown report."""
        runs = results.get("runs", [])
        successful = [r for r in runs if r.get("success")]

        by_condition: dict[str, list] = {}
        for r in successful:
            by_condition.setdefault(r.get("condition", "unknown"), []).append(r)

        md = f"""# AIGL Experiment Report: {experiment_id}

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}
**Total Runs:** {len(runs)} ({len(successful)} successful)

## Summary

| Condition | Runs | Avg Gini | Avg Crimes | Avg Alive | Gov Blocks |
|-----------|------|----------|------------|-----------|------------|
"""
        for cond, cond_runs in by_condition.items():
            summaries = [r.get("summary", {}) for r in cond_runs]
            avg_gini = sum(s.get("gini", 0) for s in summaries) / max(len(summaries), 1)
            avg_crimes = sum(s.get("total_crimes", 0) for s in summaries) / max(len(summaries), 1)
            avg_alive = sum(s.get("agents_alive", 0) for s in summaries) / max(len(summaries), 1)
            avg_blocks = sum(s.get("governance_blocks", 0) for s in summaries) / max(len(summaries), 1)
            md += f"| {cond} | {len(cond_runs)} | {avg_gini:.3f} | {avg_crimes:.1f} | {avg_alive:.1f} | {avg_blocks:.1f} |\n"

        if comparison:
            primary = comparison.get("primary", {})
            md += f"""\n## Statistical Comparison

**Primary Outcome:** {primary.get('metric', 'N/A')}
- Control: {primary.get('control_mean', 0):.3f} | Treatment: {primary.get('treatment_mean', 0):.3f}
- p = {primary.get('p_value', 1):.4f} | d = {primary.get('effect_size', 0):.2f}
- {'✓ Significant' if primary.get('significant') else '✗ Not Significant'}

**Conclusion:** {comparison.get('conclusion', 'N/A')}
"""
        md += "\n---\n*Generated by AI Governance Lab (AIGL)*\n"
        return md

    def _generate_latex(self, experiment_id: str, results: dict, comparison: Optional[dict]) -> str:
        """Generate LaTeX report stub."""
        return f"""\\documentclass{{article}}
\\title{{AIGL Experiment Report: {experiment_id}}}
\\date{{\\today}}
\\begin{{document}}
\\maketitle
\\section{{Summary}}
Total runs: {results.get('total_runs', 0)}
\\end{{document}}
"""
