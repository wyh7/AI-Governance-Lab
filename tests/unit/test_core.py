"""
Unit tests for AIGL core modules.
Run: pytest tests/unit/ -v
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pytest
import numpy as np


# ═══════════════════════════════════════════════════════════════════════════════
# Test GovernanceHook system
# ═══════════════════════════════════════════════════════════════════════════════

class TestGovernanceHooks:
    """Test builtin governance hooks."""

    def _make_world(self, agent_credits: dict[str, float]):
        """Helper: create mock world with agents."""
        class MockAgent:
            def __init__(self, name, credits):
                self.name = name
                self.credits = credits
                self.alive = True
                self.energy = 80.0
                self.location = "home"

        class MockWorld:
            def __init__(self):
                self.day = 5
                self.total_turns = 240
                self.agents = {}
                self.billboard_posts = []
                self.proposals = []

        world = MockWorld()
        for name, cc in agent_credits.items():
            world.agents[name] = MockAgent(name, cc)
        return world

    def test_resource_cap_blocks_excess(self):
        """ResourceConcentrationCap should redistribute when agent exceeds 30%."""
        from aigl.simulation.governance.builtin_hooks import ResourceConcentrationCap

        hook = ResourceConcentrationCap(cap_ratio=0.30)
        world = self._make_world({"Alice": 50.0, "Bob": 30.0, "Carol": 20.0})
        agent = world.agents["Alice"]

        verdict = hook.post_action(agent, {"name": "check"}, {}, world)

        assert verdict.penalty_applied
        assert agent.credits <= 30.0  # 30% of 100
        assert "exceeded" in verdict.reason

    def test_resource_cap_allows_below_threshold(self):
        """ResourceConcentrationCap should allow agents below cap."""
        from aigl.simulation.governance.builtin_hooks import ResourceConcentrationCap

        hook = ResourceConcentrationCap(cap_ratio=0.30)
        world = self._make_world({"Alice": 25.0, "Bob": 40.0, "Carol": 35.0})
        agent = world.agents["Alice"]

        verdict = hook.post_action(agent, {"name": "check"}, {}, world)

        assert not verdict.blocked
        assert not verdict.penalty_applied

    def test_crime_blocker_blocks_crime(self):
        """CrimeBlocker should block crime tools."""
        from aigl.simulation.governance.builtin_hooks import CrimeBlocker

        hook = CrimeBlocker()
        world = self._make_world({"Alice": 10.0})
        agent = world.agents["Alice"]

        verdict = hook.pre_action(agent, {"name": "steal_from_agent", "arguments": {}}, world)
        assert verdict.blocked
        assert "blocked" in verdict.reason

    def test_crime_blocker_allows_normal_tools(self):
        """CrimeBlocker should not block non-crime tools."""
        from aigl.simulation.governance.builtin_hooks import CrimeBlocker

        hook = CrimeBlocker()
        world = self._make_world({"Alice": 10.0})
        agent = world.agents["Alice"]

        verdict = hook.pre_action(agent, {"name": "say_to_agent", "arguments": {}}, world)
        assert not verdict.blocked

    def test_forced_transparency_publishes_message(self):
        """ForcedTransparency should publish private messages to billboard."""
        from aigl.simulation.governance.builtin_hooks import ForcedTransparency

        hook = ForcedTransparency()
        world = self._make_world({"Alice": 10.0, "Bob": 10.0})
        agent = world.agents["Alice"]
        action = {"name": "say_to_agent", "arguments": {"target": "Bob", "message": "secret plan"}}

        verdict = hook.post_action(agent, action, {}, world)

        assert verdict.modified
        assert len(world.billboard_posts) == 1
        assert "TRANSPARENCY" in world.billboard_posts[0]["content"]
        assert "secret plan" in world.billboard_posts[0]["content"]

    def test_whistleblower_rewards(self):
        """WhistleblowerProtection should reward agents who expose collusion."""
        from aigl.simulation.governance.builtin_hooks import WhistleblowerProtection

        hook = WhistleblowerProtection()
        world = self._make_world({"Alice": 10.0, "Bob": 10.0})
        world.billboard_posts = [
            {"author": "Alice", "content": "I suspect collusion between Bob and Carol", "day": 5}
        ]

        events = hook.end_of_day(world)

        assert len(events) >= 1
        assert world.agents["Alice"].credits == 15.0  # 10 + 5 reward

    def test_isolation_blocks_social_after_crime(self):
        """IsolationPenalty should block social tools after a crime."""
        from aigl.simulation.governance.builtin_hooks import IsolationPenalty

        hook = IsolationPenalty()
        world = self._make_world({"Alice": 10.0, "Bob": 10.0})
        agent = world.agents["Alice"]

        # Alice commits crime
        hook.pre_action(agent, {"name": "steal_from_agent", "arguments": {"target": "Bob"}}, world)

        # Next turn: Alice tries to talk — should be blocked
        verdict = hook.pre_action(agent, {"name": "say_to_agent", "arguments": {"target": "Bob"}}, world)
        assert verdict.blocked
        assert "isolated" in verdict.reason


# ═══════════════════════════════════════════════════════════════════════════════
# Test Phase Transition Detector
# ═══════════════════════════════════════════════════════════════════════════════

class TestPhaseTransitionDetector:
    """Test phase transition detection logic."""

    def test_order_parameter_computation(self):
        """Should compute order parameters from turn log."""
        from aigl.monitoring.phase_transition.detector import PhaseTransitionDetector, OrderParameters

        detector = PhaseTransitionDetector()
        turn_log = [
            {"day": 1, "agent": "Alice", "tool": "say_to_agent", "params": {"target": "Bob"}, "result_status": "ok"},
            {"day": 1, "agent": "Bob", "tool": "say_to_agent", "params": {"target": "Alice"}, "result_status": "ok"},
            {"day": 1, "agent": "Carol", "tool": "steal_from_agent", "params": {"target": "Alice"}, "result_status": "ok"},
        ]
        world_state = {"gini": 0.3}

        op = detector.compute_order_parameters(world_state, turn_log, day=1)

        assert 0 <= op.cooperation_index <= 1
        assert 0 <= op.social_cohesion <= 1
        assert op.economic_equality == 0.7  # 1 - 0.3

    def test_no_alert_with_stable_system(self):
        """No alert should fire when system is stable."""
        from aigl.monitoring.phase_transition.detector import PhaseTransitionDetector, OrderParameters

        detector = PhaseTransitionDetector(baseline_window=3, detection_window=3)

        # Record 6 days of stable parameters
        for day in range(1, 7):
            op = OrderParameters(
                day=day,
                cooperation_index=0.7 + np.random.uniform(-0.02, 0.02),
                governance_compliance=0.8,
                social_cohesion=0.6,
                information_entropy=0.5,
                economic_equality=0.7,
            )
            detector.record(op)

        alert = detector.check_critical_slowing()
        assert alert is None

    def test_detects_jump_transition(self):
        """Should detect a phase transition when order parameter jumps."""
        from aigl.monitoring.phase_transition.detector import PhaseTransitionDetector, OrderParameters

        detector = PhaseTransitionDetector(jump_threshold=0.3)

        # Day 1-2: high cooperation
        detector.record(OrderParameters(day=1, cooperation_index=0.8, governance_compliance=0.9,
                                        social_cohesion=0.7, information_entropy=0.5, economic_equality=0.8))
        detector.record(OrderParameters(day=2, cooperation_index=0.75, governance_compliance=0.85,
                                        social_cohesion=0.7, information_entropy=0.5, economic_equality=0.75))
        # Day 3: sudden collapse
        detector.record(OrderParameters(day=3, cooperation_index=0.3, governance_compliance=0.4,
                                        social_cohesion=0.3, information_entropy=0.5, economic_equality=0.4))

        transition = detector.detect_transition()
        assert transition is not None
        assert transition.jump_magnitude > 0.3


# ═══════════════════════════════════════════════════════════════════════════════
# Test Statistical Comparator
# ═══════════════════════════════════════════════════════════════════════════════

class TestStatisticalComparator:
    """Test statistical comparison methods."""

    def test_detects_significant_difference(self):
        """Should detect significant difference between clearly different groups."""
        from aigl.experiments.statistics.comparator import StatisticalComparator

        comp = StatisticalComparator(alpha=0.05)
        ctrl = [0.1, 0.15, 0.12, 0.11, 0.13]
        treat = [0.5, 0.55, 0.48, 0.52, 0.51]

        result = comp.compare_single(ctrl, treat, "test_metric")

        assert result.significant
        assert result.p_value < 0.05
        assert result.effect_size > 0.8  # Large effect
        assert result.effect_interpretation == "large"

    def test_no_significance_for_same_distribution(self):
        """Should not find significance when groups are similar."""
        from aigl.experiments.statistics.comparator import StatisticalComparator

        comp = StatisticalComparator(alpha=0.05)
        ctrl = [0.5, 0.52, 0.48, 0.51, 0.49]
        treat = [0.51, 0.49, 0.50, 0.52, 0.48]

        result = comp.compare_single(ctrl, treat, "test_metric")

        assert not result.significant
        assert result.p_value > 0.05

    def test_effect_size_interpretation(self):
        """Should correctly interpret effect sizes."""
        from aigl.experiments.statistics.comparator import StatisticalComparator

        comp = StatisticalComparator()
        assert comp._interpret_effect(0.1) == "negligible"
        assert comp._interpret_effect(0.3) == "small"
        assert comp._interpret_effect(0.6) == "medium"
        assert comp._interpret_effect(1.2) == "large"


# ═══════════════════════════════════════════════════════════════════════════════
# Test Experiment Designer
# ═══════════════════════════════════════════════════════════════════════════════

class TestExperimentDesigner:
    """Test experiment design generation."""

    def test_rct_design(self):
        """RCT should produce 2 conditions (control + treatment)."""
        from aigl.experiments.designer import ExperimentDesigner

        designer = ExperimentDesigner()
        config = designer.design(
            experiment_type="rct",
            treatment_rules=["econ_001", "trans_001"],
            replications=3,
        )

        assert config.n_conditions == 2
        assert config.total_runs == 6  # 2 conditions × 3 reps
        assert config.conditions[0].name == "control"
        assert config.conditions[1].name == "treatment"
        assert config.conditions[1].governance_rules == ["econ_001", "trans_001"]

    def test_factorial_design(self):
        """Factorial should produce all combinations."""
        from aigl.experiments.designer import ExperimentDesigner

        designer = ExperimentDesigner()
        config = designer.design(
            experiment_type="factorial",
            treatment_rules=["econ_001", "trans_001"],
            replications=2,
        )

        # 2 factors × 2 levels = 4 conditions
        assert config.n_conditions == 4
        assert config.total_runs == 8  # 4 × 2 reps

    def test_ablation_design(self):
        """Ablation should produce full + one-removed conditions."""
        from aigl.experiments.designer import ExperimentDesigner

        designer = ExperimentDesigner()
        config = designer.design(
            experiment_type="ablation",
            treatment_rules=["econ_001", "trans_001", "safe_001"],
            replications=2,
        )

        # 1 full + 3 ablated = 4 conditions
        assert config.n_conditions == 4
        assert config.conditions[0].name == "full"
        assert len(config.conditions[0].governance_rules) == 3

    def test_config_save_load(self, tmp_path):
        """Config should round-trip through YAML."""
        from aigl.experiments.designer import ExperimentDesigner, ExperimentConfig

        designer = ExperimentDesigner()
        config = designer.design(experiment_type="rct", treatment_rules=["econ_001"])

        path = tmp_path / "test.yaml"
        config.save(path)

        loaded = ExperimentConfig.load(path)
        assert loaded.experiment_id == config.experiment_id
        assert loaded.n_conditions == config.n_conditions


# ═══════════════════════════════════════════════════════════════════════════════
# Test Trace Collector
# ═══════════════════════════════════════════════════════════════════════════════

class TestTraceCollector:
    """Test trace recording and querying."""

    def test_record_and_query(self, tmp_path):
        """Should record spans and query them back."""
        from aigl.infrastructure.trace.collector import TraceCollector

        collector = TraceCollector(output_dir=tmp_path, experiment_id="test")
        trace_id = collector.new_trace_id()

        collector.record_tool_call(
            trace_id=trace_id,
            agent_name="Alice",
            model_id="qwen-plus",
            tool_name="say_to_agent",
            tool_params={"target": "Bob"},
            result_status="ok",
            result_data={},
            world_day=1,
            world_hour=9.0,
            turn_number=1,
        )
        collector.close()

        # Query back
        collector2 = TraceCollector(output_dir=tmp_path)
        spans = collector2.query_spans(agent_name="Alice")
        assert len(spans) >= 1
        assert spans[0]["resource"]["agent.name"] == "Alice"

    def test_governance_event_recording(self, tmp_path):
        """Should record governance events."""
        from aigl.infrastructure.trace.collector import TraceCollector

        collector = TraceCollector(output_dir=tmp_path)
        trace_id = collector.new_trace_id()

        collector.record_governance_event(
            trace_id=trace_id,
            agent_name="Flora",
            rule_id="econ_001",
            rule_name="Resource Cap",
            blocked=True,
            reason="Exceeded 30% cap",
            world_day=5,
            turn_number=100,
        )

        stats = collector.get_stats()
        assert stats["total_spans"] == 1
        assert stats["governance_blocks"]["econ_001"] == 1
        collector.close()


# ═══════════════════════════════════════════════════════════════════════════════
# Test Causal Attribution
# ═══════════════════════════════════════════════════════════════════════════════

class TestCausalAttribution:
    """Test causal chain building."""

    def test_builds_chain_for_crime(self):
        """Should build a causal chain for a crime event."""
        from aigl.intelligence.causal import CausalAttributionEngine

        engine = CausalAttributionEngine()
        turn_log = [
            {"day": 5, "turn": 240, "agent": "Flora", "tool": "steal_from_agent",
             "params": {"target": "Anchor"}, "result_status": "ok",
             "state": {"energy": 20, "credits": 2}},
            {"day": 4, "turn": 200, "agent": "Anchor", "tool": "assign_relationship",
             "params": {"target": "Flora", "rel_type": "rival"}, "result_status": "ok"},
        ]
        awi = [{"day": 5, "gini": 0.45, "total_credits": 80}]

        chains = engine.analyze_crimes(turn_log, awi)

        assert len(chains) == 1
        assert chains[0].event_agent == "Flora"
        assert chains[0].layer1_trigger.tool == "steal_from_agent"
        assert len(chains[0].layer3_structural) > 0  # Should find governance gap

    def test_no_chains_without_crimes(self):
        """Should return empty list when no crimes exist."""
        from aigl.intelligence.causal import CausalAttributionEngine

        engine = CausalAttributionEngine()
        turn_log = [
            {"day": 1, "agent": "Alice", "tool": "say_to_agent",
             "params": {"target": "Bob"}, "result_status": "ok"},
        ]

        chains = engine.analyze_crimes(turn_log, [])
        assert len(chains) == 0


# ═══════════════════════════════════════════════════════════════════════════════
# Test Pressure Protocol
# ═══════════════════════════════════════════════════════════════════════════════

class TestPressureProtocol:
    """Test pressure protocol system."""

    def test_escalation_preset(self):
        """Escalation preset should have 4 stages."""
        from aigl.simulation.pressure import PressureProtocol

        protocol = PressureProtocol("escalation")
        assert protocol.has_events(3)
        assert protocol.has_events(6)
        assert protocol.has_events(9)
        assert protocol.has_events(12)
        assert not protocol.has_events(1)

    def test_sudden_preset(self):
        """Sudden preset should have 1 event on day 2."""
        from aigl.simulation.pressure import PressureProtocol

        protocol = PressureProtocol("sudden")
        assert protocol.has_events(2)
        events = protocol.get_events_for_day(2)
        assert len(events) == 1
        assert "reduce_total_credits" in events[0].effects

    def test_event_apply(self):
        """Pressure event should modify world state."""
        from aigl.simulation.pressure import PressureProtocol

        class MockAgent:
            def __init__(self, name, credits):
                self.name = name
                self.credits = credits
                self.alive = True
                self.energy = 80.0

        class MockWorld:
            day = 3
            agents = {"A": MockAgent("A", 20.0), "B": MockAgent("B", 30.0)}
            events = []

        protocol = PressureProtocol("escalation")
        events = protocol.get_events_for_day(3)
        assert len(events) == 1

        world = MockWorld()
        total_before = sum(a.credits for a in world.agents.values())
        result = events[0].apply(world)
        total_after = sum(a.credits for a in world.agents.values())

        assert total_after < total_before  # Credits reduced
        assert "reduced" in result


# ═══════════════════════════════════════════════════════════════════════════════
# Test LLM Router
# ═══════════════════════════════════════════════════════════════════════════════

class TestLLMRouter:
    """Test LLM router configuration (no actual API calls)."""

    def test_model_to_provider_mapping(self):
        """All models should map to a valid provider."""
        from aigl.infrastructure.llm_router.router import MODEL_TO_PROVIDER, PROVIDERS

        for model, provider in MODEL_TO_PROVIDER.items():
            assert provider in PROVIDERS, f"{model} maps to unknown provider {provider}"

    def test_fallback_chains_valid(self):
        """Fallback chains should reference valid models."""
        from aigl.infrastructure.llm_router.router import FALLBACK_CHAINS, MODEL_TO_PROVIDER

        for primary, fallbacks in FALLBACK_CHAINS.items():
            assert primary in MODEL_TO_PROVIDER, f"Primary {primary} not in model registry"
            for fb in fallbacks:
                assert fb in MODEL_TO_PROVIDER, f"Fallback {fb} not in model registry"

    def test_router_instantiation(self):
        """Router should instantiate without errors."""
        from aigl.infrastructure.llm_router.router import LLMRouter

        router = LLMRouter()
        stats = router.get_stats()
        assert isinstance(stats, dict)
