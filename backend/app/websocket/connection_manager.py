"""
MIRA Backend - WebSocket Connection Manager
Handles real-time client connection tracking, message streaming, and barge-in task cancellation.
"""
import logging
import asyncio
import uuid
from typing import Dict, Optional, Set
from fastapi import WebSocket

logger = logging.getLogger("mira.websocket.manager")


class ActiveConnection:
    """Represents a connected WebSocket client session."""
    def __init__(self, conn_id: str, websocket: WebSocket, user_id: str):
        self.conn_id = conn_id
        self.websocket = websocket
        self.user_id = user_id
        self.active_task: Optional[asyncio.Task] = None
        self.state: str = "idle"  # idle, recording, processing, speaking


class ConnectionManager:
    """Manages active WebSocket connections with safe cancellation support."""

    def __init__(self):
        self._connections: Dict[str, ActiveConnection] = {}
        self._user_connections: Dict[str, Set[str]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, user_id: str) -> str:
        """Register and accept a new WebSocket connection."""
        conn_id = str(uuid.uuid4())
        await websocket.accept()

        async with self._lock:
            conn = ActiveConnection(conn_id, websocket, user_id)
            self._connections[conn_id] = conn
            if user_id not in self._user_connections:
                self._user_connections[user_id] = set()
            self._user_connections[user_id].add(conn_id)

        logger.info(f"WebSocket client connected: user={user_id}, conn={conn_id}")
        return conn_id

    async def disconnect(self, conn_id: str):
        """Clean up disconnected socket and cancel any ongoing tasks."""
        async with self._lock:
            conn = self._connections.pop(conn_id, None)
            if conn:
                if conn.active_task and not conn.active_task.done():
                    conn.active_task.cancel()
                user_conns = self._user_connections.get(conn.user_id)
                if user_conns:
                    user_conns.discard(conn_id)
                    if not user_conns:
                        self._user_connections.pop(conn.user_id, None)
                logger.info(f"WebSocket client disconnected: user={conn.user_id}, conn={conn_id}")

    def get_connection(self, conn_id: str) -> Optional[ActiveConnection]:
        """Fetch connection object by ID."""
        return self._connections.get(conn_id)

    def set_task(self, conn_id: str, task: Optional[asyncio.Task]):
        """Associate an active generation or processing task with this connection."""
        conn = self._connections.get(conn_id)
        if conn:
            conn.active_task = task

    def cancel_task(self, conn_id: str) -> bool:
        """
        Barge-in / Interruption:
        Cancel the ongoing processing/synthesis task for this connection.
        """
        conn = self._connections.get(conn_id)
        if conn and conn.active_task and not conn.active_task.done():
            conn.active_task.cancel()
            conn.active_task = None
            conn.state = "idle"
            logger.info(f"Interrupted/cancelled ongoing turn for connection {conn_id}")
            return True
        return False

    async def send_json(self, conn_id: str, data: dict):
        """Send JSON payload to client safely."""
        conn = self._connections.get(conn_id)
        if conn:
            try:
                await conn.websocket.send_json(data)
            except Exception as e:
                logger.warning(f"Error sending JSON to client {conn_id}: {e}")

    async def send_bytes(self, conn_id: str, data: bytes):
        """Send binary data (e.g. raw audio) to client safely."""
        conn = self._connections.get(conn_id)
        if conn:
            try:
                await conn.websocket.send_bytes(data)
            except Exception as e:
                logger.warning(f"Error sending bytes to client {conn_id}: {e}")


# Singleton instance
manager = ConnectionManager()


def get_connection_manager() -> ConnectionManager:
    return manager
