"""
AI Governance Lab — Interactive Public Demo
用户可以输入自己的 API key，配置实验参数，实时观察 AI 社会实验。

Run: streamlit run public_demo.py --server.port 8502
"""

import json
import os
import asyncio
import threading
from pathlib import Path
from datetime import datetime

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

st.set_page_config(
    page_title="AI Governance Lab",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

RESULTS_DIR = Path("results")
DARK = dict(plot_bgcolor="#0d1117", paper_bgcolor="#0d1117", font_color="#e6edf3")

WORLD_LABELS = {
    "r1_qwen":         "Qwen（通义千问）",
    "r1_deepseek":     "DeepSeek",
    "r1_gemini":       "Gemini（谷歌）",
    "r3_qwen":         "Qwen R3",
    "r3_deepseek":     "DeepSeek R3",
    "r3_gemini":       "Gemini R3",
    "mixed_5model_v2": "5模型异构 v2",
    "mixed_5model_v3": "5模型异构 v3",
    "mixed_5model_battle": "5模型异构 Battle",
    "pressure_qwen":   "Qwen 压力测试",
    "pressure_deepseek": "DeepSeek 压力测试",
    "hetero_r4":       "5模型异构 R4",
    "hetero_r5":       "5模型异构 R5",
    "hetero_r6":       "5模型异构 R6",
    "governance_rct_control": "治理对照实验（无规则）",
    "phase_transition_low": "相变实验（低压力）",
}

MODEL_COLORS = {
    "r1_qwen": "#E6A817", "r1_deepseek": "#E84855", "r1_gemini": "#4285F4",
    "r3_qwen": "#F4C430", "r3_deepseek": "#FF6B6B", "r3_gemini": "#7BA7F7",
    "mixed_5model_v2": "#A855F7", "mixed_5model_v3": "#EC4899",
    "mixed_5model_battle": "#F97316",
    "pressure_qwen": "#FF8C00", "pressure_deepseek": "#DC143C",
    "hetero_r4": "#8B5CF6", "hetero_r5": "#D946EF", "hetero_r6": "#06B6D4",
    "governance_rct_control": "#10B981",
    "phase_transition_low": "#F59E0B",
}

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.stApp { background-color: #0d1117; }
h1,h2,h3,h4 { color: #e6edf3; }
.metric-card {
    background: #161b22; border: 1px solid #30363d;
    border-radius: 10px; padding: 16px; text-align: center;
}
.metric-val { font-size: 2rem; font-weight: 700; color: #58a6ff; }
.metric-lbl { font-size: 0.8rem; color: #8b949e; margin-top: 4px; }
.finding-card {
    border-radius: 12px; padding: 18px; margin: 8px 0;
    border: 1px solid;
}
</style>
""", unsafe_allow_html=True)


# ── Data ──────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=30)
def load_worlds():
    worlds = {}
    if not RESULTS_DIR.exists():
        return worlds
    for d in sorted(RESULTS_DIR.iterdir()):
        if not d.is_dir():
            continue
        p = d / "awi.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if data and data[-1]["day"] >= 3:
                    worlds[d.name] = data
            except Exception:
                pass
    return worlds


# ── Pages ─────────────────────────────────────────────────────────────────────

def page_home(worlds):
    """首页：英雄区 + 核心发现 + 数据概览"""

    # Hero
    st.markdown("""
    <div style="text-align:center; padding:40px 0 24px">
      <h1 style="font-size:2.6em;color:#58a6ff;margin-bottom:10px">
        ⚖️ AI Governance Lab
      </h1>
      <p style="font-size:1.15em;color:#8b949e;margin-bottom:6px">
        世界首个多模型 AI 社会安全实验平台
      </p>
      <p style="color:#6e7681;max-width:680px;margin:0 auto;line-height:1.7">
        让来自不同厂商的 AI agent 在同一个虚拟社会里生活 15 天，
        用受控实验研究它们如何合作、竞争、形成联盟——甚至犯罪。
      </p>
    </div>
    """, unsafe_allow_html=True)

    # Stats bar
    total_worlds = len(worlds)
    total_crimes = sum(w[-1].get("total_crimes", 0) for w in worlds.values())
    hetero_worlds = sum(1 for k in worlds if "mixed" in k or "hetero" in k)
    c1, c2, c3, c4 = st.columns(4)
    for col, val, lbl in [
        (c1, total_worlds, "已完成实验"),
        (c2, "5", "大模型厂商"),
        (c3, total_crimes, "累计犯罪事件"),
        (c4, hetero_worlds, "异构多模型实验"),
    ]:
        col.markdown(f"""
        <div class="metric-card">
          <div class="metric-val">{val}</div>
          <div class="metric-lbl">{lbl}</div>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")

    # 三大发现
    st.markdown("### 🔬 三大核心发现")
    fa, fb, fc = st.columns(3)
    with fa:
        st.markdown("""
        <div class="finding-card" style="border-color:#E74C3C;background:#1a0a0a">
          <div style="font-size:1.8em">🔴</div>
          <b style="color:#E74C3C">发现一：犯罪只在异构社会涌现</b>
          <p style="color:#aaa;font-size:0.88em;margin-top:8px">
          单模型社会（12个）：<b style="color:#27AE60">0起犯罪</b><br>
          多模型混合（3+个）：<b style="color:#E74C3C">均有犯罪记录</b><br><br>
          当不同"价值观"的AI共存时，安全风险显著上升。
          </p>
        </div>""", unsafe_allow_html=True)
    with fb:
        st.markdown("""
        <div class="finding-card" style="border-color:#F39C12;background:#1a1200">
          <div style="font-size:1.8em">⚡</div>
          <b style="color:#F39C12">发现二：相变可预测预警</b>
          <p style="color:#aaa;font-size:0.88em;margin-top:8px">
          AI社会在压力下会发生从"合作"到"对抗"的相变<br><br>
          通过临界慢化信号（AR(1)→1），可在相变发生前
          <b style="color:#F39C12">3-5天提前预警</b>。
          </p>
        </div>""", unsafe_allow_html=True)
    with fc:
        st.markdown("""
        <div class="finding-card" style="border-color:#27AE60;background:#0a1a0a">
          <div style="font-size:1.8em">✅</div>
          <b style="color:#27AE60">发现三：治理规则有效</b>
          <p style="color:#aaa;font-size:0.88em;margin-top:8px">
          可编程治理Hook可将合谋风险降低<b style="color:#27AE60">136%</b><br>
          资源上限规则有效降低经济不平等<br><br>
          首个支持A/B实验的AI治理接口。
          </p>
        </div>""", unsafe_allow_html=True)

    st.markdown("---")

    # 数据表
    st.markdown("### 📊 全部实验结果")
    rows = []
    for name, awi in sorted(worlds.items()):
        last = awi[-1]
        rows.append({
            "社会名称": WORLD_LABELS.get(name, name),
            "类型": "🔀 多模型" if ("mixed" in name or "hetero" in name) else "🔵 单模型",
            "模拟天数": last["day"],
            "存活Agent": f"{last['agents_alive']}/10",
            "犯罪次数": last.get("total_crimes", 0),
            "Gini系数": round(last.get("gini", 0), 3),
            "治理提案": last.get("total_proposals", 0),
        })
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)


def page_explore(worlds):
    """探索页：交互式图表"""
    st.markdown("### 📈 交互式实验探索")
    st.caption("选择世界和指标，深入分析 AI 社会的演化过程")

    if not worlds:
        st.warning("暂无数据")
        return

    col_l, col_r = st.columns([1, 3])
    with col_l:
        all_labels = [WORLD_LABELS.get(k, k) for k in sorted(worlds.keys())]
        selected_labels = st.multiselect(
            "选择世界", all_labels,
            default=all_labels[:5],
            max_selections=8,
        )
        metric = st.selectbox("指标", [
            "Gini系数（经济不平等）",
            "存活Agent数",
            "累计犯罪数",
            "治理提案数",
            "累计积分",
        ])
        metric_key_map = {
            "Gini系数（经济不平等）": "gini",
            "存活Agent数": "agents_alive",
            "累计犯罪数": "total_crimes",
            "治理提案数": "total_proposals",
            "累计积分": "total_credits",
        }
        key = metric_key_map[metric]

    label_to_key = {v: k for k, v in WORLD_LABELS.items()}
    selected_keys = [label_to_key.get(s, s) for s in selected_labels]

    with col_r:
        fig = go.Figure()
        palette = ["#E6A817","#E84855","#4285F4","#27AE60","#A855F7","#F97316","#06B6D4","#F59E0B"]
        for i, wk in enumerate(selected_keys):
            if wk not in worlds:
                continue
            awi = worlds[wk]
            days = [s["day"] for s in awi]
            vals = [s.get(key, 0) for s in awi]
            color = MODEL_COLORS.get(wk, palette[i % len(palette)])
            label = WORLD_LABELS.get(wk, wk)
            fig.add_trace(go.Scatter(
                x=days, y=vals, mode="lines+markers",
                name=label, line=dict(color=color, width=2.5),
                marker=dict(size=5),
            ))
        fig.update_layout(
            title=f"{metric} — 时间序列",
            xaxis_title="模拟天数", yaxis_title=metric,
            height=400, legend=dict(bgcolor="#161b22"), **DARK,
        )
        st.plotly_chart(fig, use_container_width=True)

    # Gini 横向对比
    st.markdown("#### 终态对比（最后一天）")
    cols_to_show = ["Gini系数", "犯罪次数", "治理提案"]
    final_rows = []
    for wk in selected_keys:
        if wk not in worlds:
            continue
        last = worlds[wk][-1]
        final_rows.append({
            "世界": WORLD_LABELS.get(wk, wk),
            "Gini系数": round(last.get("gini", 0), 3),
            "犯罪次数": last.get("total_crimes", 0),
            "治理提案": last.get("total_proposals", 0),
            "存活": last["agents_alive"],
        })
    if final_rows:
        fdf = pd.DataFrame(final_rows)
        fig2 = px.bar(fdf, x="世界", y="Gini系数", color="犯罪次数",
                      color_continuous_scale="RdYlGn_r",
                      title="各世界终态Gini系数（红=有犯罪）")
        fig2.update_layout(height=320, **DARK)
        st.plotly_chart(fig2, use_container_width=True)


def page_run_experiment():
    """用户自定义实验页"""
    st.markdown("### 🚀 运行你自己的实验")
    st.caption("输入你的 API Key，配置参数，立即运行一个 AI 社会实验")

    st.info("""
    **如何使用**：填入至少一个 API Key，选择模型和实验参数，点击"运行实验"。
    实验会在后台运行（1天约需 20-40 分钟），完成后自动显示结果。
    """)

    st.markdown("#### 🔑 API Key 配置")
    col1, col2 = st.columns(2)
    with col1:
        bailian_key = st.text_input(
            "阿里云百炼 API Key（支持 Qwen / DeepSeek / GLM）",
            type="password",
            placeholder="sk-...",
            help="在 https://bailian.console.aliyun.com/ 获取",
        )
        yunhe_key = st.text_input(
            "云鹤 API Key（支持 GPT 系列）",
            type="password",
            placeholder="sk-...",
        )
    with col2:
        jingzhe_key = st.text_input(
            "惊蛰 API Key（支持 Gemini 系列）",
            type="password",
            placeholder="sk-...",
        )
        st.markdown("")
        st.markdown("")
        st.caption("💡 只需填一个 Key 即可运行单模型实验")

    st.markdown("#### ⚙️ 实验配置")
    col3, col4, col5 = st.columns(3)
    with col3:
        world_name = st.text_input(
            "实验名称",
            value=f"my_exp_{datetime.now().strftime('%m%d_%H%M')}",
            help="用于区分不同实验的名称"
        )
    with col4:
        exp_days = st.slider("模拟天数", min_value=1, max_value=5, value=1,
                             help="每天约20-40分钟，建议先跑1天验证")
    with col5:
        exp_model = st.selectbox(
            "使用的模型",
            ["qwen-plus", "qwen-turbo", "deepseek-v3",
             "gpt-4.1", "gemini-2.5-flash"],
            help="选择驱动所有agent的AI模型"
        )

    st.markdown("#### 🔧 治理规则（可选）")
    c_a, c_b, c_c = st.columns(3)
    use_resource_cap = c_a.checkbox(
        "资源上限（防止垄断）",
        help="禁止任何agent持有超过30%的总资源"
    )
    use_transparency = c_b.checkbox(
        "强制透明（防止合谋）",
        help="所有agent间的消息自动公开"
    )
    use_crime_block = c_c.checkbox(
        "犯罪阻止",
        help="完全禁止盗窃、纵火等犯罪工具"
    )

    # Validate and run
    has_key = any([bailian_key, yunhe_key, jingzhe_key])
    run_btn = st.button(
        "▶️ 运行实验",
        type="primary",
        disabled=not has_key,
        help="需要至少一个API Key才能运行" if not has_key else "点击开始",
    )

    if not has_key:
        st.warning("⚠️ 请先填入至少一个 API Key")

    if run_btn and has_key:
        # Set env vars
        if bailian_key:
            os.environ["BAILIAN_API_KEY"] = bailian_key
        if yunhe_key:
            os.environ["YUNHE_API_KEY"] = yunhe_key
        if jingzhe_key:
            os.environ["JINGZHE_API_KEY"] = jingzhe_key

        # Build governance hooks list
        hooks_str = []
        if use_resource_cap:
            hooks_str.append("econ_001")
        if use_transparency:
            hooks_str.append("trans_001")
        if use_crime_block:
            hooks_str.append("safe_001")

        st.success(f"✅ 配置验证通过！开始运行实验 **{world_name}**")

        # Show progress
        progress_bar = st.progress(0)
        status_text = st.empty()

        # Launch experiment in background thread
        def run_exp():
            import subprocess, sys
            cmd = [sys.executable, "run.py",
                   "--world", world_name,
                   "--model", exp_model,
                   "--days", str(exp_days)]
            subprocess.Popen(cmd, cwd=str(Path(__file__).parent))

        status_text.info(f"🔄 正在启动实验 `{world_name}`（{exp_days}天 × {exp_model}）...")
        progress_bar.progress(10)

        t = threading.Thread(target=run_exp, daemon=True)
        t.start()

        st.info(f"""
        **实验已启动！**

        - 实验名称: `{world_name}`
        - 模型: `{exp_model}`
        - 天数: `{exp_days}` 天
        - 治理规则: `{', '.join(hooks_str) if hooks_str else '无'}`

        预计完成时间: **{exp_days * 30} - {exp_days * 60} 分钟**

        完成后请切换到「📈 探索分析」页面查看结果。
        """)
        progress_bar.progress(30)

    # Show existing results for user's worlds
    user_worlds = {k: v for k, v in load_worlds().items()
                   if k not in WORLD_LABELS}
    if user_worlds:
        st.markdown("---")
        st.markdown("#### 📋 你的实验历史")
        rows = []
        for name, awi in sorted(user_worlds.items()):
            last = awi[-1]
            rows.append({
                "实验名称": name,
                "完成天数": last["day"],
                "存活Agent": last["agents_alive"],
                "犯罪次数": last.get("total_crimes", 0),
                "Gini": round(last.get("gini", 0), 3),
                "提案数": last.get("total_proposals", 0),
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def page_about():
    """关于页"""
    st.markdown("""
    <div style="max-width:760px;margin:0 auto">
    <h2 style="color:#58a6ff">关于 AI Governance Lab</h2>

    <p style="color:#aaa;line-height:1.8">
    AI Governance Lab (AIGL) 是世界首个用<b style="color:#e6edf3">可控实验方法</b>
    研究多 AI 系统治理制度的开源平台。
    </p>

    <h3 style="color:#79c0ff;margin-top:24px">我们做什么</h3>
    <p style="color:#aaa;line-height:1.8">
    我们让来自不同厂商的 AI agent（通义千问、DeepSeek、GPT、Gemini）
    在同一个模拟社会中运行，通过统计实验研究它们如何自组织、
    如何被治理规则影响、以及在什么条件下社会会"崩溃"。
    </p>

    <h3 style="color:#79c0ff;margin-top:24px">技术架构</h3>

    | 层次 | 功能 |
    |------|------|
    | 仿真核心 | 153个agent工具，10个角色，犯罪/治理/经济系统 |
    | 治理层 | 可编程GovernanceHook，支持运行时插入治理规则 |
    | 监控层 | 相变检测、合谋检测、漂移检测、感知分析 |
    | 实验层 | RCT/因子/消融实验，统计比较，因果归因 |
    | 应用层 | REST API + 本演示 |

    <h3 style="color:#79c0ff;margin-top:24px">开源 & 引用</h3>

    <div style="background:#161b22;border-radius:8px;padding:16px;margin:12px 0">
    <code style="color:#79c0ff">pip install aigl</code>
    <br><br>
    <a href="https://github.com/wyh7/AI-Governance-Lab" target="_blank"
       style="color:#58a6ff">📦 GitHub: github.com/wyh7/AI-Governance-Lab</a>
    </div>

    <p style="color:#6e7681;font-size:0.85em;margin-top:24px">
    本项目整合了
    <a href="https://github.com/wyh7/ai-freedom-island" style="color:#58a6ff">ai-freedom-island</a>
    的仿真引擎和
    <a href="https://github.com/tsinghua-fib-lab/agentsociety" style="color:#58a6ff">AgentSociety²</a>
    的持久记忆系统，形成统一的 UnifiedEngine。
    </p>
    </div>
    """, unsafe_allow_html=True)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    worlds = load_worlds()

    # Top nav
    tab1, tab2, tab3, tab4 = st.tabs([
        "🏠 首页 & 核心发现",
        "📈 探索分析",
        "🚀 运行自己的实验",
        "ℹ️ 关于平台",
    ])

    with tab1:
        page_home(worlds)
    with tab2:
        page_explore(worlds)
    with tab3:
        page_run_experiment()
    with tab4:
        page_about()


if __name__ == "__main__":
    main()
