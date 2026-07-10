"""
AI Governance Lab — Public Demo (Streamlit Cloud compatible)
Loads pre-computed experiment data from data/demo_bundle.json
Users can also run their own experiments via our API.

Deploy to Streamlit Cloud:
  App file: app.py
  GitHub: github.com/wyh7/AI-Governance-Lab
"""

import json
import os
import subprocess
import sys
import threading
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

# ── Styles ────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.stApp { background: #0d1117; }
h1,h2,h3,h4,p,li { color: #e6edf3; }
.metric-card {
    background: #161b22; border: 1px solid #30363d;
    border-radius: 10px; padding: 16px; text-align: center; margin: 4px;
}
.metric-val { font-size: 2rem; font-weight: 700; color: #58a6ff; }
.metric-lbl { font-size: 0.8rem; color: #8b949e; margin-top: 4px; }
.find-card { border-radius: 12px; padding: 18px; margin: 8px 0; border: 1px solid; }
div[data-testid="stTabs"] button { color: #8b949e; }
div[data-testid="stTabs"] button[aria-selected="true"] { color: #58a6ff; }
</style>
""", unsafe_allow_html=True)

DARK = dict(plot_bgcolor="#0d1117", paper_bgcolor="#0d1117", font_color="#e6edf3")

WORLD_LABELS = {
    "r1_qwen":            "Qwen（通义千问）",
    "r1_deepseek":        "DeepSeek",
    "r1_gemini":          "Gemini（谷歌）",
    "r3_qwen":            "Qwen — 第3轮",
    "r3_deepseek":        "DeepSeek — 第3轮",
    "r3_gemini":          "Gemini — 第3轮",
    "mixed_5model_v2":    "5模型异构 v2",
    "mixed_5model_v3":    "5模型异构 v3",
    "mixed_5model_battle":"5模型异构 Battle",
    "pressure_qwen":      "Qwen 压力测试",
    "pressure_deepseek":  "DeepSeek 压力测试",
}

MODEL_COLORS = {
    "r1_qwen":"#E6A817","r1_deepseek":"#E84855","r1_gemini":"#4285F4",
    "r3_qwen":"#F4C430","r3_deepseek":"#FF6B6B","r3_gemini":"#7BA7F7",
    "mixed_5model_v2":"#A855F7","mixed_5model_v3":"#EC4899",
    "mixed_5model_battle":"#F97316",
    "pressure_qwen":"#FF8C00","pressure_deepseek":"#DC143C",
}

API_SERVER = os.environ.get("AIGL_API_SERVER", "http://116.238.240.2:8000")


# ── Data ──────────────────────────────────────────────────────────────────────
@st.cache_data
def load_demo_data():
    """Load pre-computed experiment results from bundle."""
    bundle_path = Path("data/demo_bundle.json")
    if bundle_path.exists():
        return json.loads(bundle_path.read_text(encoding="utf-8"))
    # Fallback: try loading from results/ directly
    worlds = {}
    results_dir = Path("results")
    if results_dir.exists():
        for d in sorted(results_dir.iterdir()):
            if d.is_dir():
                p = d / "awi.json"
                if p.exists():
                    try:
                        data = json.loads(p.read_text(encoding="utf-8"))
                        if data and data[-1]["day"] >= 3:
                            worlds[d.name] = data
                    except Exception:
                        pass
    return worlds


def api_status() -> bool:
    """Check if the API server is reachable."""
    try:
        import urllib.request
        urllib.request.urlopen(f"{API_SERVER}/health", timeout=3)
        return True
    except Exception:
        return False


# ── Page: Home ────────────────────────────────────────────────────────────────
def page_home(worlds):
    st.markdown("""
    <div style="text-align:center;padding:36px 0 20px">
      <h1 style="font-size:2.5em;color:#58a6ff;margin-bottom:8px">
        ⚖️ AI Governance Lab
      </h1>
      <p style="font-size:1.15em;color:#8b949e;margin-bottom:6px">
        世界首个多模型 AI 社会安全实验平台
      </p>
      <p style="color:#6e7681;max-width:660px;margin:0 auto;line-height:1.75">
        让来自不同厂商的 AI agent 在同一个虚拟社会中生活 15 天，
        用受控实验研究它们如何合作、竞争——甚至犯罪。
      </p>
    </div>
    """, unsafe_allow_html=True)

    # KPI row
    total_worlds = len(worlds)
    total_crimes = sum(w[-1].get("total_crimes", 0) for w in worlds.values())
    hetero_n = sum(1 for k in worlds if "mixed" in k or "hetero" in k)
    c1, c2, c3, c4 = st.columns(4)
    for col, val, lbl in [
        (c1, f"{total_worlds}+", "已完成实验"),
        (c2, "5",              "大模型厂商"),
        (c3, str(total_crimes), "犯罪事件记录"),
        (c4, str(hetero_n),    "异构多模型实验"),
    ]:
        col.markdown(f"""
        <div class="metric-card">
          <div class="metric-val">{val}</div>
          <div class="metric-lbl">{lbl}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### 🔬 三大核心发现")
    fa, fb, fc = st.columns(3)
    with fa:
        st.markdown("""
        <div class="find-card" style="border-color:#E74C3C;background:#1a0a0a">
          <b style="font-size:1.3em">🔴</b><br>
          <b style="color:#E74C3C">发现一：犯罪只在异构社会涌现</b>
          <p style="color:#ccc;font-size:0.88em;margin-top:8px">
          12 个单模型社会：<b style="color:#27AE60">0 起犯罪</b><br>
          多模型混合社会：<b style="color:#E74C3C">均有犯罪记录</b><br><br>
          模型多样性本身是安全风险因素。
          "安全是生态系统属性，不是单个模型属性。"
          </p>
        </div>""", unsafe_allow_html=True)
    with fb:
        st.markdown("""
        <div class="find-card" style="border-color:#F39C12;background:#1a1200">
          <b style="font-size:1.3em">⚡</b><br>
          <b style="color:#F39C12">发现二：AI 社会相变可预测</b>
          <p style="color:#ccc;font-size:0.88em;margin-top:8px">
          压力下合作态→对抗态的相变存在<b style="color:#F39C12">临界慢化</b>早期预警信号。<br><br>
          可在相变发生前 3-5 天检测到 AR(1)→1，
          提前触发治理干预。
          </p>
        </div>""", unsafe_allow_html=True)
    with fc:
        st.markdown("""
        <div class="find-card" style="border-color:#27AE60;background:#0a1a0a">
          <b style="font-size:1.3em">✅</b><br>
          <b style="color:#27AE60">发现三：可编程治理有效</b>
          <p style="color:#ccc;font-size:0.88em;margin-top:8px">
          GovernanceHook——首个运行时可插拔的 AI 治理接口。<br><br>
          有治理 vs 无治理：合谋风险降低 <b style="color:#27AE60">136%</b>，
          Gini 系数显著下降。
          </p>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("### 📊 全部实验结果")
    rows = []
    for name, awi in sorted(worlds.items()):
        last = awi[-1]
        rows.append({
            "社会名称": WORLD_LABELS.get(name, name),
            "类型": "🔀 多模型" if ("mixed" in name or "hetero" in name) else "🔵 单模型",
            "天数": last["day"],
            "存活": f"{last['agents_alive']}/10",
            "犯罪": last.get("total_crimes", 0),
            "Gini": round(last.get("gini", 0), 3),
            "提案": last.get("total_proposals", 0),
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)


# ── Page: Explore ─────────────────────────────────────────────────────────────
def page_explore(worlds):
    st.markdown("### 📈 交互式探索")
    st.caption("选择世界和指标，深入分析 AI 社会演化过程")

    col_l, col_r = st.columns([1, 3])
    with col_l:
        all_labels = [WORLD_LABELS.get(k, k) for k in sorted(worlds.keys())]
        sel = st.multiselect("选择世界（最多6个）", all_labels,
                             default=all_labels[:5], max_selections=6)
        metric = st.selectbox("指标", [
            "Gini（经济不平等）", "存活Agent数", "累计犯罪数", "治理提案数",
        ])
        key_map = {
            "Gini（经济不平等）": "gini",
            "存活Agent数": "agents_alive",
            "累计犯罪数": "total_crimes",
            "治理提案数": "total_proposals",
        }
        key = key_map[metric]

    label_to_key = {v: k for k, v in WORLD_LABELS.items()}
    sel_keys = [label_to_key.get(s, s) for s in sel]
    palette = ["#E6A817","#E84855","#4285F4","#27AE60","#A855F7","#F97316"]

    with col_r:
        fig = go.Figure()
        for i, wk in enumerate(sel_keys):
            if wk not in worlds:
                continue
            awi = worlds[wk]
            fig.add_trace(go.Scatter(
                x=[s["day"] for s in awi],
                y=[s.get(key, 0) for s in awi],
                mode="lines+markers",
                name=WORLD_LABELS.get(wk, wk),
                line=dict(color=MODEL_COLORS.get(wk, palette[i % 6]), width=2.5),
                marker=dict(size=5),
            ))
        fig.update_layout(title=f"{metric} 时间序列", xaxis_title="模拟天数",
                          height=380, legend=dict(bgcolor="#161b22"), **DARK)
        st.plotly_chart(fig, use_container_width=True)

    # Gini bar
    st.markdown("#### 终态 Gini 系数对比")
    gini_rows = [{"世界": WORLD_LABELS.get(wk, wk),
                  "Gini": round(worlds[wk][-1].get("gini", 0), 3),
                  "有无犯罪": "🔴 有犯罪" if worlds[wk][-1].get("total_crimes", 0) > 0 else "🟢 无犯罪"}
                 for wk in sel_keys if wk in worlds]
    if gini_rows:
        gdf = pd.DataFrame(gini_rows).sort_values("Gini", ascending=True)
        fig2 = px.bar(gdf, y="世界", x="Gini", orientation="h", color="有无犯罪",
                      color_discrete_map={"🔴 有犯罪": "#E74C3C", "🟢 无犯罪": "#27AE60"})
        fig2.add_vline(x=0.3, line_dash="dot", line_color="#F39C12",
                       annotation_text="⚠️ 高不平等阈值")
        fig2.update_layout(height=max(250, len(gdf) * 35), **DARK)
        st.plotly_chart(fig2, use_container_width=True)


# ── Page: Run Experiment ──────────────────────────────────────────────────────
def page_run(worlds):
    st.markdown("### 🚀 运行你自己的实验")

    live = api_status()
    if live:
        st.success("✅ 实验服务器在线，可以运行实验")
    else:
        st.warning("⚠️ 实验服务器暂时离线。可以浏览左侧已有实验数据，或稍后再试。")

    st.info("""
    **工作流程**：填入 API Key → 选择模型 → 配置参数 → 点击运行 → 等待结果

    实验在后台运行（1天约需 20-40 分钟），完成后在「探索分析」页面查看。
    """)

    # API Keys
    st.markdown("#### 🔑 API Key（至少填一个）")
    c1, c2 = st.columns(2)
    with c1:
        bailian = st.text_input(
            "阿里云百炼 Key（Qwen / DeepSeek / GLM）",
            type="password", placeholder="sk-...",
            help="https://bailian.console.aliyun.com/",
        )
        yunhe = st.text_input(
            "云鹤 Key（GPT 系列）",
            type="password", placeholder="sk-...",
        )
    with c2:
        jingzhe = st.text_input(
            "惊蛰 Key（Gemini 系列）",
            type="password", placeholder="sk-...",
        )
        st.caption("💡 只填一个即可运行单模型实验")

    # Config
    st.markdown("#### ⚙️ 实验参数")
    c3, c4, c5 = st.columns(3)
    with c3:
        world_name = st.text_input(
            "实验名称",
            value=f"user_{datetime.now().strftime('%m%d_%H%M')}",
        )
    with c4:
        days = st.slider("模拟天数", 1, 5, 1,
                         help="建议先跑1天（约30分钟）验证")
    with c5:
        model = st.selectbox("AI 模型", [
            "qwen-plus", "qwen-turbo", "deepseek-v3",
            "gpt-4.1", "gemini-2.5-flash",
        ])

    # Governance
    st.markdown("#### 🔧 治理规则（可选）")
    ca, cb, cc = st.columns(3)
    use_cap   = ca.checkbox("资源上限（防垄断）")
    use_trans = cb.checkbox("强制透明（防合谋）")
    use_safe  = cc.checkbox("犯罪阻止")

    hooks = []
    if use_cap:   hooks.append("econ_001")
    if use_trans: hooks.append("trans_001")
    if use_safe:  hooks.append("safe_001")

    has_key = any([bailian, yunhe, jingzhe])

    if st.button("▶️ 运行实验", type="primary", disabled=not has_key):
        if not live:
            st.error("实验服务器离线，无法运行。请稍后再试。")
        else:
            # Call API
            import json as _json
            try:
                import urllib.request, urllib.parse
                payload = _json.dumps({
                    "world_name": world_name,
                    "model_id": model,
                    "days": days,
                    "governance_rules": hooks,
                    "api_keys": {
                        "bailian": bailian,
                        "yunhe": yunhe,
                        "jingzhe": jingzhe,
                    },
                }).encode()
                req = urllib.request.Request(
                    f"{API_SERVER}/api/v1/experiments/run-quick",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                resp = urllib.request.urlopen(req, timeout=10)
                result = _json.loads(resp.read())
                st.success(f"""
                ✅ **实验已启动！**

                - 名称: `{world_name}`
                - 模型: `{model}`  |  天数: `{days}`
                - 治理规则: `{', '.join(hooks) or '无'}`
                - 预计完成: **{days * 35} 分钟**

                完成后请到「📈 探索分析」页面查看结果。
                """)
            except Exception as e:
                st.error(f"启动失败: {e}\n\n请检查 API Key 是否正确。")

    if not has_key:
        st.caption("⚠️ 请填入至少一个 API Key")

    # Show user's past experiments
    user_worlds = {k: v for k, v in worlds.items() if k.startswith("user_") or k not in WORLD_LABELS}
    if user_worlds:
        st.markdown("---")
        st.markdown("#### 📋 历史实验")
        hist_rows = []
        for name, awi in sorted(user_worlds.items()):
            last = awi[-1]
            hist_rows.append({
                "名称": name, "天数": last["day"],
                "存活": last["agents_alive"], "犯罪": last.get("total_crimes", 0),
                "Gini": round(last.get("gini", 0), 3),
            })
        st.dataframe(pd.DataFrame(hist_rows), use_container_width=True, hide_index=True)


# ── Page: About ───────────────────────────────────────────────────────────────
def page_about():
    st.markdown("""
    <div style="max-width:740px;margin:0 auto">

    <h2 style="color:#58a6ff">关于 AI Governance Lab</h2>

    <p style="color:#aaa;line-height:1.8">
    AI Governance Lab (AIGL) 是世界首个用<b style="color:#e6edf3">可控实验方法</b>
    研究多 AI 系统治理制度的开源平台。
    </p>

    <h3 style="color:#79c0ff;margin-top:24px">我们做什么</h3>
    <p style="color:#aaa;line-height:1.8">
    让来自不同厂商的 AI agent（Qwen、DeepSeek、GPT、Gemini）在同一个模拟社会中
    运行 15 天，通过统计实验研究它们如何自组织、如何被治理规则影响，
    以及在什么条件下社会会发生"相变"（从合作到对抗）。
    </p>

    <h3 style="color:#79c0ff;margin-top:24px">核心创新</h3>

    | 创新点 | 说明 |
    |--------|------|
    | **GovernanceHook** | 首个运行时可插拔的 AI 治理接口，支持 A/B 实验 |
    | **Phase Transition Detector** | 检测多 AI 社会相变的临界慢化早期预警 |
    | **UnifiedEngine** | 融合 ai-freedom-island + AgentSociety² 的统一仿真引擎 |
    | **3 层因果归因** | 从犯罪事件追溯到制度根因 |

    <h3 style="color:#79c0ff;margin-top:24px">使用方法</h3>

    ```bash
    # 安装
    pip install aigl

    # 运行你的第一个实验
    python run.py --world test --model qwen-plus --days 1
    ```

    <div style="background:#161b22;border-radius:8px;padding:16px;margin:16px 0">
      <a href="https://github.com/wyh7/AI-Governance-Lab" target="_blank"
         style="color:#58a6ff;font-size:1.1em">
        📦 github.com/wyh7/AI-Governance-Lab
      </a>
      &nbsp;&nbsp;
      <span style="color:#30363d">|</span>
      &nbsp;&nbsp;
      <span style="color:#8b949e">Apache 2.0 开源</span>
    </div>

    <p style="color:#6e7681;font-size:0.85em;margin-top:20px">
    整合自
    <a href="https://github.com/wyh7/ai-freedom-island" style="color:#58a6ff">ai-freedom-island</a>
    ·
    <a href="https://github.com/tsinghua-fib-lab/agentsociety" style="color:#58a6ff">AgentSociety²（清华）</a>
    </p>

    </div>
    """, unsafe_allow_html=True)


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    worlds = load_demo_data()

    tabs = st.tabs([
        "🏠 首页",
        "📈 探索分析",
        "🚀 运行实验",
        "ℹ️ 关于",
    ])

    with tabs[0]:
        page_home(worlds)
    with tabs[1]:
        page_explore(worlds)
    with tabs[2]:
        page_run(worlds)
    with tabs[3]:
        page_about()


if __name__ == "__main__":
    main()
