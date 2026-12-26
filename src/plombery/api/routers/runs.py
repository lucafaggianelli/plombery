from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import ValidationError

from plombery.api.authentication import NeedsAuth
from plombery.constants import MANUAL_TRIGGER_ID
from plombery.database.repository import (
    get_pipeline_run,
    get_task_run_output_by_id,
    list_pipeline_runs,
)
from plombery.database.schemas import PipelineRun, PipelineRunWithTaskRuns
from plombery.exceptions import InvalidDataPath
from plombery.orchestrator import orchestrator, run_pipeline_now
from plombery.orchestrator.data_storage import read_logs_file
from plombery.schemas import TaskOutputData


class JSONLResponse(Response):
    media_type = "application/jsonl"


router = APIRouter(
    prefix="/runs",
    tags=["Runs"],
    dependencies=[NeedsAuth],
)


DEFAULT_PAGE_SIZE = 30

MAX_PAGE_SIZE = 100


@router.get(
    "/",
    description=(
        "List the runs of a pipeline or of one of its triggers, newest first. "
        "Pages are walked by passing the id of the last run received as "
        "`before_id`; a page shorter than `limit` is the last one."
    ),
)
def list_runs(
    pipeline_id: str | None = None,
    trigger_id: str | None = None,
    limit: int = Query(
        DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
        description="How many runs to return",
    ),
    before_id: int | None = Query(
        None,
        description="Return only the runs older than this run id",
    ),
) -> list[PipelineRun]:
    return [
        PipelineRun.model_validate(run)
        for run in list_pipeline_runs(
            pipeline_id=pipeline_id,
            trigger_id=trigger_id,
            limit=limit,
            before_id=before_id,
        )
    ]


@router.get("/{run_id}", description="Get a single run with its task runs")
def get_run(run_id: int) -> PipelineRunWithTaskRuns:
    if not (pipeline_run := get_pipeline_run(run_id)):
        raise HTTPException(404, f"The pipeline run {run_id} doesn't exist")

    return PipelineRunWithTaskRuns.model_validate(pipeline_run)


@router.post(
    "/{run_id}/rerun", description="Start a new run with the saved trigger and inputs"
)
async def rerun(run_id: int) -> PipelineRun:
    previous = get_pipeline_run(run_id)
    if not previous:
        raise HTTPException(404, f"The pipeline run {run_id} doesn't exist")

    pipeline = orchestrator.get_pipeline(previous.pipeline_id)
    if not pipeline:
        raise HTTPException(404, f"Pipeline {previous.pipeline_id} not found")
    if not pipeline.runnable:
        raise HTTPException(409, "The pipeline is not runnable")

    trigger = None
    if previous.trigger_id != MANUAL_TRIGGER_ID:
        trigger = next(
            (t for t in pipeline.triggers if t.id == previous.trigger_id), None
        )
        if trigger is None:
            raise HTTPException(404, f"Trigger {previous.trigger_id} not found")

    if pipeline.params:
        try:
            pipeline.params.model_validate(previous.input_params or {})
        except ValidationError as exc:
            raise HTTPException(
                422, "Saved inputs no longer match this pipeline"
            ) from exc

    return await run_pipeline_now(
        pipeline, trigger=trigger, params=previous.input_params, reason="rerun"
    )


@router.get(
    "/{run_id}/logs",
    response_class=JSONLResponse,
    description="Get the logs of a run, in JSONL format",
)
def get_run_logs(run_id: int) -> Response:
    try:
        logs = read_logs_file(run_id)
    except InvalidDataPath:
        raise HTTPException(status_code=400, detail="Invalid run ID")

    return JSONLResponse(content=logs)


@router.get(
    "/{run_id}/data/{task_run_id}", description="Get the output data of a task run"
)
def get_run_data(task_run_id: str) -> TaskOutputData:
    if not (output := get_task_run_output_by_id(task_run_id)):
        raise HTTPException(404, f"The task run {task_run_id} has no output data")

    return TaskOutputData.model_validate(output)
