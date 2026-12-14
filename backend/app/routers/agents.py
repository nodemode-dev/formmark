from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import consent

router = APIRouter(tags=["agents"])


class ChoiceBody(BaseModel):
    value: str = Field(max_length=20)


class BlockedBody(BaseModel):
    blocked: bool


class Result(BaseModel):
    allowed: bool
    once: bool = True


class ResultBody(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    result: Result


class WindowBody(BaseModel):
    glyph: str = Field("", max_length=63)
    selection: str = Field("", max_length=20000)
    master: str = Field("", max_length=63)
    view: str = Field("", max_length=40)


@router.post("/window")
def window(body: WindowBody) -> dict:
    from app.cmd.commands import agent

    agent.window_report(body.glyph, body.selection, body.master, body.view)
    return {"ok": True}


@router.get("/agents")
def read() -> dict:
    return consent.state()


@router.post("/agents/choice")
async def choice(body: ChoiceBody) -> dict:
    try:
        return consent.set_choice(body.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/agents/blocked")
async def blocked(body: BlockedBody) -> dict:
    current = consent.state()["choice"]
    if body.blocked:
        return consent.set_choice("blocked")
    return consent.set_choice("ask") if current == "blocked" else consent.state()


@router.get("/mcp/bridge/questions")
def questions() -> dict:
    return {"questions": consent.questions()}


@router.post("/mcp/bridge/result")
async def result(body: ResultBody) -> dict:
    if not consent.answer(body.id, body.result.allowed, body.result.allowed and not body.result.once):
        raise HTTPException(status_code=404, detail="That question is no longer waiting: it was answered, withdrawn or timed out.")
    return {"ok": True}
