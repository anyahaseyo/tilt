"""HTTP endpoint to create a room, and the per-room WebSocket."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from app.engine.settings import RoomSettings
from app.rooms.room import RoomError, RoomManager, error_message

from .messages import ActionMessage, Join, Rebuy, client_message

router = APIRouter()


class CreateRoom(BaseModel):
    bots: Annotated[int, Field(ge=0, le=8)] = 3


def get_rooms(request_or_ws: Request | WebSocket) -> RoomManager:
    return request_or_ws.app.state.rooms


@router.post("/rooms")
async def create_room(body: CreateRoom, request: Request) -> dict[str, Any]:
    try:
        room = get_rooms(request).create(RoomSettings(), body.bots)
    except RoomError as e:
        raise HTTPException(400, detail={"code": e.code, "message": e.message}) from e
    return {"room_id": room.id}


@router.websocket("/rooms/{room_id}/ws")
async def room_socket(websocket: WebSocket, room_id: str) -> None:
    await websocket.accept()
    try:
        room = get_rooms(websocket).get(room_id)
    except RoomError as e:
        await websocket.send_json(error_message(e.code, e.message))
        await websocket.close()
        return

    seat: int | None = None
    try:
        while True:
            raw = await websocket.receive_json()
            try:
                msg = client_message.validate_python(raw)
            except ValidationError as e:
                await websocket.send_json(error_message("bad_message", _first_error(e)))
                continue
            try:
                if isinstance(msg, Join):
                    if seat is not None:
                        raise RoomError("already_joined", "you already have a seat")
                    seat = await room.join(msg.name, websocket.send_json)
                elif seat is None:
                    raise RoomError("not_joined", "send join first")
                elif isinstance(msg, ActionMessage):
                    await room.handle_action(seat, msg.kind, msg.amount)
                elif isinstance(msg, Rebuy):
                    await room.handle_rebuy(seat, msg.amount)
            except RoomError as e:
                await websocket.send_json(error_message(e.code, e.message))
    except (WebSocketDisconnect, RuntimeError):
        pass
    except ValueError:  # not JSON
        await websocket.close(code=1003)
    finally:
        if seat is not None:
            await room.leave(seat)


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    where = ".".join(str(p) for p in err["loc"])
    return f"{where}: {err['msg']}" if where else err["msg"]
