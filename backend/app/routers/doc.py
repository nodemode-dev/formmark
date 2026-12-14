from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.cmd import runner
from app.doc import model, outline
from app.doc.project import project as document

router = APIRouter(tags=["doc"])
PREVIEW_MAX = 400


@router.get("/doc/glyphs")
def previews(names: str = Query("", max_length=40000), master: str = Query("", max_length=63)) -> dict:
    doc = document()
    with doc.lock:
        if doc.data is None:
            return {"revision": doc.revision, "glyphs": {}}
        try:
            i = model.master_index(doc.data, master or None)
        except model.ModelError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None
        glyphs = doc.data["masters"][i]["glyphs"]
        out = {}
        for name in [n for n in names.split(",") if n][:PREVIEW_MAX]:
            g = glyphs.get(name)
            if g is None:
                continue
            try:
                out[name] = {"path": outline.svg_path(g, glyphs), "width": g.get("width", 0)}
            except model.ModelError:
                out[name] = {"path": "", "width": g.get("width", 0)}
        return {"revision": doc.revision, "glyphs": out}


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
