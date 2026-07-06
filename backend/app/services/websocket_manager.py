import json
import logging
from typing import Dict, List, Optional
from fastapi import WebSocket

from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.websocket_manager")


class WebSocketManager:
    """
    Manages active WebSocket connections for real-time progress updates and response streaming.
    """
    _instance: Optional["WebSocketManager"] = None
    
    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(WebSocketManager, cls).__new__(cls)
            cls._instance.active_connections = {}
        return cls._instance

    def __init__(self) -> None:
        # active_connections maps conversation_id (int) -> List[WebSocket]
        if not hasattr(self, "active_connections"):
            self.active_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, conversation_id: int) -> None:
        """
        Accepts the socket connection and registers it to the active pool.
        """
        await websocket.accept()
        if conversation_id not in self.active_connections:
            self.active_connections[conversation_id] = []
        self.active_connections[conversation_id].append(websocket)
        logger.info(f"WebSocket client connected to conversation ID: {conversation_id}. Total connections: {len(self.active_connections[conversation_id])}")

    def disconnect(self, websocket: WebSocket, conversation_id: int) -> None:
        """
        Deregisters the socket connection from the pool.
        """
        if conversation_id in self.active_connections:
            if websocket in self.active_connections[conversation_id]:
                self.active_connections[conversation_id].remove(websocket)
                logger.info(f"WebSocket client disconnected from conversation ID: {conversation_id}")
            if not self.active_connections[conversation_id]:
                del self.active_connections[conversation_id]

    async def send_json(self, websocket: WebSocket, data: dict) -> None:
        """
        Sends a single JSON message to a specific connection.
        """
        try:
            await websocket.send_text(json.dumps(data))
        except Exception as e:
            logger.error(f"Error sending message to WebSocket connection: {e}")

    async def send_to_conversation(self, conversation_id: int, data: dict) -> None:
        """
        Broadcasts JSON data to all clients registered under a conversation.
        """
        if conversation_id not in self.active_connections:
            return
        
        sockets = self.active_connections[conversation_id]
        logger.info(f"Broadcasting to {len(sockets)} sockets on conversation {conversation_id}: {data.get('type')}")
        
        # Make a copy to avoid mutation errors if sockets disconnect during iteration
        for socket in list(sockets):
            try:
                await socket.send_text(json.dumps(data))
            except Exception:
                # Cleanup broken socket
                self.disconnect(socket, conversation_id)

    async def broadcast_progress(self, conversation_id: int, step: str, message: str) -> None:
        """
        Broadcasts a search progress message update.
        Steps: "searching", "scraping", "ranking", "summarizing", "completed", "error"
        """
        await self.send_to_conversation(
            conversation_id,
            {
                "type": "progress",
                "step": step,
                "message": message
            }
        )

    async def broadcast_token(self, conversation_id: int, token: str) -> None:
        """
        Broadcasts a single text token for response streaming.
        """
        await self.send_to_conversation(
            conversation_id,
            {
                "type": "token",
                "token": token
            }
        )

    async def broadcast_complete(self, conversation_id: int, payload: dict) -> None:
        """
        Broadcasts the final complete payload containing full text, sources and data.
        """
        await self.send_to_conversation(
            conversation_id,
            {
                "type": "complete",
                "payload": payload
            }
        )
        
    async def broadcast_error(self, conversation_id: int, error_message: str) -> None:
        """
        Broadcasts an error notification.
        """
        await self.send_to_conversation(
            conversation_id,
            {
                "type": "error",
                "message": error_message
            }
        )
