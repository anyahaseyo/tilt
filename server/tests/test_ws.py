"""The HTTP + WebSocket API end to end, through FastAPI's test client."""

import random

from fastapi.testclient import TestClient

from app.main import app
from app.rooms.room import RoomManager


def client_with_fast_bots(stack):
    client = stack.enter_context(TestClient(app))
    app.state.rooms = RoomManager(
        rng=random.Random(2), bot_think_range=(0.0, 0.0), pause_between_hands_s=0.0, bot_sims=30
    )
    return client


def test_create_room_join_and_play_hands():
    from contextlib import ExitStack

    with ExitStack() as stack:
        client = client_with_fast_bots(stack)
        room_id = client.post("/rooms", json={"bots": 3}).json()["room_id"]
        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "join", "name": "  Me  "})
            room = ws.receive_json()
            assert room["type"] == "room" and room["seats"][0]["name"] == "Me"
            hands = 0
            while hands < 5:
                msg = ws.receive_json()
                if msg["type"] == "hand_result":
                    hands += 1
                elif msg["type"] == "state" and msg["to_act"] == msg["my_seat"]:
                    kind = "call" if "call" in msg["legal_actions"] else "check"
                    ws.send_json({"type": "action", "kind": kind})


def test_bad_messages_get_errors():
    from contextlib import ExitStack

    with ExitStack() as stack:
        client = client_with_fast_bots(stack)
        room_id = client.post("/rooms", json={"bots": 1}).json()["room_id"]
        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "action", "kind": "call"})
            assert ws.receive_json()["code"] == "not_joined"
            ws.send_json({"type": "join", "name": ""})
            assert ws.receive_json()["code"] == "bad_message"
            ws.send_json({"type": "teleport"})
            assert ws.receive_json()["code"] == "bad_message"
            ws.send_json({"type": "join", "name": "Me", "is_host": True})
            assert ws.receive_json()["code"] == "bad_message"  # unknown fields refused
            ws.send_json({"type": "join", "name": "Me"})
            assert ws.receive_json()["type"] == "room"
            ws.send_json({"type": "join", "name": "Again"})
            msg = ws.receive_json()
            while msg["type"] != "error":
                msg = ws.receive_json()
            assert msg["code"] == "already_joined"


def test_unknown_room_and_bad_bot_count():
    from contextlib import ExitStack

    with ExitStack() as stack:
        client = client_with_fast_bots(stack)
        with client.websocket_connect("/rooms/nope/ws") as ws:
            assert ws.receive_json()["code"] == "no_room"
        assert client.post("/rooms", json={"bots": 9}).status_code == 422
