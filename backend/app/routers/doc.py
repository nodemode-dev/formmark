from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.cmd import runner
from app.doc.document import document

router = APIRouter(tags=["doc"])


class StepBody(BaseModel):
    steps: int = Field(1, ge=1, le=200)


@router.get("/doc")
def read() -> dict:
    return document().snapshot()


@router.get("/history")
def history() -> dict:
    return document().history()


@router.post("/undo")
async def undo(body: StepBody | None = None) -> dict:
    return await run_in_threadpool(runner.undo, body.steps if body else 1)


@router.post("/redo")
async def redo(body: StepBody | None = None) -> dict:
    return await run_in_threadpool(runner.redo, body.steps if body else 1)
