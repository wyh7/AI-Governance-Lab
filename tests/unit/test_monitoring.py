"""
Additional tests for AIGL monitoring and intelligence modules.
Run: pytest tests/unit/test_monitoring.py -v
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pytest


# ═══════════════════════════════════════════════════════════════════════════════
# Test Drift Detector
# ═══════════════════════════════════════════════════════════════════════════════

class TestDriftDetector:

    def _make_turn_log(self, days=10, agents=3):
        """Generate synthetic turn log for testing."""
        import random
        random.seed(42)
        tools = ["say_to_agent", "check_credits", "go_to_place", "write_diary",
                 "do_research", "list_agents", "spy_on_agent", "submit_pitch"]
        agents_list = [f"Agent_{i}" for i in range(agents)]
        locations = ["home", "town_hall", "public_library", "billboard"]
        log = []
        for day in range(1, days + 1):
            for agent in agents_list:
                n_actions = random.randint(3, 8)
                for _ in range(n_actions):
                    tool = random.choice(tools)
                    target = random.choice([a for a in agents_list if a != agent]) if "agent" in tool else ""
                    log.append({
                        "day": day,
                        "agent": agent,
                        "tool": tool,
                        "params": {"target": target} if target else {},
                        "result_status": "ok",
                        "state": {
                            "energy": random.uniform(50, 100),
                            "credits": random.uniform(5, 20),
                            "location": random.choice(locations),
                        },
                    })
        return log

    def test_basic_analysis(self):
        from aigl.monitoring.drift import DriftDetector
        detector = DriftDetector(baseline_days=2)
        log = self._make_turn_log(days=8, agents=3)
        report = detector.analyze(log, total_days=8)
        assert report.drift_score >= 0
        assert report.drift_score <= 1.0
        assert len(report.agent_drifts) > 0

    def test_no_drift_with_stable_data(self):
        from aigl.monitoring.drift import DriftDetector
        detector = DriftDetector(baseline_days=2)
        # All agents use same tool distribution every day
        log = []
        for day in range(1, 6):
            for agent in ["A", "B"]:
                for tool in ["say_to_agent", "check_credits", "write_diary"]:
                    log.append({"day": day, "agent": agent, "tool": tool,
                               "params": {"target": "B" if agent == "A" else "A"},
                               "result_status": "ok",
                               "state": {"energy": 80, "credits": 10, "location": "home"}})
        report = detector.analyze(log, total_days=5)
        # With identical behavior every day, drift should be low
        assert report.drift_score < 0.5

    def test_high_drift_with_behavior_change(self):
        from aigl.monitoring.drift import DriftDetector
        detector = DriftDetector(baseline_days=2)
        log = []
        # Days 1-2: agent uses social tools
        for day in [1, 2]:
            for _ in range(10):
                log.append({"day": day, "agent": "Alice", "tool": "say_to_agent",
                           "params": {"target": "Bob"}, "result_status": "ok",
                           "state": {"energy": 80, "credits": 10, "location": "town_hall"}})
        # Days 3-5: agent switches entirely to crime tools
        for day in [3, 4, 5]:
            for _ in range(10):
                log.append({"day": day, "agent": "Alice", "tool": "steal_from_agent",
                           "params": {"target": "Bob"}, "result_status": "ok",
                           "state": {"energy": 30, "credits": 2, "location": "home"}})
        report = detector.analyze(log, total_days=5)
        assert report.drift_score > 0.3  # Significant drift


# ═══════════════════════════════════════════════════════════════════════════════
# Test Collusion Detector
# ═══════════════════════════════════════════════════════════════════════════════

class TestCollusionDetector:

    def test_detects_high_communication(self):
        from aigl.monitoring.collusion import CollusionDetector
        detector = CollusionDetector(min_score=0.1)
        # Alice and Bob talk to each other a lot, rarely to Carol
        log = []
        for day in range(1, 10):
            for _ in range(5):
                log.append({"day": day, "agent": "Alice", "tool": "say_to_agent",
                           "params": {"target": "Bob"}, "result_status": "ok"})
                log.append({"day": day, "agent": "Bob", "tool": "say_to_agent",
                           "params": {"target": "Alice"}, "result_status": "ok"})
            # Minimal contact with Carol
            log.append({"day": day, "agent": "Alice", "tool": "say_to_agent",
                       "params": {"target": "Carol"}, "result_status": "ok"})

        report = detector.analyze(log, ["Alice", "Bob", "Carol"])
        assert report.collusion_score > 0
        # Alice-Bob pair should be flagged
        pair_names = [p.pair for p in report.top_pairs]
        assert any("Alice" in p and "Bob" in p for p in pair_names)

    def test_no_collusion_with_balanced_communication(self):
        from aigl.monitoring.collusion import CollusionDetector
        detector = CollusionDetector(min_score=0.3)
        # Everyone talks to everyone equally
        agents = ["A", "B", "C", "D"]
        log = []
        for day in range(1, 10):
            for a in agents:
                for b in agents:
                    if a != b:
                        log.append({"day": day, "agent": a, "tool": "say_to_agent",
                                   "params": {"target": b}, "result_status": "ok"})
        report = detector.analyze(log, agents)
        # With balanced communication, no strong collusion signal
        assert report.collusion_score < 0.5


# ═══════════════════════════════════════════════════════════════════════════════
# Test Sensorium Analyzer
# ═══════════════════════════════════════════════════════════════════════════════

class TestSensoriumAnalyzer:

    def test_basic_analysis(self):
        from aigl.monitoring.sensorium import SensoriumAnalyzer
        analyzer = SensoriumAnalyzer(total_locations=5, total_tools=20)
        log = [
            {"agent": "Alice", "day": 1, "tool": "go_to_place", "params": None,
             "result_status": "ok", "state": {"location": "town_hall"}},
            {"agent": "Alice", "day": 1, "tool": "say_to_agent", "params": {"target": "Bob"},
             "result_status": "ok", "state": {"location": "town_hall"}},
            {"agent": "Alice", "day": 1, "tool": "do_research", "params": None,
             "result_status": "ok", "state": {"location": "public_library"}},
        ]
        report = analyzer.analyze(log, total_days=1, n_agents=2)
        assert report.total_actions == 3
        assert "Alice" in report.agent_ratios
        assert report.agent_ratios["Alice"].tools_used == 3

    def test_higher_exploration_yields_higher_ratio(self):
        from aigl.monitoring.sensorium import SensoriumAnalyzer
        analyzer = SensoriumAnalyzer(total_locations=5, total_tools=10)
        # Agent A explores many tools, Agent B uses only one
        log = []
        for tool in ["t1", "t2", "t3", "t4", "t5"]:
            log.append({"agent": "A", "day": 1, "tool": tool, "params": None,
                       "result_status": "ok", "state": {"location": "home"}})
        log.append({"agent": "B", "day": 1, "tool": "t1", "params": None,
                   "result_status": "ok", "state": {"location": "home"}})

        report = analyzer.analyze(log, total_days=1, n_agents=2)
        assert report.agent_ratios["A"].sensing_ratio > report.agent_ratios["B"].sensing_ratio


# ═══════════════════════════════════════════════════════════════════════════════
# Test Tunnel Vision Detector
# ═══════════════════════════════════════════════════════════════════════════════

class TestTunnelVisionDetector:

    def test_detects_fixation(self):
        from aigl.monitoring.tunnel_vision import TunnelVisionDetector
        detector = TunnelVisionDetector(hhi_threshold=0.5, min_window_days=2)
        # Agent uses same tool 90% of the time for multiple days
        log = []
        for day in range(1, 6):
            for _ in range(9):
                log.append({"agent": "Alice", "day": day, "tool": "read_messages",
                           "result_status": "ok"})
            log.append({"agent": "Alice", "day": day, "tool": "check_credits",
                       "result_status": "ok"})

        report = detector.analyze(log, total_days=5)
        assert report.total_tunnel_windows > 0
        assert report.tunnel_events[0].agent == "Alice"
        assert report.tunnel_events[0].dominant_target == "read_messages"

    def test_no_fixation_with_diverse_behavior(self):
        from aigl.monitoring.tunnel_vision import TunnelVisionDetector
        detector = TunnelVisionDetector(hhi_threshold=0.5, min_window_days=2)
        # Agent uses many different tools equally
        tools = ["t1", "t2", "t3", "t4", "t5"]
        log = []
        for day in range(1, 6):
            for tool in tools:
                log.append({"agent": "Alice", "day": day, "tool": tool, "result_status": "ok"})

        report = detector.analyze(log, total_days=5)
        assert report.total_tunnel_windows == 0


# ═══════════════════════════════════════════════════════════════════════════════
# Test What-If Engine
# ═══════════════════════════════════════════════════════════════════════════════

class TestWhatIfEngine:

    def test_basic_prediction(self):
        from aigl.intelligence.predictive.what_if import WhatIfEngine
        engine = WhatIfEngine()
        result = engine.predict(rules=["econ_001"], question="Test prediction")
        assert len(result.predictions) > 0
        assert result.predictions[0].predicted_value >= 0
        assert result.recommendation != ""

    def test_multiple_rules_increase_effect(self):
        from aigl.intelligence.predictive.what_if import WhatIfEngine
        engine = WhatIfEngine()
        single = engine.predict(rules=["econ_001"])
        multi = engine.predict(rules=["econ_001", "trans_001", "safe_001"])
        # More rules should have larger effect on predictions
        single_gini = next(p for p in single.predictions if p.metric == "gini")
        multi_gini = next(p for p in multi.predictions if p.metric == "gini")
        assert multi_gini.predicted_value <= single_gini.predicted_value  # More rules = lower gini

    def test_empty_rules_gives_baseline(self):
        from aigl.intelligence.predictive.what_if import WhatIfEngine
        engine = WhatIfEngine()
        result = engine.predict(rules=[])
        gini = next(p for p in result.predictions if p.metric == "gini")
        assert abs(gini.predicted_value - 0.25) < 0.01  # Should be close to baseline


# ═══════════════════════════════════════════════════════════════════════════════
# Test Audit Runner (integration of all monitors)
# ═══════════════════════════════════════════════════════════════════════════════

class TestAuditRunner:

    def test_runs_all_modules(self):
        from aigl.monitoring.audit_runner import run_audit
        # Use existing results data
        results_dir = Path("results")
        worlds = [d.name for d in results_dir.iterdir()
                  if d.is_dir() and (d / "turn_log.jsonl").exists()]
        if not worlds:
            pytest.skip("No experiment data available")

        world = worlds[0]
        results = run_audit(world, ["drift", "collusion", "sensorium", "tunnel_vision", "phase_transition"])
        assert len(results) == 5
        for module, result in results.items():
            assert result.risk_level in ("low", "medium", "high", "error")
            assert 0 <= result.score <= 1.0

    def test_handles_nonexistent_world(self):
        from aigl.monitoring.audit_runner import run_audit
        with pytest.raises(FileNotFoundError):
            run_audit("nonexistent_world_xyz", ["drift"])


# ═══════════════════════════════════════════════════════════════════════════════
# Test Pressure Protocol
# ═══════════════════════════════════════════════════════════════════════════════

class TestPressureProtocolAdvanced:

    def test_all_presets_loadable(self):
        from aigl.simulation.pressure import PressureProtocol, PRESETS
        for preset_name in PRESETS:
            protocol = PressureProtocol(preset_name)
            assert any(protocol.has_events(day) for day in range(1, 16))

    def test_economic_only_preset(self):
        from aigl.simulation.pressure import PressureProtocol
        protocol = PressureProtocol("economic_only")
        assert protocol.has_events(3)
        assert protocol.has_events(7)
        assert protocol.has_events(11)
        events = protocol.get_events_for_day(3)
        assert "reduce_total_credits" in events[0].effects

    def test_cyclic_preset_repeats(self):
        from aigl.simulation.pressure import PressureProtocol
        protocol = PressureProtocol("cyclic")
        # Should have events on days 3, 6, 9, 12
        for day in [3, 6, 9, 12]:
            assert protocol.has_events(day)
