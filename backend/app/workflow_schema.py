from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

from app.models import WorkspaceRole
from app.tools_registry import TOOL_REGISTRY


class BaseStep(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    next_step_id: str | None = None


class TriggerStep(BaseStep):
    type: Literal["trigger"] = "trigger"
    trigger_type: Literal["manual", "schedule", "webhook", "gmail"] = "manual"
    instructions: str = ""


class AiTaskStep(BaseStep):
    type: Literal["ai_task"] = "ai_task"
    instructions: str = Field(min_length=1)


class ToolActionStep(BaseStep):
    type: Literal["tool_action"] = "tool_action"
    tool_name: str = Field(min_length=1)
    instructions: str = ""
    owner_override_no_approval: bool = False
    requires_approval: bool = False


class ConditionStep(BaseStep):
    type: Literal["condition"] = "condition"
    instructions: str = Field(min_length=1)
    true_next_step_id: str | None = None
    false_next_step_id: str | None = None


class HumanApprovalStep(BaseStep):
    type: Literal["human_approval"] = "human_approval"
    instructions: str = ""


class WaitStep(BaseStep):
    type: Literal["wait"] = "wait"
    duration_seconds: int = Field(default=60, ge=1)
    instructions: str = ""


class EndStep(BaseStep):
    type: Literal["end"] = "end"
    instructions: str = ""


WorkflowStep = Annotated[
    Union[
        TriggerStep,
        AiTaskStep,
        ToolActionStep,
        ConditionStep,
        HumanApprovalStep,
        WaitStep,
        EndStep,
    ],
    Field(discriminator="type"),
]


class WorkflowDefinition(BaseModel):
    steps: list[WorkflowStep]


class WorkflowValidationError(BaseModel):
    step_id: str
    message: str


def _resolve_edges(steps: list[WorkflowStep]) -> dict[str, list[str]]:
    """Build adjacency list from explicit next_step_id fields or linear order."""
    edges: dict[str, list[str]] = {}
    for idx, step in enumerate(steps):
        if isinstance(step, EndStep):
            edges[step.id] = []
        elif isinstance(step, ConditionStep):
            targets: list[str] = []
            if step.true_next_step_id:
                targets.append(step.true_next_step_id)
            if step.false_next_step_id:
                targets.append(step.false_next_step_id)
            if not targets and step.next_step_id:
                targets.append(step.next_step_id)
            if not targets and idx + 1 < len(steps):
                targets.append(steps[idx + 1].id)
            edges[step.id] = targets
        else:
            if step.next_step_id:
                edges[step.id] = [step.next_step_id]
            elif idx + 1 < len(steps):
                edges[step.id] = [steps[idx + 1].id]
            else:
                edges[step.id] = []
    return edges


def validate_workflow(
    workflow: WorkflowDefinition,
    actor_role: WorkspaceRole = WorkspaceRole.builder,
) -> list[WorkflowValidationError]:
    errors: list[WorkflowValidationError] = []
    steps = workflow.steps

    if not steps:
        errors.append(
            WorkflowValidationError(
                step_id="workflow",
                message="Add at least a Trigger step and an End step.",
            )
        )
        return errors

    # 1. Unique step IDs
    step_map: dict[str, WorkflowStep] = {}
    for step in steps:
        if step.id in step_map:
            errors.append(
                WorkflowValidationError(
                    step_id=step.id,
                    message=f"Step '{step.id}' uses a duplicate step id.",
                )
            )
        else:
            step_map[step.id] = step

    # 2. Exactly one trigger
    triggers = [s for s in steps if s.type == "trigger"]
    if len(triggers) == 0:
        errors.append(
            WorkflowValidationError(
                step_id=steps[0].id,
                message="Workflow must have exactly one Trigger step.",
            )
        )
        return errors
    if len(triggers) > 1:
        for extra in triggers[1:]:
            errors.append(
                WorkflowValidationError(
                    step_id=extra.id,
                    message=f"Step '{extra.id}' is an extra Trigger; only one Trigger is allowed.",
                )
            )

    # 3. Registered tools check
    for step in steps:
        if isinstance(step, ToolActionStep) and step.tool_name not in TOOL_REGISTRY:
            errors.append(
                WorkflowValidationError(
                    step_id=step.id,
                    message=f"Step '{step.id}' references unknown tool '{step.tool_name}'.",
                )
            )

    edges = _resolve_edges(steps)

    # Check dangling target references
    for src_id, targets in edges.items():
        for target_id in targets:
            if target_id not in step_map:
                errors.append(
                    WorkflowValidationError(
                        step_id=src_id,
                        message=f"Step '{src_id}' points to missing step '{target_id}'.",
                    )
                )

    if errors:
        return errors

    # 4. Cycle detection & 5. Every path reaches End + 6. Side-effect approval check
    trigger_id = triggers[0].id
    visiting: set[str] = set()
    visited: set[str] = set()
    cycle_detected = False

    def dfs(current_id: str, prev_step: WorkflowStep | None) -> None:
        nonlocal cycle_detected
        if current_id in visiting:
            cycle_detected = True
            errors.append(
                WorkflowValidationError(
                    step_id=current_id,
                    message=f"Step '{current_id}' creates a loop; loops are not allowed.",
                )
            )
            return

        step = step_map[current_id]

        # Side-effect tool check
        if isinstance(step, ToolActionStep):
            tool = TOOL_REGISTRY[step.tool_name]
            if tool.has_side_effect:
                preceded_by_approval = (
                    prev_step is not None and prev_step.type == "human_approval"
                )
                if not preceded_by_approval:
                    if step.owner_override_no_approval:
                        if actor_role != WorkspaceRole.owner:
                            errors.append(
                                WorkflowValidationError(
                                    step_id=step.id,
                                    message=(
                                        f"Step '{step.id}' uses '{step.tool_name}' without approval; "
                                        "only a workspace Owner can override approval."
                                    ),
                                )
                            )
                    else:
                        errors.append(
                            WorkflowValidationError(
                                step_id=step.id,
                                message=(
                                    f"Step '{step.id}' uses '{step.tool_name}' which sends or writes data, "
                                    "so it must be preceded by a Human approval step."
                                ),
                            )
                        )

        targets = edges.get(current_id, [])
        if not targets and step.type != "end":
            errors.append(
                WorkflowValidationError(
                    step_id=step.id,
                    message=f"Step '{step.id}' does not reach an End step.",
                )
            )
            return

        visiting.add(current_id)
        for nxt in targets:
            dfs(nxt, step)
        visiting.remove(current_id)
        visited.add(current_id)

    dfs(trigger_id, None)

    if not cycle_detected:
        for step in steps:
            if step.id not in visited and step.id != trigger_id:
                # Unreachable orphan steps
                if step.type != "end":
                    errors.append(
                        WorkflowValidationError(
                            step_id=step.id,
                            message=f"Step '{step.id}' is not connected to the workflow from the Trigger.",
                        )
                    )

    return errors
