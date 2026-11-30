import os
import time
from contextlib import contextmanager
from typing import Any, Callable, TypedDict
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlmodel import Session, select

from app.guardrails import check_guardrails_before_model_call
from app.models import Run, RunStatus, RunStep, Workspace, utc_now
from app.tools_registry import TOOL_REGISTRY, ToolRiskLevel
from app.workflow_schema import (
    ConditionStep,
    EndStep,
    WorkflowDefinition,
    WorkflowStep,
    _resolve_edges,
)

ModelFn = Callable[[WorkflowStep, dict[str, Any]], dict[str, Any]]
ToolFn = Callable[[str, dict[str, Any]], dict[str, Any]]


class WorkflowState(TypedDict, total=False):
    input_payload: dict[str, Any]
    last_output: dict[str, Any]
    step_count: int
    condition_result: bool


class RunCancelledError(RuntimeError):
    pass


class MaxStepsExceededError(RuntimeError):
    pass


class RunTimeoutError(RuntimeError):
    pass


class RunRejectedError(RuntimeError):
    pass


def default_model_fn(step: WorkflowStep, state: dict[str, Any]) -> dict[str, Any]:
    return {
        "output": {"text": f"Processed: {step.title}", "input": state.get("last_output")},
        "model_used": "default",
        "tokens_total": 0,
        "cost_usd": 0.0,
    }


def default_tool_fn(tool_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    return {"tool": tool_name, "status": "ok", "inputs": inputs}


@contextmanager
def open_postgres_checkpointer():
    """Open a PostgresSaver using the session-mode connection string."""
    conn_str = os.getenv("SESSION_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    if not conn_str:
        yield MemorySaver()
        return
    if conn_str.startswith("postgresql+psycopg://"):
        conn_str = conn_str.replace("postgresql+psycopg://", "postgresql://", 1)
    with PostgresSaver.from_conn_string(conn_str) as saver:
        saver.setup()
        yield saver


def _get_existing_step(
    session: Session,
    run_id: UUID,
    step_id: str,
) -> RunStep | None:
    return session.exec(
        select(RunStep).where(
            RunStep.run_id == run_id,
            RunStep.step_id == step_id,
        )
    ).first()


def compile_workflow_graph(
    workflow: WorkflowDefinition,
    session: Session,
    run: Run,
    checkpointer: BaseCheckpointSaver,
    model_fn: ModelFn = default_model_fn,
    tool_fn: ToolFn = default_tool_fn,
    started_monotonic: float | None = None,
    on_before_step: Callable[[WorkflowStep], None] | None = None,
):
    """Compile a WorkflowDefinition into a LangGraph StateGraph with step idempotency."""
    start_time = started_monotonic if started_monotonic is not None else time.monotonic()
    step_map: dict[str, WorkflowStep] = {s.id: s for s in workflow.steps}
    step_index_map: dict[str, int] = {s.id: idx for idx, s in enumerate(workflow.steps)}
    edges = _resolve_edges(workflow.steps)

    triggers = [s for s in workflow.steps if s.type == "trigger"]
    if not triggers:
        raise ValueError("Workflow has no trigger step.")
    trigger_id = triggers[0].id

    graph = StateGraph(WorkflowState)

    def make_node(step: WorkflowStep):
        def node_fn(state: WorkflowState) -> WorkflowState:
            # Refresh run status for cancellation check
            session.refresh(run)
            if run.cancelled_at is not None or run.status == RunStatus.cancelled:
                raise RunCancelledError("Run was cancelled.")

            if time.monotonic() - start_time > run.timeout_seconds:
                raise RunTimeoutError(
                    f"Run exceeded timeout of {run.timeout_seconds}s."
                )

            next_count = int(state.get("step_count", 0)) + 1
            ws = session.get(Workspace, run.workspace_id)
            effective_max_steps = (
                min(run.max_steps, ws.max_steps_per_run) if ws else run.max_steps
            )
            if next_count > effective_max_steps:
                raise MaxStepsExceededError(
                    f"Run exceeded max_steps limit ({effective_max_steps})."
                )

            if on_before_step is not None:
                on_before_step(step)

            # Step-level idempotency: never repeat a succeeded step or side effect
            existing = _get_existing_step(session, run.id, step.id)
            if existing is not None and existing.status == RunStatus.succeeded:
                return {
                    "last_output": existing.outputs or {},
                    "step_count": next_count,
                    "condition_result": bool((existing.outputs or {}).get("result", True)),
                }

            step_started = time.monotonic()
            inputs_snapshot = {
                "input_payload": state.get("input_payload", {}),
                "last_output": state.get("last_output", {}),
            }

            if existing is None:
                step_row = RunStep(
                    workspace_id=run.workspace_id,
                    run_id=run.id,
                    step_id=step.id,
                    step_index=step_index_map[step.id],
                    title=step.title,
                    step_type=step.type,
                    status=RunStatus.running,
                    idempotency_key=f"{run.id}:{step.id}",
                    inputs=inputs_snapshot,
                )
                session.add(step_row)
                session.commit()
                session.refresh(step_row)
            else:
                step_row = existing
                step_row.status = RunStatus.running
                step_row.error_message = None
                step_row.updated_at = utc_now()
                session.add(step_row)
                session.commit()

            try:
                outputs: dict[str, Any] = {}
                tool_calls: list[dict[str, Any]] | None = None
                model_used: str | None = None
                tokens_total: int | None = None
                cost_usd = 0.0
                cond_result = True

                if step.type == "trigger":
                    outputs = {"payload": state.get("input_payload", {})}
                elif step.type == "ai_task":
                    check_guardrails_before_model_call(
                        session=session,
                        workspace_id=run.workspace_id,
                        agent_id=run.agent_id,
                    )
                    res = model_fn(step, dict(state))
                    outputs = res.get("output", {})
                    model_used = res.get("model_used")
                    tokens_total = res.get("tokens_total")
                    cost_usd = float(res.get("cost_usd", 0.0) or 0.0)
                elif step.type == "tool_action":
                    is_dry_run = bool((run.input_payload or {}).get("__dry_run"))
                    registered_tool = TOOL_REGISTRY.get(step.tool_name)
                    if is_dry_run and (
                        registered_tool is None
                        or registered_tool.risk_level
                        in (ToolRiskLevel.write, ToolRiskLevel.external)
                        or registered_tool.has_side_effect
                    ):
                        tool_res = {
                            "simulated": True,
                            "dry_run": True,
                            "tool": step.tool_name,
                            "risk_level": (
                                registered_tool.risk_level.value
                                if registered_tool is not None
                                else "unknown"
                            ),
                            "would_send": inputs_snapshot,
                        }
                        outputs = tool_res
                        tool_calls = [
                            {
                                "tool_name": step.tool_name,
                                "simulated": True,
                                "result": tool_res,
                            }
                        ]
                    else:
                        tool_res = tool_fn(step.tool_name, inputs_snapshot)
                        outputs = tool_res
                        tool_calls = [{"tool_name": step.tool_name, "result": tool_res}]
                elif step.type == "condition":
                    res = model_fn(step, dict(state))
                    cond_result = bool(res.get("condition_result", True))
                    outputs = {"result": cond_result}
                elif step.type == "human_approval":
                    decision_data = interrupt(
                        {
                            "step_id": step.id,
                            "title": step.title,
                            "proposed": state.get("last_output", {}),
                        }
                    )
                    decision = (
                        decision_data.get("decision")
                        if isinstance(decision_data, dict)
                        else "approved"
                    )
                    if decision == "rejected":
                        raise RunRejectedError("Approval was rejected.")
                    edited = (
                        decision_data.get("edited_payload")
                        if isinstance(decision_data, dict)
                        else None
                    )
                    if edited is not None:
                        outputs = {"approved": True, "content": edited}
                    else:
                        outputs = {"approved": True, "proposed": state.get("last_output", {})}
                elif step.type == "wait":
                    outputs = {"status": "passed"}
                elif isinstance(step, EndStep):
                    outputs = {"completed": True, "final": state.get("last_output", {})}

                latency_ms = int((time.monotonic() - step_started) * 1000)
                step_row.status = RunStatus.succeeded
                step_row.outputs = outputs
                step_row.tool_calls = tool_calls
                step_row.model_used = model_used
                step_row.tokens_total = tokens_total
                step_row.cost_usd = cost_usd
                step_row.latency_ms = latency_ms
                step_row.updated_at = utc_now()
                session.add(step_row)

                run.cost_usd = float(run.cost_usd or 0.0) + cost_usd
                run.updated_at = utc_now()
                session.add(run)
                session.commit()

                return {
                    "last_output": outputs,
                    "step_count": next_count,
                    "condition_result": cond_result,
                }
            except Exception as exc:
                latency_ms = int((time.monotonic() - step_started) * 1000)
                step_row.status = RunStatus.failed
                step_row.latency_ms = latency_ms
                step_row.error_message = str(exc)
                step_row.updated_at = utc_now()
                session.add(step_row)
                session.commit()
                raise

        return node_fn

    for step in workflow.steps:
        graph.add_node(step.id, make_node(step))

    graph.add_edge(START, trigger_id)

    for step in workflow.steps:
        if isinstance(step, EndStep):
            graph.add_edge(step.id, END)
        elif isinstance(step, ConditionStep):
            true_target = step.true_next_step_id or END
            false_target = step.false_next_step_id or END

            def route_cond(
                state: WorkflowState,
                _t: str = true_target,
                _f: str = false_target,
            ) -> str:
                return _t if state.get("condition_result", True) else _f

            graph.add_conditional_edges(step.id, route_cond)
        else:
            targets = edges.get(step.id, [])
            if targets:
                graph.add_edge(step.id, targets[0])
            else:
                graph.add_edge(step.id, END)

    return graph.compile(checkpointer=checkpointer)
