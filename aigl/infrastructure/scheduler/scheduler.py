"""
AIGL Scheduler — 异步任务调度器。

管理实验运行的并行执行、优先级队列、断点续跑。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Coroutine, Optional

log = logging.getLogger("aigl.scheduler")


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class Task:
    """一个可调度的任务。"""
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = ""
    priority: TaskPriority = TaskPriority.NORMAL
    status: TaskStatus = TaskStatus.PENDING
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    completed_at: float = 0.0
    result: Any = None
    error: str = ""
    metadata: dict = field(default_factory=dict)

    @property
    def duration_seconds(self) -> float:
        if self.completed_at and self.started_at:
            return self.completed_at - self.started_at
        elif self.started_at:
            return time.time() - self.started_at
        return 0.0

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "name": self.name,
            "priority": self.priority.name,
            "status": self.status.value,
            "duration_seconds": self.duration_seconds,
            "error": self.error,
            "metadata": self.metadata,
        }


class Scheduler:
    """异步任务调度器。

    Features:
    - 优先级队列
    - 并发控制（semaphore）
    - 预算感知（API 消耗超限时暂停）
    - 断点续跑（通过 checkpoint 文件）
    - 任务状态追踪

    Usage:
        scheduler = Scheduler(max_concurrent=3, budget_limit=500)

        task = scheduler.submit(my_coroutine, name="run_001", priority=TaskPriority.HIGH)
        await scheduler.run_all()

        print(scheduler.get_status())
    """

    def __init__(
        self,
        max_concurrent: int = 2,
        budget_limit: float = float("inf"),
        checkpoint_dir: Optional[Path] = None,
    ):
        self.max_concurrent = max_concurrent
        self.budget_limit = budget_limit
        self.checkpoint_dir = checkpoint_dir

        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._tasks: list[Task] = []
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._spent: float = 0.0
        self._running: set[str] = set()
        self._callbacks: list[Callable] = []

    def submit(
        self,
        coro_factory: Callable[[], Coroutine],
        name: str = "",
        priority: TaskPriority = TaskPriority.NORMAL,
        metadata: Optional[dict] = None,
    ) -> Task:
        """Submit a task for execution.

        Args:
            coro_factory: A callable that returns a coroutine (not the coroutine itself)
            name: Human-readable task name
            priority: Execution priority
            metadata: Additional task metadata

        Returns:
            Task object for tracking
        """
        task = Task(name=name, priority=priority, metadata=metadata or {})
        task._coro_factory = coro_factory  # type: ignore
        self._tasks.append(task)
        # Lower priority value = higher priority in queue (negate for max-heap behavior)
        self._queue.put_nowait((-priority.value, task.created_at, task))
        log.info(f"[Scheduler] Task submitted: {task.name} (priority={priority.name})")
        return task

    async def run_all(self) -> list[Task]:
        """Execute all submitted tasks respecting concurrency limits."""
        workers = []
        while not self._queue.empty():
            _, _, task = await self._queue.get()
            workers.append(self._execute_task(task))

        await asyncio.gather(*workers, return_exceptions=True)

        # Save checkpoint
        if self.checkpoint_dir:
            self._save_checkpoint()

        return self._tasks

    async def _execute_task(self, task: Task):
        """Execute a single task with semaphore control."""
        async with self._semaphore:
            # Budget check
            if self._spent >= self.budget_limit:
                task.status = TaskStatus.CANCELLED
                task.error = "Budget limit exceeded"
                log.warning(f"[Scheduler] Task {task.name} cancelled: budget exceeded")
                return

            task.status = TaskStatus.RUNNING
            task.started_at = time.time()
            self._running.add(task.task_id)
            log.info(f"[Scheduler] Task started: {task.name}")

            try:
                coro = task._coro_factory()  # type: ignore
                task.result = await coro
                task.status = TaskStatus.COMPLETED
                log.info(f"[Scheduler] Task completed: {task.name} ({task.duration_seconds:.1f}s)")
            except Exception as e:
                task.status = TaskStatus.FAILED
                task.error = str(e)
                log.error(f"[Scheduler] Task failed: {task.name}: {e}")
            finally:
                task.completed_at = time.time()
                self._running.discard(task.task_id)

                # Notify callbacks
                for cb in self._callbacks:
                    try:
                        cb(task)
                    except Exception:
                        pass

    def on_task_complete(self, callback: Callable[[Task], None]):
        """Register a callback for task completion."""
        self._callbacks.append(callback)

    def get_status(self) -> dict:
        """Get scheduler status summary."""
        status_counts = {s.value: 0 for s in TaskStatus}
        for task in self._tasks:
            status_counts[task.status.value] += 1

        return {
            "total_tasks": len(self._tasks),
            "status": status_counts,
            "running": list(self._running),
            "budget_spent": self._spent,
            "budget_limit": self.budget_limit,
            "max_concurrent": self.max_concurrent,
        }

    def get_task(self, task_id: str) -> Optional[Task]:
        """Get a task by ID."""
        for task in self._tasks:
            if task.task_id == task_id:
                return task
        return None

    def cancel(self, task_id: str) -> bool:
        """Cancel a pending task."""
        task = self.get_task(task_id)
        if task and task.status == TaskStatus.PENDING:
            task.status = TaskStatus.CANCELLED
            return True
        return False

    # ── Checkpoint / Resume ───────────────────────────────────────────────────

    def _save_checkpoint(self):
        """Save scheduler state for resume."""
        if not self.checkpoint_dir:
            return
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = {
            "tasks": [t.to_dict() for t in self._tasks],
            "spent": self._spent,
            "timestamp": time.time(),
        }
        path = self.checkpoint_dir / "scheduler_checkpoint.json"
        path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_checkpoint(self) -> bool:
        """Load scheduler state from checkpoint."""
        if not self.checkpoint_dir:
            return False
        path = self.checkpoint_dir / "scheduler_checkpoint.json"
        if not path.exists():
            return False
        data = json.loads(path.read_text(encoding="utf-8"))
        self._spent = data.get("spent", 0.0)
        log.info(f"[Scheduler] Checkpoint loaded: {len(data.get('tasks', []))} tasks, spent={self._spent}")
        return True
