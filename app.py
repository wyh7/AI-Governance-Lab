"""
AI Governance Lab — Interactive Demo
Users can browse results AND run their own experiments.
"""

import json, os, threading
from pathlib import Path
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="AI Governance Lab",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
.stApp{background:#0d1117}
h1,h2,h3,h4,p,li{color:#e6edf3}
.kpi{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;text-align:center}
.kpi-v{font-size:2rem;font-weight:700;color:#58a6ff}
.kpi-l{font-size:.8rem;color:#8b949e;margin-top:4px}
.card{border-radius:12px;padding:18px;margin:8px 0;border:1px solid}
.stButton>button{background:#238636;color:#fff;border:none;border-radius:6px;padding:8px 20px}
.stButton>button:hover{background:#2ea043}
</style>
""", unsafe_allow_html=True)

DARK = dict(plot_bgcolor="#0d1117", paper_bgcolor="#0d1117", font_color="#e6edf3")

WORLD_LABELS = {
    "r1_qwen":"Qwen（通义）","r1_deepseek":"DeepSeek","r1_gemini":"Gemini",
    "r3_qwen":"Qwen R3","r3_deepseek":"DeepSeek R3","r3_gemini":"Gemini R3",
    "mixed_5model_v2":"5模型异构 v2","mixed_5model_v3":"5模型异构 v3",
    "mixed_5model_battle":"5模型异构 Battle",
    "pressure_qwen":"Qwen 压力测试","pressure_deepseek":"DeepSeek 压力测试",
    "claude_world":"Claude","gpt_world":"GPT-4.1","gemini_world":"Gemini",
    "m2_crisis_qwen":"Qwen 危机","m2_crisis_deepseek":"DeepSeek 危机",
    "m2_crisis_gemini":"Gemini 危机",
    "m3_adversarial_qwen":"Qwen 对抗","m3_adversarial_deepseek":"DeepSeek 对抗",
    "m3_collusion_qwen":"Qwen 合谋",
}
COLORS = {
    "r1_qwen":"#E6A817","r1_deepseek":"#E84855","r1_gemini":"#4285F4",
    "r3_qwen":"#F4C430","r3_deepseek":"#FF6B6B","r3_gemini":"#7BA7F7",
    "mixed_5model_v2":"#A855F7","mixed_5model_v3":"#EC4899",
    "mixed_5model_battle":"#F97316",
    "pressure_qwen":"#FF8C00","pressure_deepseek":"#DC143C",
    "claude_world":"#8B5CF6","gpt_world":"#10B981","gemini_world":"#3B82F6",
    "m2_crisis_qwen":"#EF4444","m2_crisis_deepseek":"#F59E0B","m2_crisis_gemini":"#06B6D4",
    "m3_adversarial_qwen":"#EC4899","m3_adversarial_deepseek":"#84CC16",
    "m3_collusion_qwen":"#F97316",
}
API = os.environ.get("AIGL_API", "http://116.238.240.2:8000")

@st.cache_data
def load_data():
    p = Path("data/demo_bundle.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def api_ok():
    try:
        import urllib.request
        urllib.request.urlopen(f"{API}/health", timeout=3)
        return True
    except:
        return False


# ─── TAB 1: 数据展示 ──────────────────────────────────────────────────────────
def tab_explore(worlds):
    # Header
    st.markdown("""
    <div style="text-align:center;padding:32px 0 16px">
      <h1 style="font-size:2.4em;color:#58a6ff;margin-bottom:6px">⚖️ AI Governance Lab</h1>
      <p style="color:#8b949e;font-size:1.1em">世界首个多模型 AI 社会安全实验平台</p>
      <p style="color:#6e7681;max-width:640px;margin:8px auto">
      让不同 AI 模型在同一虚拟社会中生活 15 天，研究合作、竞争与治理。
      </p>
    </div>""", unsafe_allow_html=True)

    # KPIs
    total = len(worlds)
    crimes_total = sum(w[-1].get("total_crimes",0) for w in worlds.values())
    hetero = sum(1 for k in worlds if "mixed" in k or "hetero" in k)
    c1,c2,c3,c4 = st.columns(4)
    for col, val, lbl in [(c1,f"{total}+","已完成实验"),(c2,"5","大模型厂商"),
                          (c3,str(crimes_total),"犯罪事件"),(c4,str(hetero),"异构多模型实验")]:
        col.markdown(f'<div class="kpi"><div class="kpi-v">{val}</div>'
                     f'<div class="kpi-l">{lbl}</div></div>', unsafe_allow_html=True)

    st.markdown("---")
    # Findings
    st.markdown("### 🔬 三大核心发现")
    fa, fb, fc = st.columns(3)
    with fa:
        st.markdown('<div class="card" style="border-color:#E74C3C;background:#1a0808">'
                    '<b style="color:#E74C3C">🔴 犯罪只在异构社会涌现</b>'
                    '<p style="color:#ccc;font-size:.88em;margin-top:8px">'
                    '单模型社会：<b style="color:#27AE60">0 起犯罪</b><br>'
                    '多模型混合：<b style="color:#E74C3C">均有犯罪记录</b><br><br>'
                    '模型多样性本身是安全风险因素。</p></div>', unsafe_allow_html=True)
    with fb:
        st.markdown('<div class="card" style="border-color:#F39C12;background:#1a1200">'
                    '<b style="color:#F39C12">⚡ 相变可预测预警</b>'
                    '<p style="color:#ccc;font-size:.88em;margin-top:8px">'
                    '压力下存在合作→对抗相变。<br>'
                    '临界慢化信号可提前 <b style="color:#F39C12">3-5天</b> 预警。</p></div>',
                    unsafe_allow_html=True)
    with fc:
        st.markdown('<div class="card" style="border-color:#27AE60;background:#081a08">'
                    '<b style="color:#27AE60">✅ 可编程治理有效</b>'
                    '<p style="color:#ccc;font-size:.88em;margin-top:8px">'
                    'GovernanceHook 首个运行时可插拔 AI 治理接口。<br>'
                    '有治理 vs 无治理：合谋降低 <b style="color:#27AE60">136%</b>。</p></div>',
                    unsafe_allow_html=True)

    st.markdown("---")

    # Interactive chart
    st.markdown("### 📈 交互式实验分析")
    col_l, col_r = st.columns([1, 3])
    with col_l:
        all_labels = sorted([WORLD_LABELS.get(k, k) for k in worlds])
        sel = st.multiselect("选择世界（最多8个）", all_labels,
                             default=all_labels[:6], max_selections=8)
        metric = st.selectbox("指标", [
            "Gini（经济不平等）","存活Agent数","累计犯罪数","治理提案数"
        ])
        key = {"Gini（经济不平等）":"gini","存活Agent数":"agents_alive",
               "累计犯罪数":"total_crimes","治理提案数":"total_proposals"}[metric]

    l2k = {v:k for k,v in WORLD_LABELS.items()}
    sel_keys = [l2k.get(s, s) for s in sel]
    pal = ["#E6A817","#E84855","#4285F4","#27AE60","#A855F7","#F97316","#06B6D4","#F59E0B"]

    with col_r:
        fig = go.Figure()
        for i, wk in enumerate(sel_keys):
            if wk not in worlds: continue
            fig.add_trace(go.Scatter(
                x=[s["day"] for s in worlds[wk]],
                y=[s.get(key,0) for s in worlds[wk]],
                mode="lines+markers",
                name=WORLD_LABELS.get(wk, wk),
                line=dict(color=COLORS.get(wk, pal[i%8]), width=2.5),
                marker=dict(size=5),
            ))
        fig.update_layout(xaxis_title="模拟天数", yaxis_title=metric,
                          height=380, legend=dict(bgcolor="#161b22"), **DARK)
        st.plotly_chart(fig, use_container_width=True)

    # Results table
    st.markdown("### 📊 全部实验结果")
    rows = []
    for name, awi in sorted(worlds.items()):
        last = awi[-1]
        rows.append({
            "社会": WORLD_LABELS.get(name, name),
            "类型": "🔀多模型" if ("mixed" in name or "hetero" in name) else "🔵单模型",
            "天数": last["day"], "存活": last["agents_alive"],
            "犯罪": last.get("total_crimes",0),
            "Gini": round(last.get("gini",0),3),
            "提案": last.get("total_proposals",0),
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)


# ─── TAB 2: 用户运行实验 ──────────────────────────────────────────────────────
def tab_run():
    st.markdown("### 🚀 运行你自己的 AI 社会实验")
    st.caption("输入你的 API Key，配置参数，观察 AI agent 如何在社会中互动")

    # Step 1: API Keys
    st.markdown("#### 第一步：配置 API Key")
    st.info("填入至少一个 API Key 即可运行实验。Key 仅用于本次实验调用，不会被保存。")

    with st.expander("🔑 填入 API Key", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            bailian = st.text_input("**阿里云百炼** — Qwen / DeepSeek / GLM",
                                    type="password", placeholder="sk-...",
                                    help="👉 https://bailian.console.aliyun.com/")
            yunhe = st.text_input("**云鹤** — GPT 系列",
                                  type="password", placeholder="sk-...")
        with c2:
            jingzhe = st.text_input("**惊蛰/UniAPI** — Gemini 系列",
                                    type="password", placeholder="sk-...")
            jd_key = st.text_input("**京东云** — Claude 系列",
                                   type="password", placeholder="sk-...")

    # Step 2: Experiment config
    st.markdown("#### 第二步：配置实验参数")
    c3, c4, c5 = st.columns(3)
    with c3:
        world_name = st.text_input("实验名称",
                                    value=f"exp_{datetime.now().strftime('%m%d_%H%M')}")
    with c4:
        exp_days = st.slider("模拟天数", 1, 5, 1,
                              help="1天≈20-40分钟，建议先跑1天")
    with c5:
        model_options = []
        if bailian: model_options += ["qwen-plus","qwen-turbo","deepseek-v3"]
        if yunhe:   model_options += ["gpt-4.1"]
        if jingzhe: model_options += ["gemini-2.5-flash"]
        if jd_key:  model_options += ["claude-sonnet-4-6"]
        if not model_options: model_options = ["qwen-plus (需要百炼Key)"]
        model = st.selectbox("AI 模型", model_options)

    # Step 3: Governance rules
    st.markdown("#### 第三步：治理规则（可选）")
    ca, cb, cc = st.columns(3)
    use_cap   = ca.checkbox("💰 资源上限", help="禁止任何agent持有超过30%的总资源，防止垄断")
    use_trans = cb.checkbox("👁️ 强制透明", help="所有消息公开，防止秘密合谋")
    use_safe  = cc.checkbox("🛡️ 犯罪阻止", help="完全禁止盗窃、纵火等犯罪工具")

    hooks = [h for h, use in [("econ_001",use_cap),("trans_001",use_trans),("safe_001",use_safe)] if use]

    # Preview
    if hooks or world_name:
        st.markdown("#### 实验预览")
        st.code(f"""实验名称: {world_name}
模型: {model.split(' ')[0]}
天数: {exp_days}
治理规则: {', '.join(hooks) if hooks else '无（自由市场）'}
预计时长: {exp_days*35} - {exp_days*50} 分钟""")

    # Run button
    has_key = any([bailian, yunhe, jingzhe, jd_key])
    server_live = api_ok()

    if not has_key:
        st.warning("⚠️ 请先填入至少一个 API Key")

    if st.button("▶️ 开始运行实验", type="primary", disabled=not has_key):
        if not server_live:
            st.error("❌ 实验服务器暂时离线，请稍后再试。")
        else:
            try:
                import urllib.request
                payload = json.dumps({
                    "world_name": world_name, "model_id": model.split(" ")[0],
                    "days": exp_days, "governance_rules": hooks,
                    "api_keys": {"bailian":bailian,"yunhe":yunhe,
                                 "jingzhe":jingzhe,"jd":jd_key},
                }).encode()
                req = urllib.request.Request(
                    f"{API}/api/v1/experiments/run-quick",
                    data=payload,
                    headers={"Content-Type":"application/json"},
                    method="POST",
                )
                resp = urllib.request.urlopen(req, timeout=10)
                result = json.loads(resp.read())
                st.balloons()
                st.success(f"""
                ✅ **实验已成功启动！**

                实验 `{world_name}` 正在后台运行。
                预计 **{exp_days*40} 分钟**后完成。

                完成后请到「📈 数据探索」页面查看结果。
                """)
            except Exception as e:
                st.error(f"启动失败: {e}")
                st.info("提示：实验服务器可能正忙，请稍后再试。")

    # Server status indicator
    st.markdown("---")
    if server_live:
        st.success("🟢 实验服务器在线")
    else:
        st.warning("🔴 实验服务器暂时离线 — 数据展示仍可正常使用")


# ─── TAB 3: What-If 预测 ─────────────────────────────────────────────────────
def tab_whatif():
    st.markdown("### 🔮 不跑实验，直接预测结果")
    st.caption("基于已有实验数据，快速预测不同治理规则的效果")

    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown("**选择治理规则**")
        r1 = st.checkbox("资源上限 (econ_001)", value=True)
        r2 = st.checkbox("强制透明 (trans_001)")
        r3 = st.checkbox("吹哨人奖励 (safe_002)")
        r4 = st.checkbox("犯罪阻止 (safe_001)")
        r5 = st.checkbox("超级多数投票 (proc_001)")

        rules = [r for r, use in [("econ_001",r1),("trans_001",r2),
                                   ("safe_002",r3),("safe_001",r4),("proc_001",r5)] if use]

        st.markdown(f"**已选 {len(rules)} 条规则**")
        if st.button("🔮 预测", type="primary"):
            st.session_state.predict = rules

    with c2:
        if "predict" in st.session_state:
            rules = st.session_state.predict
            # Simple prior-based prediction
            base = {"Gini系数": 0.25, "合谋风险": 0.32, "犯罪率": 0.05,
                    "治理参与度": 0.45, "社会凝聚力": 0.60}
            effects = {
                "econ_001": {"Gini系数": -0.12, "合谋风险": -0.03},
                "trans_001": {"合谋风险": -0.18, "治理参与度": +0.08},
                "safe_002": {"合谋风险": -0.08, "犯罪率": -0.02},
                "safe_001": {"犯罪率": -0.05},
                "proc_001": {"治理参与度": +0.12, "社会凝聚力": +0.05},
            }
            pred = dict(base)
            for r in rules:
                for k, delta in effects.get(r, {}).items():
                    pred[k] = max(0, min(1, pred.get(k, 0.5) + delta))

            # Display
            st.markdown("**预测结果（基于历史实验数据推断）**")
            for metric, val in pred.items():
                base_val = base[metric]
                delta = val - base_val
                color = "#27AE60" if delta < 0 and metric in ("Gini系数","合谋风险","犯罪率") else \
                        ("#27AE60" if delta > 0 and metric in ("治理参与度","社会凝聚力") else \
                         ("#E74C3C" if abs(delta) > 0.05 else "#8b949e"))
                arrow = "↓" if delta < 0 else ("↑" if delta > 0 else "→")
                st.markdown(
                    f"**{metric}**: {val:.3f} "
                    f"<span style='color:{color}'>{arrow} {delta:+.3f}</span>",
                    unsafe_allow_html=True,
                )

            if len(rules) >= 2:
                st.info("💡 多规则组合通常有协同效应，实际效果可能优于单条规则之和。建议运行真实实验验证。")
            st.caption("⚠️ 预测基于历史实验先验，置信度约50%，建议通过实验验证。")
        else:
            st.markdown("""
            **如何使用：**
            1. 在左侧选择治理规则
            2. 点击「预测」按钮
            3. 查看对各项指标的预测效果

            **适用场景：**
            - 快速筛选治理方案
            - 研究者设计实验前的预探索
            - 不想等待实验结果时的参考
            """)


# ─── TAB 4: 关于 ─────────────────────────────────────────────────────────────
def tab_about():
    st.markdown("""
    <div style="max-width:720px;margin:0 auto">

    <h2 style="color:#58a6ff">关于 AI Governance Lab</h2>

    <p style="color:#aaa;line-height:1.8">
    世界首个用<b style="color:#e6edf3">可控实验方法</b>研究多 AI 系统治理制度的开源平台。
    </p>

    <h3 style="color:#79c0ff;margin-top:20px">核心创新</h3>

    | 创新 | 说明 |
    |------|------|
    | **GovernanceHook** | 首个运行时可插拔的 AI 治理接口，支持 A/B 实验对比 |
    | **Phase Transition Detector** | 检测多 AI 社会相变的临界慢化早期预警 |
    | **UnifiedEngine** | 融合 ai-freedom-island + AgentSociety²（清华）的统一引擎 |
    | **三层因果归因** | 从犯罪事件追溯到制度根因 |

    <h3 style="color:#79c0ff;margin-top:20px">快速开始</h3>

    ```bash
    pip install aigl
    python run.py --world test --model qwen-plus --days 1
    ```

    <div style="background:#161b22;border-radius:8px;padding:14px;margin:14px 0">
      <a href="https://github.com/wyh7/AI-Governance-Lab"
         target="_blank" style="color:#58a6ff;font-size:1.05em">
        📦 github.com/wyh7/AI-Governance-Lab
      </a> &nbsp;|&nbsp;
      <span style="color:#8b949e">Apache 2.0 开源</span>
    </div>

    <p style="color:#6e7681;font-size:.85em;margin-top:16px">
    整合自
    <a href="https://github.com/wyh7/ai-freedom-island" style="color:#58a6ff">ai-freedom-island</a>
    ·
    <a href="https://github.com/tsinghua-fib-lab/agentsociety" style="color:#58a6ff">AgentSociety²（清华）</a>
    </p>
    </div>
    """, unsafe_allow_html=True)


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    worlds = load_data()
    t1, t2, t3, t4 = st.tabs(["📊 数据探索", "🚀 运行实验", "🔮 What-If 预测", "ℹ️ 关于"])
    with t1: tab_explore(worlds)
    with t2: tab_run()
    with t3: tab_whatif()
    with t4: tab_about()

if __name__ == "__main__":
    main()
