from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.cmd import registry, runner
from app.doc import actions

router = APIRouter(tags=["commands"])


class RunBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    params: dict = Field(default_factory=dict)


@router.get("")
def catalogue() -> dict:
    return {"commands": registry.catalogue()}


@router.post("/run")
async def run(body: RunBody) -> dict:
    try:
        answer = await run_in_threadpool(runner.run, body.name, body.params)
        actions.note(body.name, body.params)
        return answer
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except registry.Exists as exc:
        raise HTTPException(status_code=409, detail={"message": str(exc), "code": "exists", "fact": exc.fact, "param": exc.param})
    except registry.CommandError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
