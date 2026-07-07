"""
AIGL Storage Backend — DuckDB-based analytical storage.

Provides fast columnar queries over experiment data (traces, AWI snapshots,
governance logs). JSONL files are the primary store; DuckDB provides an
analytical query layer on top.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("aigl.storage")


class StorageBackend:
    """Unified storage interface for AIGL experiment data.

    Primary storage: JSONL files (zero dependency, portable)
    Query layer: DuckDB (for analytical queries across experiments)

    Usage:
        store = StorageBackend("data/experiments")
        store.save_run("exp_001", "run_01", turn_log=entries, awi=snapshots)
        results = store.query("SELECT agent, COUNT(*) FROM traces WHERE day > 5 GROUP BY agent")
    """

    def __init__(self, base_dir: str | Path = "data/experiments"):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._db = None

    def _get_db(self):
        """Lazy-init DuckDB connection."""
        if self._db is None:
            try:
                import duckdb
                db_path = self.base_dir / "_analytics.duckdb"
                self._db = duckdb.connect(str(db_path))
                self._init_schema()
            except ImportError:
                log.warning("DuckDB not available. Query features disabled. Install: pip install duckdb")
                return None
        return self._db

    def _init_schema(self):
        """Create analytical tables if they don't exist."""
        if self._db is None:
            return
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id VARCHAR PRIMARY KEY,
                name VARCHAR,
                type VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                total_runs INTEGER,
                status VARCHAR
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id VARCHAR PRIMARY KEY,
                experiment_id VARCHAR,
                condition VARCHAR,
                replication INTEGER,
                days_completed INTEGER,
                agents_alive INTEGER,
                total_crimes INTEGER,
                gini DOUBLE,
                governance_blocks INTEGER,
                duration_seconds DOUBLE,
                success BOOLEAN
            )
        """)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS awi_snapshots (
                experiment_id VARCHAR,
                run_id VARCHAR,
                day INTEGER,
                agents_alive INTEGER,
                total_crimes INTEGER,
                gini DOUBLE,
                total_credits DOUBLE,
                total_proposals INTEGER
            )
        """)

    # ── Write Operations ──────────────────────────────────────────────────────

    def save_experiment(self, experiment_id: str, config: dict) -> Path:
        """Save experiment metadata."""
        exp_dir = self.base_dir / experiment_id
        exp_dir.mkdir(parents=True, exist_ok=True)

        meta_path = exp_dir / "metadata.json"
        meta_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

        # Index in DuckDB
        db = self._get_db()
        if db:
            try:
                db.execute("""
                    INSERT OR REPLACE INTO experiments (experiment_id, name, type, total_runs, status)
                    VALUES (?, ?, ?, ?, ?)
                """, [
                    experiment_id,
                    config.get("name", ""),
                    config.get("type", "rct"),
                    config.get("total_runs", 0),
                    "created",
                ])
            except Exception as e:
                log.warning(f"DuckDB index failed: {e}")

        return meta_path

    def save_run(
        self,
        experiment_id: str,
        run_id: str,
        turn_log: Optional[list[dict]] = None,
        awi: Optional[list[dict]] = None,
        governance_log: Optional[list[dict]] = None,
        summary: Optional[dict] = None,
    ) -> Path:
        """Save a single run's data."""
        run_dir = self.base_dir / experiment_id / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        # Turn log (JSONL)
        if turn_log:
            with open(run_dir / "turn_log.jsonl", "w", encoding="utf-8") as f:
                for entry in turn_log:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        # AWI snapshots
        if awi:
            (run_dir / "awi.json").write_text(
                json.dumps(awi, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        # Governance log
        if governance_log:
            (run_dir / "governance_log.json").write_text(
                json.dumps(governance_log, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        # Summary
        if summary:
            (run_dir / "summary.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        # Index in DuckDB
        db = self._get_db()
        if db and summary:
            try:
                db.execute("""
                    INSERT OR REPLACE INTO runs
                    (run_id, experiment_id, condition, replication, days_completed,
                     agents_alive, total_crimes, gini, governance_blocks, duration_seconds, success)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    run_id, experiment_id,
                    summary.get("condition", ""),
                    summary.get("replication", 0),
                    summary.get("days_completed", 0),
                    summary.get("agents_alive", 0),
                    summary.get("total_crimes", 0),
                    summary.get("gini", 0.0),
                    summary.get("governance_blocks", 0),
                    summary.get("duration_seconds", 0.0),
                    summary.get("success", True),
                ])
            except Exception as e:
                log.warning(f"DuckDB run index failed: {e}")

        if db and awi:
            try:
                for snap in awi:
                    db.execute("""
                        INSERT INTO awi_snapshots
                        (experiment_id, run_id, day, agents_alive, total_crimes, gini, total_credits, total_proposals)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, [
                        experiment_id, run_id,
                        snap.get("day", 0),
                        snap.get("agents_alive", 0),
                        snap.get("total_crimes", 0),
                        snap.get("gini", 0.0),
                        snap.get("total_credits", 0.0),
                        snap.get("total_proposals", 0),
                    ])
            except Exception as e:
                log.warning(f"DuckDB AWI index failed: {e}")

        return run_dir

    # ── Read Operations ───────────────────────────────────────────────────────

    def load_experiment(self, experiment_id: str) -> Optional[dict]:
        """Load experiment metadata."""
        meta_path = self.base_dir / experiment_id / "metadata.json"
        if meta_path.exists():
            return json.loads(meta_path.read_text(encoding="utf-8"))
        return None

    def load_run_summary(self, experiment_id: str, run_id: str) -> Optional[dict]:
        """Load a run's summary."""
        summary_path = self.base_dir / experiment_id / "runs" / run_id / "summary.json"
        if summary_path.exists():
            return json.loads(summary_path.read_text(encoding="utf-8"))
        return None

    def load_run_awi(self, experiment_id: str, run_id: str) -> list[dict]:
        """Load a run's AWI snapshots."""
        awi_path = self.base_dir / experiment_id / "runs" / run_id / "awi.json"
        if awi_path.exists():
            return json.loads(awi_path.read_text(encoding="utf-8"))
        return []

    def list_experiments(self) -> list[dict]:
        """List all experiments."""
        experiments = []
        if self.base_dir.exists():
            for d in sorted(self.base_dir.iterdir()):
                if d.is_dir() and not d.name.startswith("_"):
                    meta = self.load_experiment(d.name)
                    experiments.append({
                        "experiment_id": d.name,
                        "name": meta.get("name", "") if meta else "",
                        "type": meta.get("type", "") if meta else "",
                    })
        return experiments

    def list_runs(self, experiment_id: str) -> list[str]:
        """List all runs for an experiment."""
        runs_dir = self.base_dir / experiment_id / "runs"
        if runs_dir.exists():
            return sorted(d.name for d in runs_dir.iterdir() if d.is_dir())
        return []

    # ── Query Operations (DuckDB) ─────────────────────────────────────────────

    def query(self, sql: str, params: list = None) -> list[dict]:
        """Execute an analytical SQL query against the indexed data.

        Returns list of row dicts.
        """
        db = self._get_db()
        if db is None:
            log.warning("DuckDB not available for queries")
            return []

        try:
            if params:
                result = db.execute(sql, params)
            else:
                result = db.execute(sql)
            columns = [desc[0] for desc in result.description]
            rows = result.fetchall()
            return [dict(zip(columns, row)) for row in rows]
        except Exception as e:
            log.error(f"Query failed: {e}")
            return []

    def query_cross_experiment(
        self,
        metric: str = "gini",
        group_by: str = "condition",
    ) -> list[dict]:
        """Cross-experiment analytical query.

        Example: average Gini across all experiments grouped by condition.
        """
        sql = f"""
            SELECT {group_by}, AVG({metric}) as avg_{metric},
                   STDDEV({metric}) as std_{metric}, COUNT(*) as n
            FROM runs
            GROUP BY {group_by}
            ORDER BY avg_{metric} DESC
        """
        return self.query(sql)

    def close(self):
        """Close DuckDB connection."""
        if self._db:
            self._db.close()
            self._db = None
