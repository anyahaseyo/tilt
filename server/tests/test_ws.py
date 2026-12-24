"""The HTTP + WebSocket API end to end, through FastAPI's test client."""

import random
from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.main import app
from app.rooms.room import RoomManager


@contextmanager
def fast_client():
    with TestClient(app) as client:
        app.state.rooms = RoomManager(
            rng=random.Random(2), bot_think_range=(0.0, 0.0), pause_scale=0.0,
            bot_sims=30, clock_scale=0.05, store=app.state.store,
        )
        yield client


def receive_until(ws, type_: str, where=lambda m: True) -> dict:
    while True:
        msg = ws.receive_json()
        if msg["type"] == type_ and where(msg):
            return msg


def play(ws, hands: int) -> None:
    done = 0
    while done < hands:
        msg = ws.receive_json()
        if msg["type"] == "hand_result":
            done += 1
        elif msg["type"] == "state":
            if msg["street"] in ("complete", "waiting") and msg["my_seat"] is not None and msg["my_stack"] == 0:
                ws.send_json({"type": "rebuy", "amount": 2000})  # calling everything busts sometimes
            if msg["to_act"] is not None and msg["to_act"] == msg["my_seat"]:
                kind = "call" if "call" in msg["legal_actions"] else "check"
                ws.send_json({"type": "action", "kind": kind})


def test_host_creates_sits_starts_and_plays():
    with fast_client() as client:
        created = client.post("/rooms", json={"bots": 2}).json()
        room_id, host_token = created["room_id"], created["host_token"]
        info = client.get(f"/rooms/{room_id}").json()
        assert info == {"room_id": room_id, "status": "waiting", "seats_taken": 2, "max_seats": 9}

        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "join", "name": "  Host  ", "host_token": host_token})
            welcome = ws.receive_json()
            assert welcome["type"] == "welcome" and welcome["is_host"] and welcome["reconnect_token"]
            room = ws.receive_json()
            assert room["host_id"] == welcome["player_id"] and room["status"] == "waiting"
            ws.send_json({"type": "sit", "seat": 0})
            receive_until(ws, "room", lambda m: any(s["name"] == "Host" for s in m["seats"]))
            ws.send_json({"type": "start"})
            receive_until(ws, "room", lambda m: m["status"] == "running")
            play(ws, 3)
            token = welcome["reconnect_token"]

        # Reconnect with the token: same player, same seat, still host.
        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "join", "name": "whoever", "reconnect_token": token})
            again = ws.receive_json()
            assert again["player_id"] == welcome["player_id"] and again["is_host"]
            state = receive_until(ws, "state")
            assert state["my_seat"] == 0
            play(ws, 2)


def test_guests_cannot_use_host_controls():
    with fast_client() as client:
        room_id = client.post("/rooms", json={"bots": 1}).json()["room_id"]
        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "join", "name": "Guest", "host_token": "wrong"})
            assert ws.receive_json()["is_host"] is False
            for msg in (
                {"type": "start"},
                {"type": "kick", "seat": 1},
                {"type": "add_bot", "seat": 4},
                {"type": "set_stack", "seat": 1, "amount": 1},
                {"type": "update_settings", "settings": {"big_blind": 100}},
                {"type": "pause"},
                {"type": "bomb_pot"},
            ):
                ws.send_json(msg)
                assert receive_until(ws, "error")["code"] == "not_host"


def test_host_controls_over_the_socket():
    with fast_client() as client:
        created = client.post("/rooms", json={"bots": 1}).json()
        with client.websocket_connect(f"/rooms/{created['room_id']}/ws") as ws:
            ws.send_json({"type": "join", "name": "Host", "host_token": created["host_token"]})
            ws.send_json({"type": "add_bot", "seat": 5, "profile_id": "maniac"})
            receive_until(ws, "room", lambda m: any(s["seat"] == 5 for s in m["seats"]))
            ws.send_json({"type": "update_settings", "settings": {"small_blind": 25, "big_blind": 50}})
            receive_until(ws, "room", lambda m: m["settings"]["big_blind"] == 50)
            ws.send_json({"type": "update_settings", "settings": {"bomb_pot_bb": 5, "bomb_pot_double_board": True,
                                                                   "bomb_pot_variant": "PLO5", "seven_deuce": True,
                                                                   "nit_game": True, "straddle": True, "run_it_twice": True,
                                                                   "firetruck": True, "firetruck_bb": 3}})
            receive_until(ws, "room", lambda m: m["settings"]["bomb_pot_variant"] == "PLO5" and m["settings"]["nit_game"])
            ws.send_json({"type": "bomb_pot"})
            receive_until(ws, "room", lambda m: m["bomb_next"])
            ws.send_json({"type": "run_twice_vote", "yes": True})  # nobody asked
            assert receive_until(ws, "error")["code"] == "no_vote"
            ws.send_json({"type": "update_settings", "settings": {"bomb_pot_bb": 6}})  # over 5 BB
            assert receive_until(ws, "error")["code"] == "bad_message"
            ws.send_json({"type": "update_settings", "settings": {"big_blind": 5}})
            assert receive_until(ws, "error")["code"] == "bad_settings"
            ws.send_json({"type": "update_settings", "settings": {"big_blind": 50, "rake": 5}})
            assert receive_until(ws, "error")["code"] == "bad_message"  # unknown setting
            ws.send_json({"type": "remove_bot", "seat": 5})
            receive_until(ws, "room", lambda m: all(s["seat"] != 5 for s in m["seats"]))


def test_bad_messages_get_errors():
    with fast_client() as client:
        room_id = client.post("/rooms", json={"bots": 1}).json()["room_id"]
        with client.websocket_connect(f"/rooms/{room_id}/ws") as ws:
            ws.send_json({"type": "sit", "seat": 0})
            assert ws.receive_json()["code"] == "not_joined"
            ws.send_json({"type": "join", "name": ""})
            assert ws.receive_json()["code"] == "bad_message"
            ws.send_json({"type": "teleport"})
            assert ws.receive_json()["code"] == "bad_message"
            ws.send_json({"type": "join", "name": "Me", "is_host": True})
            assert ws.receive_json()["code"] == "bad_message"  # unknown fields refused
            ws.send_json({"type": "join", "name": "Me"})
            assert ws.receive_json()["type"] == "welcome"
            ws.send_json({"type": "join", "name": "Again"})
            assert receive_until(ws, "error")["code"] == "already_joined"
            ws.send_json({"type": "sit", "seat": 1})
            assert receive_until(ws, "error")["code"] == "seat_taken"


def test_unknown_room_and_bad_bot_count():
    with fast_client() as client:
        with client.websocket_connect("/rooms/nope/ws") as ws:
            assert ws.receive_json()["code"] == "no_room"
        assert client.get("/rooms/nope").status_code == 404
        assert client.post("/rooms", json={"bots": 9}).status_code == 422


def test_create_with_settings():
    with fast_client() as client:
        body = {
            "bots": 3,
            "settings": {
                "variant": "PLO", "small_blind": 25, "big_blind": 50, "starting_stack": 5000,
                "min_buy_in": 2500, "max_buy_in": 10000, "rabbit_hunting": True,
            },
        }
        created = client.post("/rooms", json=body).json()
        room = app.state.rooms.get(created["room_id"])
        assert room.settings.variant == "PLO" and room.settings.buy_in_range() == (2500, 10000)
        assert room.settings.rabbit_hunting and room.settings.big_blind == 50

        bad = client.post("/rooms", json={"settings": {"small_blind": 50, "big_blind": 25}})
        assert bad.status_code == 400 and bad.json()["detail"]["code"] == "bad_settings"
        assert client.post("/rooms", json={"settings": {"variant": "Stud"}}).status_code == 400
        assert client.post("/rooms", json={"settings": {"rake": 1}}).status_code == 422


def test_hands_are_stored_and_become_a_bot_profile():
    with fast_client() as client:
        created = client.post("/rooms", json={"bots": 2}).json()
        with client.websocket_connect(f"/rooms/{created['room_id']}/ws") as ws:
            ws.send_json({"type": "join", "name": "Kai", "host_token": created["host_token"]})
            ws.send_json({"type": "sit", "seat": 0})
            ws.send_json({"type": "start"})
            play(ws, 25)
        players = {p["name"]: p["hands"] for p in client.get("/players").json()}
        assert players["Kai"] >= 25

        too_few = client.post("/profiles", json={"player": "Nobody"})
        assert too_few.status_code == 400 and too_few.json()["detail"]["code"] == "too_few_hands"
        profile = client.post("/profiles", json={"player": "Kai"}).json()
        assert profile["name"] == "like Kai" and profile["based_on"] == "Kai" and profile["hands"] >= 25
        # Kai calls everything, so the profile is loose and passive.
        assert profile["style"]["vpip_pct"] > 40 and profile["style"]["pfr_pct"] < 15
        assert [p["id"] for p in client.get("/profiles").json()] == [profile["id"]]

        # A host can seat a bot built from that profile.
        created = client.post("/rooms", json={"bots": 0}).json()
        with client.websocket_connect(f"/rooms/{created['room_id']}/ws") as ws:
            ws.send_json({"type": "join", "name": "Host", "host_token": created["host_token"]})
            ws.send_json({"type": "add_bot", "seat": 3, "profile_id": f"profile:{profile['id']}"})
            receive_until(ws, "room", lambda m: any(s["seat"] == 3 for s in m["seats"]))
            ws.send_json({"type": "add_bot", "seat": 4, "profile_id": "profile:999"})
            assert receive_until(ws, "error")["code"] == "bad_profile"
        room = app.state.rooms.get(created["room_id"])
        assert room.seats[3].personality.name == "like Kai"

        assert client.delete(f"/profiles/{profile['id']}").json() == {"deleted": True}
        assert client.delete(f"/profiles/{profile['id']}").status_code == 404
