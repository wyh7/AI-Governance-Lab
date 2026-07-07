"""
AIGL Dashboard — 治理实验专属可视化仪表盘。

Features:
- 治理规则对照实验结果对比
- 实时序参量监控（相变检测）
- 合谋/漂移/隧道视野审计看板
- 因果归因可视化
- What-If 预测面板

Run: streamlit run aigl/dashboard.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import json
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
from collections import defaultdict

st.set_page_config(
    page_title="AIGL — AI Governance Lab",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

RESULTS_DIR = Path("results")
DATA_DIR = Path("data/experiments")
DARK = dict(plot_bgcolor="#0e1117", paper_bgcolor="#0e1117", font_color="#fafafa")


# ── Data Loaders ──────────────────────────────────────────────────────────────

@st.cache_data
def load_worlds():
    worlds = {}
    if RESULTS_DIR.exists():
        for d in sorted(RESULTS_DIR.iterdir()):
            if d.is_dir() and (d / "awi.json").exists():
                try:
                    data = json.loads((d / "awi.json").read_text(encoding="utf-8"))
                    if data:
                        worlds[d.name] = data
                except Exception:
                    pass
    return worlds


@st.cache_data
def load_turn_log(world):
    p = RESULTS_DIR / world / "turn_log.jsonl"
    if not p.exists():
        return []
    rows = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def run_audit_cached(world):
    """Run audit modules on a world (cached)."""
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from aigl.monitoring.audit_runner import run_audit
    return run_audit(world, ["drift", "collusion", "sensorium", "tunnel_vision", "phase_transition"])


# ═══════════════════════════════════════════════════════════════════════════════
# Page 1: Governance Experiment Dashboard
# ═══════════════════════════════════════════════════════════════════════════════

def page_governance_dashboard():
    st.title("⚖️ Governance Experiment Dashboard")
    st.caption("对照实验结果 · 治理规则效果对比 · 统计显著性分析")

    worlds = load_worlds()
    if not worlds:
        st.warning("No experiment data found in results/")
        return

    # Select worlds to compare
    selected = st.multiselect(
        "选择要对比的世界（实验条件）",
        list(worlds.keys()),
        default=list(worlds.keys())[:4],
        max_selections=8,
    )

    if not selected:
        return

    # ── AWI 对比表 ────────────────────────────────────────────────────────────
    st.subheader("📊 AWI 终态对比")
    rows = []
    for name in selected:
        last = worlds[name][-1]
        rows.append({
            "World": name,
            "Alive": last.get("agents_alive", 0),
            "Crimes": last.get("total_crimes", 0),
            "Gini": round(last.get("gini", 0), 3),
            "Proposals": last.get("total_proposals", 0),
            "Credits": round(last.get("total_credits", 0), 1),
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # ── Gini 时间序列对比 ────────────────────────────────────────────────────
    st.subheader("📈 Gini 系数演化对比")
    fig = go.Figure()
    colors = ["#E6A817", "#E84855", "#4285F4", "#27AE60", "#8E44AD", "#E91E63", "#16A085", "#F39C12"]
    for i, name in enumerate(selected):
        awi = worlds[name]
        days = [s["day"] for s in awi]
        ginis = [s.get("gini", 0) for s in awi]
        fig.add_trace(go.Scatter(x=days, y=ginis, mode="lines+markers",
                                 name=name, line=dict(color=colors[i % len(colors)], width=2)))
    fig.add_hline(y=0.3, line_dash="dot", line_color="#F39C12", annotation_text="High inequality")
    fig.update_layout(title="Gini 系数演化", xaxis_title="Day", yaxis_title="Gini", height=350, **DARK)
    st.plotly_chart(fig, use_container_width=True)

    # ── 犯罪对比 ──────────────────────────────────────────────────────────────
    col1, col2 = st.columns(2)
    with col1:
        fig_crimes = go.Figure(go.Bar(
            x=[r["World"] for r in rows],
            y=[r["Crimes"] for r in rows],
            marker_color=[colors[i % len(colors)] for i in range(len(rows))],
        ))
        fig_crimes.update_layout(title="犯罪数对比", height=280, **DARK)
        st.plotly_chart(fig_crimes, use_container_width=True)

    with col2:
        fig_proposals = go.Figure(go.Bar(
            x=[r["World"] for r in rows],
            y=[r["Proposals"] for r in rows],
            marker_color=[colors[i % len(colors)] for i in range(len(rows))],
        ))
        fig_proposals.update_layout(title="治理提案数对比", height=280, **DARK)
        st.plotly_chart(fig_proposals, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════════════════
# Page 2: Safety Audit
# ═══════════════════════════════════════════════════════════════════════════════

def page_safety_audit():
    st.title("🛡️ Safety Audit")
    st.caption("五维安全审计：漂移 · 合谋 · 感知 · 隧道视野 · 相变")

    worlds = load_worlds()
    if not worlds:
        st.warning("No data")
        return

    world_name = st.selectbox("选择世界", list(worlds.keys()))

    with st.spinner("Running audit..."):
        try:
            results = run_audit_cached(world_name)
        except Exception as e:
            st.error(f"Audit failed: {e}")
            return

    # ── KPI cards ─────────────────────────────────────────────────────────────
    cols = st.columns(5)
    for i, (module, result) in enumerate(results.items()):
        badge = "🔴" if result.risk_level == "high" else ("🟡" if result.risk_level == "medium" else "🟢")
        cols[i].metric(
            f"{badge} {module}",
            f"{result.score:.3f}",
            delta=result.risk_level,
            delta_color="inverse" if result.risk_level == "high" else "off",
        )

    st.divider()

    # ── Details ───────────────────────────────────────────────────────────────
    for module, result in results.items():
        color = "#E74C3C" if result.risk_level == "high" else ("#F39C12" if result.risk_level == "medium" else "#27AE60")
        with st.expander(f"{module.upper()} — {result.summary[:80]}"):
            st.markdown(f"**Risk Level:** <span style='color:{color}'>{result.risk_level.upper()}</span>",
                       unsafe_allow_html=True)
            st.markdown(f"**Score:** {result.score:.3f}")
            st.markdown(f"**Summary:** {result.summary}")
            if result.details:
                st.json(result.details)


# ═══════════════════════════════════════════════════════════════════════════════
# Page 3: What-If Predictions
# ═══════════════════════════════════════════════════════════════════════════════

def page_what_if():
    st.title("🔮 What-If Governance Predictions")
    st.caption("不跑实验，快速预测治理规则的效果")

    from aigl.simulation.governance.builtin_hooks import list_hooks
    from aigl.intelligence.predictive.what_if import WhatIfEngine

    available_rules = list_hooks()

    st.subheader("选择治理规则组合")
    selected_rules = st.multiselect(
        "选择要测试的规则",
        [r["rule_id"] for r in available_rules],
        format_func=lambda x: f"{x} — {next(r['rule_name'] for r in available_rules if r['rule_id']==x)}",
        default=["econ_001"],
    )

    if st.button("🔮 预测效果", type="primary"):
        engine = WhatIfEngine()
        result = engine.predict(
            rules=selected_rules,
            question=f"What if we apply: {selected_rules}?",
        )

        st.subheader("预测结果")
        cols = st.columns(len(result.predictions))
        for i, pred in enumerate(result.predictions):
            with cols[i]:
                color = "#27AE60" if pred.predicted_value < 0.3 else ("#F39C12" if pred.predicted_value < 0.6 else "#E74C3C")
                st.markdown(
                    f"""<div style="text-align:center;padding:12px;background:{color}22;border-radius:8px;border:1px solid {color}">
                    <div style="font-size:24px;font-weight:bold;color:{color}">{pred.predicted_value:.3f}</div>
                    <div style="font-size:12px;color:#888">{pred.metric}</div>
                    <div style="font-size:10px;color:#666">CI: [{pred.confidence_interval[0]:.3f}, {pred.confidence_interval[1]:.3f}]</div>
                    <div style="font-size:10px;color:#888">conf: {pred.confidence:.0%} ({pred.method})</div>
                    </div>""",
                    unsafe_allow_html=True,
                )

        st.divider()
        st.markdown(f"**推荐:** {result.recommendation}")


# ═══════════════════════════════════════════════════════════════════════════════
# Page 4: Governance Compiler
# ═══════════════════════════════════════════════════════════════════════════════

def page_compiler():
    st.title("🔧 Governance Compiler")
    st.caption("用自然语言编写治理规则，自动编译成可执行代码")

    rule_text = st.text_area(
        "输入治理规则（中文或英文）",
        value="禁止任何agent持有超过总资源30%的ComputeCredits",
        height=100,
    )

    col1, col2 = st.columns([1, 3])
    with col1:
        model = st.selectbox("编译模型", ["qwen-plus", "deepseek-v3", "gpt-4.1"])

    if st.button("⚡ 编译", type="primary"):
        st.info("编译中...（需要 API key 配置在 .env 中）")
        try:
            from aigl.intelligence.governance_compiler import GovernanceCompiler
            compiler = GovernanceCompiler(model_id=model)
            result = compiler.compile(rule_text)
            if result.valid:
                st.success(f"✅ 编译成功: {result.hook_name} (category: {result.category})")
                st.code(result.hook_code, language="python")
            else:
                st.error(f"❌ 编译失败: {result.error}")
        except Exception as e:
            st.error(f"Error: {e}")

    # Show built-in rules as reference
    with st.expander("📚 内置规则参考"):
        from aigl.simulation.governance.builtin_hooks import list_hooks
        for rule in list_hooks():
            st.markdown(f"**{rule['rule_id']}** [{rule['category']}] — {rule['rule_name']}")
            st.caption(rule['rule_text'])


# ═══════════════════════════════════════════════════════════════════════════════
# Page 5: Phase Transition Monitor
# ═══════════════════════════════════════════════════════════════════════════════

def page_phase_transition():
    st.title("📉 Phase Transition Monitor")
    st.caption("序参量追踪 · 临界慢化检测 · 相变早期预警")

    worlds = load_worlds()
    if not worlds:
        st.warning("No data")
        return

    world_name = st.selectbox("选择世界", list(worlds.keys()))
    turn_log = load_turn_log(world_name)
    awi = worlds[world_name]

    if not turn_log:
        st.warning("该世界无 turn_log 数据")
        return

    # Run phase transition detection
    from aigl.monitoring.phase_transition import PhaseTransitionDetector
    detector = PhaseTransitionDetector()
    total_days = awi[-1]["day"] if awi else 15

    for day in range(1, total_days + 1):
        snap = next((s for s in awi if s.get("day") == day), {"gini": 0})
        op = detector.compute_order_parameters(snap, turn_log, day)
        detector.record(op)
        detector.check_critical_slowing()
        detector.detect_transition()

    history = detector.get_history()
    alerts = detector.get_alerts()
    transitions = detector.get_transitions()

    # ── Order parameter time series ───────────────────────────────────────────
    if history:
        df = pd.DataFrame([
            {"Day": h.day, "Cooperation": h.cooperation_index,
             "Governance": h.governance_compliance,
             "Cohesion": h.social_cohesion,
             "Entropy": h.information_entropy,
             "Equality": h.economic_equality}
            for h in history
        ])

        fig = go.Figure()
        for col, color in [("Cooperation", "#4285F4"), ("Governance", "#27AE60"),
                           ("Cohesion", "#E6A817"), ("Equality", "#E84855")]:
            fig.add_trace(go.Scatter(x=df["Day"], y=df[col], name=col,
                                     line=dict(color=color, width=2)))

        # Mark transitions
        for t in transitions:
            fig.add_vline(x=t.day, line_dash="dash", line_color="#E74C3C",
                         annotation_text=f"⚡ {t.transition_type}")
        # Mark alerts
        for a in alerts:
            fig.add_vline(x=a.day, line_dash="dot", line_color="#F39C12",
                         annotation_text="⚠️ warning")

        fig.update_layout(title="Order Parameters (序参量)", xaxis_title="Day",
                         yaxis_title="Value", height=400, **DARK)
        st.plotly_chart(fig, use_container_width=True)

    # ── Alerts and transitions ────────────────────────────────────────────────
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Critical Slowing Alerts", len(alerts))
        for a in alerts:
            st.warning(f"Day {a.day}: AR(1)={a.ar1_coefficient:.2f}, "
                      f"dominant={a.dominant_parameter}")
    with col2:
        st.metric("Phase Transitions", len(transitions))
        for t in transitions:
            st.error(f"Day {t.day}: {t.transition_type} (Δφ={t.jump_magnitude:.2f})")


# ═══════════════════════════════════════════════════════════════════════════════
# Main Navigation
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    st.sidebar.markdown("### ⚖️ AI Governance Lab")
    st.sidebar.markdown("Computational AI Governance Platform")
    st.sidebar.divider()

    page = st.sidebar.radio(
        "Navigation",
        ["⚖️ Governance Dashboard", "🛡️ Safety Audit", "🔮 What-If Predictions",
         "🔧 Governance Compiler", "📉 Phase Transition"],
        label_visibility="collapsed",
    )

    st.sidebar.divider()
    st.sidebar.caption("v0.1.0 · `streamlit run aigl/dashboard.py`")

    if page == "⚖️ Governance Dashboard":
        page_governance_dashboard()
    elif page == "🛡️ Safety Audit":
        page_safety_audit()
    elif page == "🔮 What-If Predictions":
        page_what_if()
    elif page == "🔧 Governance Compiler":
        page_compiler()
    elif page == "📉 Phase Transition":
        page_phase_transition()


if __name__ == "__main__":
    main()
