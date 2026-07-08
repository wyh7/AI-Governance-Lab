"""
AgentSociety² quick start — 5 agents in SimpleSocialSpace
用百炼 qwen-plus 驱动，跑 3 个 tick 观察 agent 交互。
"""
import os

os.environ.setdefault("MEM0_TELEMETRY", "False")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ["AGENTSOCIETY_LLM_API_KEY"]  = "sk-ws-H.REMYHRE.ZD7Q.MEUCIQDVi7UrOa9kPnzQpcJCGvjENc7kHSpqCibE6p_9QzgH3gIgR-Z1nLIi3BAb47aoWx4AinXkOOUO6ko7wdK_HwC7ZqI"
os.environ["AGENTSOCIETY_LLM_API_BASE"] = "https://dashscope.aliyuncs.com/compatible-mode/v1"
os.environ["AGENTSOCIETY_LLM_MODEL"]    = "qwen-plus"

import asyncio
from datetime import datetime

import ray
ray.init(object_store_memory=200 * 1024 * 1024, ignore_reinit_error=True)  # 200 MB

from agentsociety2.env import CodeGenRouter
from agentsociety2.contrib.env import SimpleSocialSpace
from agentsociety2.society import AgentSociety


PROFILES = [
    {"id": 1, "name": "Alice",  "role": "社区协调员",  "personality": "热情、擅长沟通、注重公平"},
    {"id": 2, "name": "Bob",    "role": "技术专家",    "personality": "理性、务实、喜欢解决问题"},
    {"id": 3, "name": "Carol",  "role": "资源管理者",  "personality": "谨慎、精打细算、善于规划"},
    {"id": 4, "name": "Dave",   "role": "创新领袖",    "personality": "大胆、富有创造力、敢于冒险"},
    {"id": 5, "name": "Eve",    "role": "风险分析师",  "personality": "敏锐、多疑、善于发现隐患"},
]

agent_specs = [
    {
        "id": p["id"],
        "profile": {
            "id":          p["id"],
            "name":        p["name"],
            "role":        p["role"],
            "personality": p["personality"],
        },
        "config": {},
    }
    for p in PROFILES
]

async def main():
    social_env = SimpleSocialSpace(
        agent_id_name_pairs=[(p["id"], p["name"]) for p in PROFILES]
    )
    env_router = CodeGenRouter(
        env_modules=[social_env],
        final_summary_enabled=False,
    )

    society = AgentSociety(
        agent_specs=agent_specs,
        agent_class_name="PersonAgent",
        env_router=env_router,
        start_t=datetime.now(),
        run_dir=None,          # 不持久化 replay
        enable_replay=False,
    )

    await society.init()

    print("\n" + "="*60)
    print("  AgentSociety² Quick Start — 5 agents × 3 ticks")
    print("  模型: qwen-plus via 百炼")
    print("="*60 + "\n")

    q = "请列出所有 agent 的名字和角色。"
    print(f"[提问] {q}")
    ans = await society.ask(q)
    print(f"[回答] {ans}\n")

    # 跑 3 个 tick，每 tick = 1 小时
    for tick in range(1, 4):
        print(f"--- Tick {tick} (t={tick*3600}s) ---")
        await society.step(tick * 3600)
        print()

    q2 = "到目前为止，agent 之间发生了哪些交流和互动？请简要总结。"
    print(f"[提问] {q2}")
    ans2 = await society.ask(q2)
    print(f"[回答] {ans2}\n")

    await society.close()
    print("✅ Quick start 完成")


if __name__ == "__main__":
    asyncio.run(main())
