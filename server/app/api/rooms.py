"""HTTP endpoints to create and look up rooms, and the per-room WebSocket."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.data.export import history_text
from app.engine.settings import RoomSettings
from app.rooms.room import Player, Room, RoomError, RoomManager, error_message

from . import messages as m

router = APIRouter()


class CreateRoom(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bots: Annotated[int, Field(ge=0, le=8)] = 2
    settings: m.SettingsChanges = m.SettingsChanges()


def get_rooms(request_or_ws: Request | WebSocket) -> RoomManager:
    return request_or_ws.app.state.rooms


@router.post("/rooms")
async def create_room(body: CreateRoom, request: Request) -> dict[str, Any]:
    try:
        settings = RoomSettings(**body.settings.model_dump(exclude_none=True))
        room = await get_rooms(request).create(settings, body.bots)
    except ValueError as e:
        raise HTTPException(400, detail={"code": "bad_settings", "message": str(e)}) from e
    except RoomError as e:
        raise HTTPException(400, detail={"code": e.code, "message": e.message}) from e
    # The host token is a secret: whoever joins with it gets the host controls.
    return {"room_id": room.id, "host_token": room.host_token}


@router.get("/rooms/{room_id}")
async def room_info(room_id: str, request: Request) -> dict[str, Any]:
    try:
        room = get_rooms(request).get(room_id)
    except RoomError as e:
        raise HTTPException(404, detail={"code": e.code, "message": e.message}) from e
    return {"room_id": room.id, "status": room.status, "seats_taken": len(room.seats),
            "max_seats": room.settings.max_seats}


@router.get("/rooms/{room_id}/hands")
async def export_hands(room_id: str, request: Request, format: Literal["json", "text"] = "json") -> Response:
    """This room's hand histories, public information only (shown cards, never mucked ones)."""
    try:
        room = get_rooms(request).get(room_id)
    except RoomError as e:
        raise HTTPException(404, detail={"code": e.code, "message": e.message}) from e
    name = f"tilt-{room.id}-hands"
    if format == "text":
        return PlainTextResponse(history_text(room.history), headers=_download(f"{name}.txt"))
    return JSONResponse([h.to_dict() for h in room.history], headers=_download(f"{name}.json"))


def _download(filename: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{filename}"'}


@router.websocket("/rooms/{room_id}/ws")
async def room_socket(websocket: WebSocket, room_id: str) -> None:
    await websocket.accept()
    try:
        room = get_rooms(websocket).get(room_id)
    except RoomError as e:
        await websocket.send_json(error_message(e.code, e.message))
        await websocket.close()
        return

    send = websocket.send_json
    player: Player | None = None
    try:
        while True:
            raw = await websocket.receive_json()
            try:
                msg = m.client_message.validate_python(raw)
            except ValidationError as e:
                await send(error_message("bad_message", _first_error(e)))
                continue
            if player is not None and player.send != send:
                await send(error_message("replaced", "You opened this table somewhere else."))
                break
            try:
                if isinstance(msg, m.Join):
                    if player is not None:
                        raise RoomError("already_joined", "you already joined")
                    player = await room.join(msg.name, send, msg.reconnect_token, msg.host_token)
                elif player is None:
                    raise RoomError("not_joined", "send join first")
                else:
                    await dispatch(room, player, msg)
            except RoomError as e:
                await send(error_message(e.code, e.message))
    except (WebSocketDisconnect, RuntimeError):
        pass
    except ValueError:  # not JSON
        await websocket.close(code=1003)
    finally:
        if player is not None:
            await room.leave(player, send)


async def dispatch(room: Room, player: Player, msg: Any) -> None:
    if isinstance(msg, m.HOST_ONLY):
        room.require_host(player)
    match msg:
        case m.Sit(seat=seat, buy_in=buy_in):
            await room.sit(player, seat, buy_in)
        case m.Stand():
            await room.stand(player)
        case m.ActionMessage(kind=kind, amount=amount):
            await room.handle_action(player, kind, amount)
        case m.Rebuy(amount=amount):
            await room.handle_rebuy(player, amount)
        case m.Show(cards=cards):
            await room.handle_show(player, tuple(cards))
        case m.Coach(on=on):
            room.set_coach(player, on)
        case m.Hint():
            await room.handle_hint(player)
        case m.RunTwiceVote(yes=yes):
            await room.handle_run_twice_vote(player, yes)
        case m.BombPot():
            await room.call_bomb_pot()
        case m.UpdateSettings(settings=changes):
            await room.update_settings(changes.model_dump(exclude_none=True))
        case m.AddBot(seat=seat, profile_id=profile):
            await room.add_bot(seat, profile)
        case m.RemoveBot(seat=seat):
            await room.remove_bot(seat)
        case m.Kick(seat=seat):
            await room.kick(player, seat)
        case m.SetStack(seat=seat, amount=amount):
            await room.set_stack(seat, amount)
        case m.Approve(player_id=pid):
            await room.approve(pid)
        case m.Deny(player_id=pid):
            await room.deny(pid)
        case m.Start():
            await room.start()
        case m.Pause():
            await room.pause()
        case m.Resume():
            await room.resume()


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    where = ".".join(str(p) for p in err["loc"])
    return f"{where}: {err['msg']}" if where else err["msg"]
