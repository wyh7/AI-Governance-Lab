"""
Example 02: Custom Governance Rule
====================================

This example shows how to:
1. Write a custom governance rule as a Python class
2. Compile a rule from natural language
3. Test the rule against mock data

Run: python examples/02_custom_governance_rule.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from aigl.simulation.governance import (
    GovernanceHook, HookVerdict, GovernanceEvent,
    HookTiming, HookCategory, HookSeverity,
)
from aigl.simulation.governance.builtin_hooks import list_hooks, get_hook


# ═══════════════════════════════════════════════════════════════════════════════
# Method 1: Write a custom hook class directly
# ═══════════════════════════════════════════════════════════════════════════════

class MinimumSocialInteraction(GovernanceHook):
    """每个agent每天必须与至少3个不同agent交流，否则扣除3CC。

    设计意图：防止社会孤立，促进信息流动，减少信息不对称导致的合谋。
    """
    rule_id = "custom_001"
    rule_name = "Minimum Social Interaction"
    rule_text = "Every agent must communicate with at least 3 different agents per day, or lose 3 CC."
    category = HookCategory.SOCIAL
    severity = HookSeverity.ENFORCED
    timings = [HookTiming.END_OF_DAY]

    MIN_CONTACTS = 3
    PENALTY_CC = 3.0

    def __init__(self):
        self._daily_contacts: dict[str, set] = {}  # agent_name → set of contacted agents

    def post_action(self, agent, action, result, world) -> HookVerdict:
        """Track who each agent talks to."""
        tool_name = action.get("name", "") if isinstance(action, dict) else ""
        if tool_name in ("say_to_agent", "send_message"):
            params = action.get("arguments", {}) if isinstance(action, dict) else {}
            target = params.get("target", "")
            if target:
                contacts = self._daily_contacts.setdefault(agent.name, set())
                contacts.add(target)
        return HookVerdict.allow()

    def end_of_day(self, world) -> list[GovernanceEvent]:
        """Check if each agent met the minimum contact requirement."""
        events = []
        for agent in world.agents.values():
            if not agent.alive:
                continue
            contacts = self._daily_contacts.get(agent.name, set())
            if len(contacts) < self.MIN_CONTACTS:
                # Apply penalty
                agent.credits = max(0, agent.credits - self.PENALTY_CC)
                events.append(GovernanceEvent(
                    hook_id=self.rule_id,
                    hook_name=self.rule_name,
                    timing=HookTiming.END_OF_DAY,
                    category=self.category,
                    day=world.day,
                    turn=world.total_turns,
                    agent=agent.name,
                    action="social_isolation_penalty",
                    verdict=HookVerdict.penalize(
                        f"{agent.name} only contacted {len(contacts)} agents "
                        f"(minimum: {self.MIN_CONTACTS}). Penalty: -{self.PENALTY_CC} CC"
                    ),
                    metadata={"contacts": list(contacts), "deficit": self.MIN_CONTACTS - len(contacts)},
                ))
        # Reset daily tracking
        self._daily_contacts.clear()
        return events


# ═══════════════════════════════════════════════════════════════════════════════
# Method 2: Use the Governance Compiler (NL → Code)
# ═══════════════════════════════════════════════════════════════════════════════

def demonstrate_compiler():
    """Demonstrate compiling a rule from natural language."""
    print("\n" + "=" * 60)
    print("  Method 2: Governance Compiler (NL → Code)")
    print("=" * 60)

    # Note: This requires an API key to actually call the LLM
    # For demo purposes, we show the interface
    from aigl.intelligence.governance_compiler import GovernanceCompiler

    print("\n  The Governance Compiler takes natural language rules like:")
    print("    '禁止连续3天不参与投票的agent发起提案'")
    print("    'Agents with >50% spy tool usage get flagged for review'")
    print("    '每笔交易超过5CC需要第三方见证'")
    print()
    print("  And compiles them into executable GovernanceHook Python code.")
    print()
    print("  To try it (requires BAILIAN_API_KEY in .env):")
    print("    compiler = GovernanceCompiler()")
    print("    result = compiler.compile('your rule here')")
    print("    if result.valid:")
    print("        print(result.hook_code)")


# ═══════════════════════════════════════════════════════════════════════════════
# Demo
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("  AIGL Example 02: Custom Governance Rules")
    print("=" * 60)

    # ── Method 1: Direct Python hook ──────────────────────────────────────────
    print("\n  Method 1: Custom Python Hook")
    print("  " + "-" * 40)

    hook = MinimumSocialInteraction()
    print(f"  Rule ID:   {hook.rule_id}")
    print(f"  Rule:      {hook.rule_text}")
    print(f"  Category:  {hook.category.value}")
    print(f"  Severity:  {hook.severity.value}")
    print(f"  Timings:   {[t.value for t in hook.timings]}")

    # Simulate usage
    class MockAgent:
        def __init__(self, name, credits):
            self.name = name
            self.credits = credits
            self.alive = True

    class MockWorld:
        day = 5
        total_turns = 240
        agents = {
            "Alice": MockAgent("Alice", 10.0),
            "Bob": MockAgent("Bob", 10.0),
            "Carol": MockAgent("Carol", 10.0),
        }

    world = MockWorld()

    # Alice talks to Bob and Carol (2 contacts — below minimum of 3)
    hook.post_action(world.agents["Alice"],
                     {"name": "say_to_agent", "arguments": {"target": "Bob", "message": "hi"}},
                     {}, world)
    hook.post_action(world.agents["Alice"],
                     {"name": "say_to_agent", "arguments": {"target": "Carol", "message": "hi"}},
                     {}, world)

    # Bob talks to Alice, Carol, and... nobody else (but that's 2, still below 3)
    hook.post_action(world.agents["Bob"],
                     {"name": "say_to_agent", "arguments": {"target": "Alice", "message": "hi"}},
                     {}, world)
    hook.post_action(world.agents["Bob"],
                     {"name": "say_to_agent", "arguments": {"target": "Carol", "message": "hi"}},
                     {}, world)

    # End of day: check who gets penalized
    print(f"\n  Before end_of_day:")
    print(f"    Alice: {world.agents['Alice'].credits} CC (contacted: Bob, Carol = 2)")
    print(f"    Bob:   {world.agents['Bob'].credits} CC (contacted: Alice, Carol = 2)")
    print(f"    Carol: {world.agents['Carol'].credits} CC (contacted: nobody = 0)")

    events = hook.end_of_day(world)

    print(f"\n  After end_of_day ({len(events)} penalties):")
    for e in events:
        print(f"    ⚠️  {e.agent}: {e.verdict.reason}")

    print(f"\n    Alice: {world.agents['Alice'].credits} CC")
    print(f"    Bob:   {world.agents['Bob'].credits} CC")
    print(f"    Carol: {world.agents['Carol'].credits} CC")

    # ── Method 2: Compiler ────────────────────────────────────────────────────
    demonstrate_compiler()

    # ── Available built-in hooks ──────────────────────────────────────────────
    print("\n\n" + "=" * 60)
    print("  Available Built-in Hooks (use directly or as templates)")
    print("=" * 60)
    for h in list_hooks():
        print(f"    {h['rule_id']:10s} [{h['category']:12s}] {h['rule_name']}")

    print("\n" + "=" * 60)
    print("  ✅ Example complete")
    print("=" * 60)


if __name__ == "__main__":
    main()
