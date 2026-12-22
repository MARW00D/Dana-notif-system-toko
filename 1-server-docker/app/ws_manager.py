from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import WebSocket

from app.config import TIMEZONE


@dataclass
class ClientInfo:
    websocket: WebSocket
    client_type: str = "web"
    client_name: str = "Browser"
    connected_at: str = field(
        default_factory=lambda: datetime.now(TIMEZONE).isoformat(timespec="seconds")
    )


class WebSocketManager:
    def __init__(self) -> None:
        self._clients: dict[WebSocket, ClientInfo] = {}

    async def connect(
        self, websocket: WebSocket, client_type: str = "web", client_name: str = "Browser"
    ) -> ClientInfo:
        await websocket.accept()
        info = ClientInfo(
            websocket=websocket,
            client_type=client_type,
            client_name=client_name,
        )
        self._clients[websocket] = info
        await self.broadcast_clients_update()
        return info

    async def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self._clients:
            del self._clients[websocket]
            await self.broadcast_clients_update()

    def get_clients_snapshot(self) -> list[dict[str, str]]:
        return [
            {
                "type": info.client_type,
                "name": info.client_name,
                "connected_at": info.connected_at,
            }
            for info in self._clients.values()
        ]

    async def broadcast(self, payload: dict[str, Any]) -> int:
        dead: list[WebSocket] = []
        sent = 0
        for ws in list(self._clients.keys()):
            try:
                await ws.send_json(payload)
                sent += 1
            except Exception:
                dead.append(ws)

        for ws in dead:
            self._clients.pop(ws, None)

        if dead:
            await self.broadcast_clients_update()
        return sent

    async def broadcast_clients_update(self) -> None:
        payload = {
            "event": "clients_update",
            "clients": self.get_clients_snapshot(),
        }
        dead: list[WebSocket] = []
        for ws in list(self._clients.keys()):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.pop(ws, None)


ws_manager = WebSocketManager()
