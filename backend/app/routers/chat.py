import asyncio
import json

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.services import chat, terminal

router = APIRouter(tags=["chat"])
MAX_SOCKETS = 8
_sockets = {"n": 0}


class StartBody(BaseModel):
    mode: str = Field("ask", max_length=20)
    fresh: bool = False


class SendBody(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)


class AnswerBody(BaseModel):
    id: str = Field(max_length=200)
    allow: bool


def _port(request: Request) -> int:
    server = request.scope.get("server")
    return terminal.note_port(server[1] if server and len(server) > 1 else None)


@router.get("/status")
async def status(fresh: bool = False) -> dict:
    terminal.bind(asyncio.get_running_loop())
    return await run_in_threadpool(chat.status, fresh)


@router.post("/start")
async def start(body: StartBody, request: Request) -> dict:
    terminal.bind(asyncio.get_running_loop())
    try:
        return await run_in_threadpool(chat.start, body.mode, body.fresh, _port(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=424, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/send")
def send(body: SendBody) -> dict:
    try:
        return chat.send(body.text)
    except BlockingIOError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/stop")
def stop() -> dict:
    return chat.stop()


@router.post("/permission")
def permission(body: AnswerBody) -> dict:
    if not chat.answer(body.id, body.allow):
        raise HTTPException(status_code=404, detail="That question is no longer waiting.")
    return {"ok": True}


@router.websocket("/stream")
async def stream(ws: WebSocket) -> None:
    terminal.bind(asyncio.get_running_loop())
    if _sockets["n"] >= MAX_SOCKETS:
        await ws.close(code=4429)
        return
    _sockets["n"] += 1
    await ws.accept()
    queue: asyncio.Queue = asyncio.Queue()
    chat.CHAT.subscribers.add(queue)

    async def outbound() -> None:
        for msg in chat.backlog():
            await ws.send_text(json.dumps(msg))
        await ws.send_text(json.dumps({"type": "state", **chat.CHAT.describe()}))
        while True:
            await ws.send_text(json.dumps(await queue.get()))

    sender = asyncio.create_task(outbound())
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _sockets["n"] = max(0, _sockets["n"] - 1)
        sender.cancel()
        chat.CHAT.subscribers.discard(queue)
