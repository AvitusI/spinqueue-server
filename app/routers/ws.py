from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.database import AsyncSessionLocal
from app.core.realtime import manager
from app.services import queue_service, session_service

router = APIRouter()


@router.websocket("/ws/sessions/{code}")
async def session_queue_socket(websocket: WebSocket, code: str) -> None:
    """Live queue feed for a session — think the big screen behind the DJ booth.

    Read-only and unauthenticated: any device with the join code can watch the
    queue update in real time. Mutations still go through the authenticated REST
    endpoints, which broadcast here.
    """
    code = code.upper()

    # Validate the session exists before accepting, using a short-lived session.
    async with AsyncSessionLocal() as db:
        session = await session_service.get_by_code(db, code)
        if session is None:
            await websocket.close(code=4404, reason="Session not found")
            return
        initial_queue = await queue_service.build_queue(db, session=session)

    await manager.connect(code, websocket)
    try:
        await websocket.send_json(
            {"type": "queue_update", "session_code": code, "queue": initial_queue}
        )
        # Keep the socket open; we only care about detecting disconnect.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(code, websocket)
    except Exception:
        await manager.disconnect(code, websocket)
        raise
