"""The room loop, driven directly on asyncio with instant bots."""

import asyncio
import json
import random
import re

import pytest

from app.engine.settings import RoomSettings
from app.engine.types import ActionKind
from app.rooms.room import RoomError, RoomManager
from app.rooms.seats import think_time

CARD = re.compile(r'"([2-9TJQKA][cdhs])"')


def fast_manager(**options) -> RoomManager:
    defaults = dict(bot_think_range=(0.0, 0.0), pause_between_hands_s=0.0, bot_sims=30)
    return RoomManager(rng=random.Random(1), new_id=lambda: "r1", **(defaults | options))


class Client:
    """Collects what the server sends, after a JSON round trip like a real socket."""

    def __init__(self) -> None:
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.seen: list[dict] = []

    async def send(self, message: dict) -> None:
        message = json.loads(json.dumps(message))
        self.seen.append(message)
        await self.inbox.put(message)

    async def next(self, type_: str | None = None) -> dict:
        while True:
            msg = await asyncio.wait_for(self.inbox.get(), timeout=5)
            if type_ is None or msg["type"] == type_:
                return msg


def visible_cards_ok(msg: dict) -> bool:
    """A message may only carry my own cards, the board and cards shown at showdown."""
    cards = set(CARD.findall(json.dumps(msg)))
    allowed = set(msg.get("board", []))
    allowed |= set(msg.get("my_hole_cards", []))
    for shown in (msg.get("shown_cards_at_showdown") or msg.get("shown_cards") or {}).values():
        allowed |= set(shown)
    return cards <= allowed


async def play_hands(room, client, seat, hands, choose=None) -> list[dict]:
    """Act as the human (calling or checking by default) until `hands` results arrive."""
    results = []
    while len(results) < hands:
        msg = await client.next()
        if msg["type"] == "hand_result":
            results.append(msg)
        elif msg["type"] == "state":
            if msg["street"] == "waiting" and msg["my_stack"] == 0:
                await room.handle_rebuy(seat, 2000)
            if msg["to_act"] == seat:
                kind = choose(msg) if choose else (
                    ActionKind.CALL if ActionKind.CALL in msg["legal_actions"] else ActionKind.CHECK
                )
                amount = msg["min_raise"] if kind in (ActionKind.BET, ActionKind.RAISE) else 0
                await room.handle_action(seat, kind, amount)
    return results


def test_human_plays_a_session_against_three_bots():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(), bots=3)
        client = Client()
        seat = await room.join("Me", client.send)
        assert seat == 0
        room_msg = await client.next("room")
        assert [s["name"] for s in room_msg["seats"]] == ["Me", "Ava", "Ben", "Cleo"]
        assert all(s["is_bot"] is None for s in room_msg["seats"])  # bots not revealed

        rng = random.Random(3)

        def mixed(msg):  # sometimes raise, sometimes fold, mostly call/check
            legal = msg["legal_actions"]
            roll = rng.random()
            if roll < 0.15 and "raise" in legal:
                return ActionKind.RAISE
            if roll < 0.15 and "bet" in legal:
                return ActionKind.BET
            if roll < 0.3 and "fold" in legal:
                return ActionKind.FOLD
            return ActionKind.CALL if "call" in legal else ActionKind.CHECK

        results = await play_hands(room, client, seat, hands=40, choose=mixed)
        assert [r["hand_id"] for r in results] == list(range(1, 41))
        for r in results:
            assert sum(r["net"].values()) == 0
            assert sum(p["amount"] for p in r["pots"]) == sum(r["won"].values())
        assert all(visible_cards_ok(m) for m in client.seen)
        assert any(m["type"] == "state" and m["street"] == "river" for m in client.seen)
        await manager.close_all()

    asyncio.run(scenario())


def test_actions_are_checked():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(), bots=1)
        client = Client()
        seat = await room.join("Me", client.send)
        state = await client.next("state")
        while state["to_act"] != seat:
            if state["to_act"] is not None:
                with pytest.raises(RoomError) as e:
                    await room.handle_action(seat, ActionKind.CALL, 0)
                assert e.value.code == "not_your_turn"
            state = await client.next("state")
        # An illegal action gets an error and the seat is asked again.
        await room.handle_action(seat, ActionKind.BET, 999_999)
        error = await client.next("error")
        assert error["code"] == "illegal_action"
        assert room.game.to_act == seat
        await room.handle_action(seat, ActionKind.FOLD, 0)
        await client.next("hand_result")
        await manager.close_all()

    asyncio.run(scenario())


def test_disconnect_folds_and_frees_the_seat():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(), bots=2)
        client = Client()
        seat = await room.join("Me", client.send)
        state = await client.next("state")
        while state["to_act"] != seat:
            state = await client.next("state")
        await room.leave(seat)
        for _ in range(100):  # let the hand finish without us
            await asyncio.sleep(0)
            if not room.game.hand_in_progress:
                break
        await asyncio.sleep(0.01)
        assert not room.game.hand_in_progress
        assert seat not in room.game.seats and seat not in room.seats
        hands = room.game.hand_count
        await asyncio.sleep(0.05)
        assert room.game.hand_count == hands  # bots don't play on alone
        await manager.close_all()

    asyncio.run(scenario())


def test_bots_wait_for_a_human():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(), bots=3)
        await asyncio.sleep(0.05)
        assert room.game.hand_count == 0
        await manager.close_all()

    asyncio.run(scenario())


def test_rebuy_rules():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(allow_rebuy=False), bots=1)
        with pytest.raises(RoomError):
            await room.handle_rebuy(1, 100)
        room = manager.create(RoomSettings(), bots=1)
        with pytest.raises(RoomError):
            await room.handle_rebuy(1, 2001)  # more than a starting stack
        await room.handle_rebuy(1, 500)
        assert room.game.seats[1].stack == 2500
        await manager.close_all()

    asyncio.run(scenario())


def test_room_full():
    async def scenario():
        manager = fast_manager()
        room = manager.create(RoomSettings(max_seats=2), bots=1)
        await room.join("A", Client().send)
        with pytest.raises(RoomError) as e:
            await room.join("B", Client().send)
        assert e.value.code == "room_full"
        await manager.close_all()

    asyncio.run(scenario())


def test_think_time():
    rng = random.Random(0)
    times = [think_time(rng) for _ in range(2000)]
    assert min(times) >= 0.5 and max(times) < 5.5
    assert 2.3 < sum(times) / len(times) < 2.7
    assert think_time(rng, (0.0, 0.0)) == 0.0
