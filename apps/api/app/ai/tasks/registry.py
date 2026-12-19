"""The AI tasks: each has a key, a prompt version, an input schema and an output schema.

A task's prompt changes only with a new version (the version is recorded on every usage row),
and every answer is checked against the output schema, then by the task's own check, before
anyone uses it. No output schema has a score, level, pass/fail or permission in it: AI explains
and suggests, the platform's own code decides.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


@dataclass(frozen=True)
class TaskDefinition:
    key: str
    version: str
    system: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    render: Callable[[Any], str]
    max_tokens: Callable[[Any], int]
    temperature: float
    # Seconds one provider call may take (the gateway's deadline caps it)
    timeout: float = 30.0
    # Turns the answer's JSON into the output; raises ValueError (or pydantic's
    # ValidationError) when it is unusable. Default: output_model.model_validate
    parse: Callable[[dict[str, Any], Any], BaseModel] | None = None
    # A check after parsing; raises AIOutputRejectedError to refuse the answer
    post_validate: Callable[[BaseModel, Any], BaseModel] | None = None

    def json_schema(self) -> dict[str, Any]:
        return self.output_model.model_json_schema()


TASKS: dict[str, TaskDefinition] = {}


def register(definition: TaskDefinition) -> TaskDefinition:
    if definition.key in TASKS:
        raise ValueError(f"AI task {definition.key} is registered twice")
    TASKS[definition.key] = definition
    return definition


def get(key: str) -> TaskDefinition:
    return TASKS[key]
