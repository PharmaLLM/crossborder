import asyncio
import json
from typing import Dict, Set
from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger


class ConnectionManager:

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self._counter = 0

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        self._counter += 1
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        removed = websocket in self.active_connections
        self.active_connections.discard(websocket)
        if removed:
            logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")

    async def send_personal(self, websocket: WebSocket, message: dict):
        if websocket not in self.active_connections:
            return
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.debug(f"WebSocket send failed (client likely disconnected): {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: dict):
        disconnected = set()
        for connection in list(self.active_connections):
            try:
                await connection.send_text(json.dumps(message))
            except Exception as e:
                logger.debug(f"WebSocket broadcast failed: {e}")
                disconnected.add(connection)
        for conn in disconnected:
            self.disconnect(conn)

    async def handle_ping(self, websocket: WebSocket, payload: dict):
        await self.send_personal(websocket, {"type": "pong", "payload": {}, "timestamp": int(time.time())})

    async def handle_message(self, websocket: WebSocket, raw_message: str):
        try:
            data = json.loads(raw_message)
            msg_type = data.get("type", "")
            payload = data.get("payload", {})

            if msg_type == "ping":
                await self.handle_ping(websocket, payload)
            else:
                logger.debug(f"Received message type: {msg_type}")
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON from WebSocket: {raw_message[:100]}")

    @property
    def connection_count(self) -> int:
        return len(self.active_connections)


manager = ConnectionManager()


async def ws_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            message = await websocket.receive_text()
            await manager.handle_message(websocket, message)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.debug(f"WebSocket connection ended: {e}")
        manager.disconnect(websocket)


async def notify_comment_new(comment_data: dict):
    await manager.broadcast({
        "type": "comment_new",
        "payload": comment_data,
        "timestamp": int(__import__('time').time()),
    })


async def notify_data_update(module: str, data: dict):
    await manager.broadcast({
        "type": "data_update",
        "payload": {"module": module, "data": data},
        "timestamp": int(__import__('time').time()),
    })


async def notify_notification(title: str, message: str):
    await manager.broadcast({
        "type": "notification",
        "payload": {"title": title, "message": message},
        "timestamp": int(__import__('time').time()),
    })
