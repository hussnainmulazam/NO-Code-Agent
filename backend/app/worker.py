import json
import logging
import os
import time
from datetime import timedelta
from typing import Callable
from uuid import UUID, uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from sqlalchemy import or_
from sqlmodel import Session, select

from app.db import get_engine
from app.guardrails import GuardrailExceededError
from app.model_router import AllModelsFailedError
from app.notifications import notify_approval_waiting, notify_run_failed
from app.models import (
    Agent,
    AgentVersion,
    Approval,
    ApprovalStatus,
    Job,
    JobStatus,
    Run,
    RunStatus,
    utc_now,
)
from app.runtime.graph import (
    ModelFn,
    RunCancelledError,
    RunRejectedError,
    ToolFn,
    compile_workflow_graph,
    default_model_fn,
    default_tool_fn,
    open_postgres_checkpointer,
)
from app.workflow_schema import WorkflowDefinition, WorkflowStep

logger = logging.getLogger("handoff.worker")


def claim_next_job(
    session: Session,
    worker_id: str,
    lease_seconds: int = 30,
) -> Job | None:
    """Claim the next available job using SELECT FOR UPDATE SKIP LOCKED."""
    now = utc_now()
    stmt = (
        select(Job)
        .where(
            or_(
                (Job.status == JobStatus.queued) & (Job.available_at <= now),
                (Job.status == JobStatus.running)
                & (Job.lease_expires_at.is_not(None))
                & (Job.lease_expires_at <= now),
            )
        )
        .order_by(Job.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = session.exec(stmt).first()
    if job is None:
        return None

    job.status = JobStatus.running
    job.locked_by = worker_id
    job.attempts += 1
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.updated_at = now
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def heartbeat_job(
    session: Session,
    job: Job,
    worker_id: str,
    lease_seconds: int = 30,
) -> None:
    now = utc_now()
    if job.locked_by != worker_id:
        return
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.updated_at = now
    session.add(job)
    session.commit()


def process_job(
    session: Session,
    job: Job,
    worker_id: str,
    checkpointer: BaseCheckpointSaver,
    model_fn: ModelFn = default_model_fn,
    tool_fn: ToolFn = default_tool_fn,
    on_before_step: Callable[[WorkflowStep], None] | None = None,
) -> Run:
    run = session.get(Run, job.run_id)
    if run is None:
        job.status = JobStatus.dead_letter
        job.last_error = "Run not found."
        job.updated_at = utc_now()
        session.add(job)
        session.commit()
        raise RuntimeError("Run not found.")

    if run.cancelled_at is not None or run.status == RunStatus.cancelled:
        job.status = JobStatus.cancelled
        job.updated_at = utc_now()
        session.add(job)
        session.commit()
        return run

    version = session.get(AgentVersion, run.agent_version_id)
    if version is None:
        raise RuntimeError("AgentVersion not found.")

    workflow = WorkflowDefinition.model_validate(version.workflow_json)
    run.status = RunStatus.running
    run.updated_at = utc_now()
    session.add(run)
    session.commit()

    def _step_hook(step: WorkflowStep) -> None:
        heartbeat_job(session, job, worker_id)
        if on_before_step is not None:
            on_before_step(step)

    try:
        compiled = compile_workflow_graph(
            workflow=workflow,
            session=session,
            run=run,
            checkpointer=checkpointer,
            model_fn=model_fn,
            tool_fn=tool_fn,
            on_before_step=_step_hook,
        )

        # Check if resuming from an approved human_approval step
        latest_approval = session.exec(
            select(Approval)
            .where(Approval.run_id == run.id)
            .order_by(Approval.created_at.desc())
        ).first()

        if (
            latest_approval is not None
            and latest_approval.status == ApprovalStatus.approved
        ):
            graph_input = Command(
                resume={
                    "decision": "approved",
                    "edited_payload": latest_approval.edited_payload,
                }
            )
        else:
            graph_input = {
                "input_payload": run.input_payload,
                "last_output": run.input_payload,
                "step_count": 0,
            }

        result = compiled.invoke(
            graph_input,
            config={"configurable": {"thread_id": str(run.id)}},
        )

        interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
        if interrupts:
            intr_val = getattr(interrupts[0], "value", interrupts[0])
            step_id = (
                intr_val.get("step_id", "approval")
                if isinstance(intr_val, dict)
                else "approval"
            )
            proposed = (
                intr_val.get("proposed", {}) if isinstance(intr_val, dict) else {}
            )
            agent = session.get(Agent, run.agent_id)
            existing_approval = session.exec(
                select(Approval).where(
                    Approval.run_id == run.id,
                    Approval.step_id == step_id,
                    Approval.status == ApprovalStatus.pending,
                )
            ).first()
            created_approval: Approval | None = None
            if existing_approval is None:
                preview_text = (
                    proposed.get("draft")
                    or proposed.get("text")
                    or json.dumps(proposed, indent=2)
                )
                approval = Approval(
                    workspace_id=run.workspace_id,
                    run_id=run.id,
                    step_id=step_id,
                    agent_name=agent.name if agent else "Agent",
                    action_type="human_approval",
                    proposed_action=proposed if isinstance(proposed, dict) else {"value": proposed},
                    rendered_preview=str(preview_text),
                    reason=(
                        intr_val.get("title", "Approval required before continuing.")
                        if isinstance(intr_val, dict)
                        else "Approval required before continuing."
                    ),
                    status=ApprovalStatus.pending,
                    deadline=utc_now() + timedelta(hours=24),
                )
                session.add(approval)
                created_approval = approval

            run.status = RunStatus.waiting_approval
            run.updated_at = utc_now()
            session.add(run)

            job.status = JobStatus.completed
            job.lease_expires_at = None
            job.updated_at = utc_now()
            session.add(job)
            session.commit()
            session.refresh(run)
            if created_approval is not None:
                session.refresh(created_approval)
                notify_approval_waiting(session, created_approval)
            return run

        run.status = RunStatus.succeeded
        run.error_message = None
        run.updated_at = utc_now()
        session.add(run)

        job.status = JobStatus.completed
        job.lease_expires_at = None
        job.updated_at = utc_now()
        session.add(job)
        session.commit()
        session.refresh(run)
        return run

    except RunRejectedError as exc:
        run.status = RunStatus.failed
        run.error_message = str(exc)
        run.updated_at = utc_now()
        session.add(run)
        job.status = JobStatus.completed
        job.lease_expires_at = None
        job.updated_at = utc_now()
        session.add(job)
        session.commit()
        session.refresh(run)
        return run

    except GuardrailExceededError as exc:
        now = utc_now()
        run.status = RunStatus.failed
        run.error_message = str(exc)
        run.updated_at = now
        session.add(run)

        job.status = JobStatus.failed
        job.last_error = str(exc)
        job.lease_expires_at = None
        job.locked_by = None
        job.updated_at = now
        session.add(job)
        session.commit()
        session.refresh(run)
        notify_run_failed(session, run)
        return run

    except AllModelsFailedError as exc:
        now = utc_now()
        run.status = RunStatus.paused_retry
        run.error_message = str(exc)
        run.updated_at = now
        session.add(run)

        job.status = JobStatus.failed
        job.last_error = str(exc)
        job.lease_expires_at = None
        job.locked_by = None
        job.updated_at = now
        session.add(job)
        session.commit()
        session.refresh(run)
        return run

    except RunCancelledError:
        run.status = RunStatus.cancelled
        run.updated_at = utc_now()
        session.add(run)
        job.status = JobStatus.cancelled
        job.lease_expires_at = None
        job.updated_at = utc_now()
        session.add(job)
        session.commit()
        session.refresh(run)
        return run

    except Exception as exc:
        now = utc_now()
        job.last_error = str(exc)
        job.lease_expires_at = None
        job.locked_by = None

        if job.attempts >= job.max_attempts:
            job.status = JobStatus.dead_letter
            run.status = RunStatus.dead_letter
        else:
            backoff_seconds = 2 ** job.attempts
            job.status = JobStatus.queued
            job.available_at = now + timedelta(seconds=backoff_seconds)
            run.status = RunStatus.failed

        run.error_message = str(exc)
        run.updated_at = now
        job.updated_at = now
        session.add(run)
        session.add(job)
        session.commit()
        session.refresh(run)
        notify_run_failed(session, run)
        return run


def run_worker_loop(poll_interval: float = 2.0) -> None:
    worker_id = f"worker-{uuid4().hex[:8]}"
    logger.info("Starting worker %s", worker_id)
    engine = get_engine()
    with open_postgres_checkpointer() as checkpointer:
        while True:
            with Session(engine) as session:
                job = claim_next_job(session, worker_id=worker_id)
                if job is not None:
                    logger.info("Claimed job %s for run %s", job.id, job.run_id)
                    process_job(session, job, worker_id=worker_id, checkpointer=checkpointer)
                    continue
            time.sleep(poll_interval)


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_worker_loop()
