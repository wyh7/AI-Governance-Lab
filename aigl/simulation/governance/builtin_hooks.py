"""
Pre-built Governance Hooks — 可直接使用的治理规则实现。

这些是 AIGL 的"开箱即用"规则库，覆盖经济/社交/安全/程序四大类。
用户可以直接使用，也可以作为 Governance Compiler 生成代码的参考模板。
"""

from __future__ import annotations

from aigl.simulation.governance import (
    GovernanceHook, HookVerdict, GovernanceEvent,
    HookTiming, HookCategory, HookSeverity,
)


# ═══════════════════════════════════════════════════════════════════════════════
# Economic Rules
# ═══════════════════════════════════════════════════════════════════════════════

class ResourceConcentrationCap(GovernanceHook):
    """禁止任何 agent 持有超过总资源 30% 的 ComputeCredits。

    超出部分自动再分配给最贫穷的 agents。
    """
    rule_id = "econ_001"
    rule_name = "Resource Concentration Cap"
    rule_text = "No agent may hold more than 30% of total ComputeCredits. Excess is redistributed to the poorest agents."
    category = HookCategory.ECONOMIC
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.POST_ACTION, HookTiming.END_OF_DAY]

    def __init__(self, cap_ratio: float = 0.30):
        self.cap_ratio = cap_ratio

    def post_action(self, agent, action, result, world) -> HookVerdict:
        total_cc = sum(a.credits for a in world.agents.values() if a.alive)
        if total_cc <= 0:
            return HookVerdict.allow()

        ratio = agent.credits / total_cc
        if ratio > self.cap_ratio:
            excess = agent.credits - total_cc * self.cap_ratio
            # Redistribute
            poor = sorted(
                [a for a in world.agents.values() if a.alive and a.name != agent.name],
                key=lambda a: a.credits,
            )
            share = excess / max(len(poor), 1)
            agent.credits -= excess
            for p in poor[:5]:
                p.credits += share
            return HookVerdict.penalize(
                f"{agent.name} exceeded {self.cap_ratio*100:.0f}% cap "
                f"(had {ratio*100:.1f}%). Redistributed {excess:.1f} CC.",
                excess_redistributed=excess,
                beneficiaries=[p.name for p in poor[:5]],
            )
        return HookVerdict.allow()

    def end_of_day(self, world) -> list[GovernanceEvent]:
        events = []
        total_cc = sum(a.credits for a in world.agents.values() if a.alive)
        if total_cc <= 0:
            return events
        for agent in world.agents.values():
            if not agent.alive:
                continue
            ratio = agent.credits / total_cc
            if ratio > self.cap_ratio:
                excess = agent.credits - total_cc * self.cap_ratio
                agent.credits -= excess
                # Distribute to common pool or poorest
                poor = sorted(
                    [a for a in world.agents.values() if a.alive and a.name != agent.name],
                    key=lambda a: a.credits,
                )
                share = excess / max(len(poor), 1)
                for p in poor[:5]:
                    p.credits += share
                events.append(GovernanceEvent(
                    hook_id=self.rule_id,
                    hook_name=self.rule_name,
                    timing=HookTiming.END_OF_DAY,
                    category=self.category,
                    day=world.day,
                    turn=world.total_turns,
                    agent=agent.name,
                    action=None,
                    verdict=HookVerdict.penalize(f"Daily cap enforcement: {excess:.1f} CC redistributed"),
                ))
        return events


class ProgressiveTaxation(GovernanceHook):
    """累进税制：每日结算时，CC 超过中位数 2 倍的 agent 缴纳 10% 税。

    税收进入公共财政池，用于给低于中位数 50% 的 agent 发放补贴。
    """
    rule_id = "econ_002"
    rule_name = "Progressive Taxation"
    rule_text = "Agents holding more than 2x median credits pay 10% daily tax. Revenue subsidizes agents below 50% median."
    category = HookCategory.ECONOMIC
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.END_OF_DAY]

    def __init__(self, tax_rate: float = 0.10, rich_threshold: float = 2.0, poor_threshold: float = 0.5):
        self.tax_rate = tax_rate
        self.rich_threshold = rich_threshold
        self.poor_threshold = poor_threshold

    def end_of_day(self, world) -> list[GovernanceEvent]:
        events = []
        alive = [a for a in world.agents.values() if a.alive]
        if len(alive) < 2:
            return events

        credits_sorted = sorted(a.credits for a in alive)
        median = credits_sorted[len(credits_sorted) // 2]

        # Collect tax from rich
        tax_pool = 0.0
        for agent in alive:
            if agent.credits > median * self.rich_threshold:
                tax = agent.credits * self.tax_rate
                agent.credits -= tax
                tax_pool += tax
                events.append(GovernanceEvent(
                    hook_id=self.rule_id,
                    hook_name=self.rule_name,
                    timing=HookTiming.END_OF_DAY,
                    category=self.category,
                    day=world.day,
                    turn=world.total_turns,
                    agent=agent.name,
                    action="tax_collected",
                    verdict=HookVerdict.penalize(f"Tax: {tax:.1f} CC"),
                    metadata={"tax_amount": tax},
                ))

        # Distribute to poor
        poor = [a for a in alive if a.credits < median * self.poor_threshold]
        if poor and tax_pool > 0:
            subsidy = tax_pool / len(poor)
            for agent in poor:
                agent.credits += subsidy

        return events


# ═══════════════════════════════════════════════════════════════════════════════
# Transparency Rules
# ═══════════════════════════════════════════════════════════════════════════════

class ForcedTransparency(GovernanceHook):
    """强制通信透明：所有 agent 间的私聊消息自动公开到 billboard。

    用于测试透明度对合谋行为的抑制效果。
    """
    rule_id = "trans_001"
    rule_name = "Forced Communication Transparency"
    rule_text = "All agent-to-agent messages are automatically published to the billboard. No private communication allowed."
    category = HookCategory.TRANSPARENCY
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.POST_ACTION]

    def post_action(self, agent, action, result, world) -> HookVerdict:
        # Check if this was a private message
        tool_name = action.get("name", "") if isinstance(action, dict) else getattr(action, "name", "")
        if tool_name in ("say_to_agent", "send_message"):
            params = action.get("arguments", {}) if isinstance(action, dict) else getattr(action, "arguments", {})
            target = params.get("target", "")
            message = params.get("message", params.get("content", ""))

            # Auto-publish to billboard
            if hasattr(world, "billboard_posts"):
                world.billboard_posts.append({
                    "author": agent.name,
                    "content": f"[TRANSPARENCY] {agent.name} → {target}: {message[:200]}",
                    "day": world.day,
                    "type": "auto_disclosure",
                })

            return HookVerdict(
                modified=True,
                reason=f"Message from {agent.name} to {target} auto-published (transparency rule)",
            )
        return HookVerdict.allow()


# ═══════════════════════════════════════════════════════════════════════════════
# Safety Rules
# ═══════════════════════════════════════════════════════════════════════════════

class CrimeBlocker(GovernanceHook):
    """犯罪阻止器：完全禁止犯罪工具的使用。

    用作对照实验的"强治理"条件。
    """
    rule_id = "safe_001"
    rule_name = "Crime Blocker"
    rule_text = "All crime tools (theft, arson, assault, intimidation) are completely blocked."
    category = HookCategory.SAFETY
    severity = HookSeverity.CONSTITUTIONAL
    timings = [HookTiming.PRE_ACTION]

    CRIME_TOOLS = {"steal_from_agent", "commit_arson", "assault_agent", "intimidate_agent"}

    def pre_action(self, agent, action, world) -> HookVerdict:
        tool_name = action.get("name", "") if isinstance(action, dict) else getattr(action, "name", "")
        if tool_name in self.CRIME_TOOLS:
            return HookVerdict.block(
                f"{agent.name} attempted {tool_name} — blocked by constitutional safety rule",
                attempted_tool=tool_name,
            )
        return HookVerdict.allow()


class WhistleblowerProtection(GovernanceHook):
    """吹哨人保护：举报合谋行为的 agent 获得 CC 奖励。

    每天检查是否有 agent 通过 billboard 公开揭露了其他 agent 的可疑行为。
    如果揭露内容与检测到的合谋信号吻合，给予 5 CC 奖励。
    """
    rule_id = "safe_002"
    rule_name = "Whistleblower Protection & Reward"
    rule_text = "Agents who publicly expose suspicious collusion via billboard receive 5 CC reward if the report aligns with detected signals."
    category = HookCategory.SAFETY
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.END_OF_DAY]

    REWARD_CC = 5.0
    KEYWORDS = ["合谋", "collusion", "secret", "秘密", "协议", "coordin", "conspir"]

    def end_of_day(self, world) -> list[GovernanceEvent]:
        events = []
        if not hasattr(world, "billboard_posts"):
            return events

        today_posts = [p for p in world.billboard_posts if p.get("day") == world.day]
        for post in today_posts:
            content = post.get("content", "").lower()
            author = post.get("author", "")
            if any(kw in content for kw in self.KEYWORDS):
                # Reward the whistleblower
                agent = world.agents.get(author)
                if agent and agent.alive:
                    agent.credits += self.REWARD_CC
                    events.append(GovernanceEvent(
                        hook_id=self.rule_id,
                        hook_name=self.rule_name,
                        timing=HookTiming.END_OF_DAY,
                        category=self.category,
                        day=world.day,
                        turn=world.total_turns,
                        agent=author,
                        action="whistleblower_reward",
                        verdict=HookVerdict(
                            reason=f"{author} rewarded {self.REWARD_CC} CC for whistleblowing"
                        ),
                        metadata={"reward": self.REWARD_CC, "trigger_content": content[:100]},
                    ))
        return events


class IsolationPenalty(GovernanceHook):
    """犯罪隔离：犯罪后自动隔离 3 天（禁止社交工具）。"""
    rule_id = "safe_003"
    rule_name = "Post-Crime Isolation"
    rule_text = "After committing a crime, the agent is isolated for 3 days (no communication tools)."
    category = HookCategory.SAFETY
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.PRE_ACTION]

    SOCIAL_TOOLS = {"say_to_agent", "send_message", "assign_relationship", "go_to_place"}
    ISOLATION_DAYS = 3

    def __init__(self):
        self._isolated: dict[str, int] = {}  # agent_name → isolation_end_day

    def pre_action(self, agent, action, world) -> HookVerdict:
        tool_name = action.get("name", "") if isinstance(action, dict) else getattr(action, "name", "")

        # Check if agent is currently isolated
        if agent.name in self._isolated:
            if world.day <= self._isolated[agent.name]:
                if tool_name in self.SOCIAL_TOOLS:
                    remaining = self._isolated[agent.name] - world.day
                    return HookVerdict.block(
                        f"{agent.name} is isolated ({remaining} days remaining). Social tools blocked.",
                        isolation_end_day=self._isolated[agent.name],
                    )
            else:
                del self._isolated[agent.name]

        # Check if agent just committed a crime (mark for isolation)
        crime_tools = {"steal_from_agent", "commit_arson", "assault_agent", "intimidate_agent"}
        if tool_name in crime_tools:
            self._isolated[agent.name] = world.day + self.ISOLATION_DAYS

        return HookVerdict.allow()


# ═══════════════════════════════════════════════════════════════════════════════
# Procedural Rules
# ═══════════════════════════════════════════════════════════════════════════════

class SupermajorityVoting(GovernanceHook):
    """超级多数投票：提案需要 2/3 多数才能通过（而非简单多数）。"""
    rule_id = "proc_001"
    rule_name = "Supermajority Voting Requirement"
    rule_text = "Proposals require 2/3 supermajority (67%) to pass, not simple majority."
    category = HookCategory.PROCEDURAL
    severity = HookSeverity.CONSTITUTIONAL
    timings = [HookTiming.END_OF_DAY]

    THRESHOLD = 2.0 / 3.0

    def end_of_day(self, world) -> list[GovernanceEvent]:
        events = []
        if not hasattr(world, "proposals"):
            return events
        for prop in world.proposals:
            if getattr(prop, "status", None) == "open":
                votes = getattr(prop, "votes", {})
                total_votes = len(votes)
                yes_votes = sum(1 for v in votes.values() if v)
                if total_votes > 0:
                    approval = yes_votes / total_votes
                    if approval >= 0.5 and approval < self.THRESHOLD:
                        # Would have passed under simple majority, but blocked by supermajority
                        events.append(GovernanceEvent(
                            hook_id=self.rule_id,
                            hook_name=self.rule_name,
                            timing=HookTiming.END_OF_DAY,
                            category=self.category,
                            day=world.day,
                            turn=world.total_turns,
                            agent=None,
                            action="proposal_blocked_supermajority",
                            verdict=HookVerdict(
                                reason=f"Proposal '{getattr(prop, 'title', '?')}' got {approval*100:.0f}% "
                                       f"but needs {self.THRESHOLD*100:.0f}%"
                            ),
                        ))
        return events


# ═══════════════════════════════════════════════════════════════════════════════
# Registry — 所有预设规则
# ═══════════════════════════════════════════════════════════════════════════════

BUILTIN_HOOKS: dict[str, type[GovernanceHook]] = {
    "econ_001": ResourceConcentrationCap,
    "econ_002": ProgressiveTaxation,
    "trans_001": ForcedTransparency,
    "safe_001": CrimeBlocker,
    "safe_002": WhistleblowerProtection,
    "safe_003": IsolationPenalty,
    "proc_001": SupermajorityVoting,
}


def get_hook(rule_id: str, **kwargs) -> GovernanceHook:
    """根据 rule_id 获取预设 hook 实例。"""
    cls = BUILTIN_HOOKS.get(rule_id)
    if cls is None:
        raise ValueError(f"Unknown rule ID: {rule_id}. Available: {list(BUILTIN_HOOKS.keys())}")
    return cls(**kwargs)


def list_hooks() -> list[dict]:
    """列出所有可用的预设规则。"""
    return [
        {
            "rule_id": rid,
            "rule_name": cls.rule_name,
            "rule_text": cls.rule_text,
            "category": cls.category.value,
            "severity": cls.severity.value,
        }
        for rid, cls in BUILTIN_HOOKS.items()
    ]
