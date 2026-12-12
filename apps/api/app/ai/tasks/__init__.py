"""Every AI task, registered on import. Callers run one with app.ai.gateway.run_task(key, ...)."""

from app.ai.tasks import (  # noqa: F401
    candidate_summary,
    distractor_rewrite,
    learning_path,
    question_generation,
    result_explanation,
)
from app.ai.tasks.registry import TASKS, TaskDefinition, get

__all__ = ["TASKS", "TaskDefinition", "get"]
