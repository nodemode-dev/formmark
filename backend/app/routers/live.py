import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.doc.project import project as document

router = APIRouter(tags=["live"])
MAX_CLIENTS = 32
SEND_LIMIT = 5.0


class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.tasks: set[asyncio.Task] = set()

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def publish(self, message: dict) -> None:
        loop = self.loop
        if loop is None or loop.is_closed() or not self.clients:
            return
        loop.call_soon_threadsafe(self.schedule, message)

    def schedule(self, message: dict) -> None:
        task = asyncio.ensure_future(self.send(message))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def send(self, message: dict) -> None:
        await asyncio.gather(*(self.give(client, message) for client in list(self.clients)))

    async def give(self, client: WebSocket, message: dict) -> None:
        try:
            await asyncio.wait_for(client.send_json(message), SEND_LIMIT)
        except Exception:
            self.clients.discard(client)


hub = Hub()


@router.websocket("/live")
async def live(socket: WebSocket) -> None:
    if len(hub.clients) >= MAX_CLIENTS:
        await socket.close(code=4429)
        return
    await socket.accept()
    hub.clients.add(socket)
    try:
        await socket.send_json({"type": "doc", "revision": document().revision})
        while True:
            text = await socket.receive_text()
            try:
                said = json.loads(text)
            except ValueError:
                continue
            if isinstance(said, dict) and said.get("type") == "ping":
                if socket not in hub.clients:
                    await socket.close(code=1011)
                    return
                await hub.give(socket, {"type": "pong", "n": said.get("n")})
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(socket)
