from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.realtime.hub import WebSocketHub
from app.realtime.protocol import build_error_message
from app.repositories.matches import MatchRepository

router = APIRouter(tags=["realtime"])


def _parse_since(raw_since: str | None) -> int | None:
    if raw_since is None or raw_since == "":
        return 0
    try:
        value = int(raw_since)
    except ValueError:
        return None
    if value < 0:
        return None
    return value


@router.websocket("/ws")
async def match_websocket(websocket: WebSocket) -> None:
    """
    Mandatory native WebSocket endpoint:
        /ws?matchId=<id>&since=<seq>

    Public subscription; validates matchId and non-negative integer `since`,
    performs race-condition-safe MongoDB replay, and streams live ball events
    in ascending sequence order.
    """
    await websocket.accept()

    match_id = (websocket.query_params.get("matchId") or "").strip()
    if not match_id:
        await websocket.send_text(
            build_error_message(code="INVALID_MATCH_ID", message="matchId query parameter is required.")
        )
        await websocket.close(code=1008, reason="Invalid matchId")
        return

    since_seq = _parse_since(websocket.query_params.get("since"))
    if since_seq is None:
        await websocket.send_text(
            build_error_message(code="INVALID_SINCE", message="since must be a non-negative integer.")
        )
        await websocket.close(code=1008, reason="Invalid since parameter")
        return

    match_repo: MatchRepository | None = getattr(websocket.app.state, "match_repo", None)
    hub: WebSocketHub | None = getattr(websocket.app.state, "ws_hub", None)
    if match_repo is None or hub is None:
        await websocket.send_text(
            build_error_message(code="SERVICE_UNAVAILABLE", message="Realtime service unavailable.")
        )
        await websocket.close(code=1011, reason="Service unavailable")
        return

    match_doc = await match_repo.get_match(match_id)
    if match_doc is None:
        await websocket.send_text(
            build_error_message(code="MATCH_NOT_FOUND", message=f"Match '{match_id}' not found.")
        )
        await websocket.close(code=1008, reason="Match not found")
        return

    # 1. Register client in replaying mode BEFORE capturing the DB watermark.
    conn = await hub.register(match_id, websocket, since_seq)
    try:
        # 2. Replay missed deliveries from MongoDB and atomically flip to live.
        ok = await hub.replay_and_go_live(conn, match_repo)
        if not ok:
            return

        # 3. Keep connection open until client disconnects.
        while not conn.closed:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister(conn)
