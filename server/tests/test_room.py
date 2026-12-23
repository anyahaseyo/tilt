"""The room loop, driven directly on asyncio with instant bots and a fast clock.

clock_scale=0.01 turns the default 30 s action clock into 0.3 s and the 60 s bank into 0.6 s.
"""

import asyncio
import json
import random
import re

import pytest

from app.engine.settings import RoomSettings
from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind
from app.rooms.room import RoomError, RoomManager
from app.rooms.seats import BotSeat, think_time

CARD = re.compile(r'"([2-9TJQKA][cdhs])"')


def fast_manager(**options) -> RoomManager:
    defaults = dict(bot_think_range=(0.0, 0.0), pause_scale=0.0, bot_sims=30, clock_scale=0.01)
    return RoomManager(rng=random.Random(1), new_id=lambda: "r1", **(defaults | options))


class Reader:
    """A cursor over everything a client has received, so several tasks can each read it all."""

    def __init__(self, client: "Client") -> None:
        self.client = client
        self.pos = len(client.seen)

    async def next(self, type_: str | None = None, where=lambda m: True, timeout: float = 5) -> dict:
        async def find() -> dict:
            cond = self.client.changed
            while True:
                async with cond:
                    await cond.wait_for(lambda: self.pos < len(self.client.seen))
                msg = self.client.seen[self.pos]
                self.pos += 1
                if (type_ is None or msg["type"] == type_) and where(msg):
                    return msg

        return await asyncio.wait_for(find(), timeout)


class Client:
    """Collects what the server sends, after a JSON round trip like a real socket."""

    def __init__(self) -> None:
        self.seen: list[dict] = []
        self.changed = asyncio.Condition()
        self._reader = Reader(self)

    async def send(self, message: dict) -> None:
        async with self.changed:
            self.seen.append(json.loads(json.dumps(message)))
            self.changed.notify_all()

    async def next(self, type_: str | None = None, where=lambda m: True, timeout: float = 5) -> dict:
        return await self._reader.next(type_, where, timeout)

    def reader(self) -> Reader:
        return Reader(self)

    def latest(self, type_: str) -> dict:
        return next(m for m in reversed(self.seen) if m["type"] == type_)


async def host_room(bots: int = 2, **settings):
    manager = fast_manager()
    room = await manager.create(RoomSettings(**settings), bots)
    client = Client()
    host = await room.join("Host", client.send, host_token=room.host_token)
    await room.sit(host, 0)
    return manager, room, host, client


async def guest(room, name: str, seat: int | None = None):
    client = Client()
    player = await room.join(name, client.send)
    if seat is not None:
        await room.sit(player, seat)
    return player, client


def visible_cards_ok(msg: dict) -> bool:
    """A message may only carry my own cards, the board and cards shown at showdown."""
    cards = set(CARD.findall(json.dumps(msg)))
    allowed = set(msg.get("board", [])) | set(msg.get("rabbit_cards", []))
    allowed |= set(msg.get("my_hole_cards", []))
    for shown in (msg.get("shown_cards_at_showdown") or msg.get("shown_cards") or {}).values():
        allowed |= set(shown)
    for shown in (msg.get("shown_by_choice") or {}).values():
        allowed |= set(shown)
    for d in msg.get("decisions", []) if msg["type"] == "coach" else []:
        allowed |= set(d["board"])  # coach notes repeat the board each decision saw
    return cards <= allowed


def call_or_check(msg) -> ActionKind:
    return ActionKind.CALL if ActionKind.CALL in msg["legal_actions"] else ActionKind.CHECK


async def autoplay(room, player, client, hands: int, choose=call_or_check) -> list[dict]:
    """Play as `player` until `hands` results arrive. Rebuys when broke."""
    results = []
    inbox = client.reader()
    while len(results) < hands:
        msg = await inbox.next()
        if msg["type"] == "hand_result":
            results.append(msg)
        elif msg["type"] == "state":
            seat = player.seat
            # Check the live stack: a queued state message can predate an earlier rebuy.
            if seat is not None and room.game.seats[seat].stack + room._queued.rebuys.get(seat, 0) == 0:
                await room.handle_rebuy(player, 2000)
            if msg["to_act"] is not None and msg["to_act"] == player.seat:
                kind = choose(msg)
                amount = msg["min_raise"] if kind in (ActionKind.BET, ActionKind.RAISE) else 0
                await room.handle_action(player, kind, amount)
    return results


async def wait_for_turn(room, seat: int, timeout: float = 5) -> None:
    """Wait (on live room state, not old messages) until `seat` is on the clock."""
    async def poll():
        while not (room._turn and room._turn.seat == seat):
            await asyncio.sleep(0.005)

    await asyncio.wait_for(poll(), timeout)


def run(coro):
    asyncio.run(asyncio.wait_for(coro, timeout=60))


# ---- a multi-player session ----


def test_three_players_and_two_bots_play_a_session():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=2)
        ana, ana_client = await guest(room, "Ana", 3)
        raj, raj_client = await guest(room, "Raj", 4)
        assert host.is_host and not ana.is_host
        assert room.game.hand_count == 0  # nothing is dealt until the host starts
        await room.start()

        rng = random.Random(3)

        def mixed(msg):
            legal, roll = msg["legal_actions"], rng.random()
            if roll < 0.15 and "raise" in legal:
                return ActionKind.RAISE
            if roll < 0.15 and "bet" in legal:
                return ActionKind.BET
            if roll < 0.3 and "fold" in legal:
                return ActionKind.FOLD
            return call_or_check(msg)

        results = await asyncio.gather(
            autoplay(room, host, host_client, 25, mixed),
            autoplay(room, ana, ana_client, 25, mixed),
            autoplay(room, raj, raj_client, 25, mixed),
        )
        assert results[0] == results[1] == results[2]  # everyone sees the same results
        assert [r["hand_id"] for r in results[0]] == list(range(1, 26))
        for r in results[0]:
            assert sum(r["net"].values()) == 0
        for client in (host_client, ana_client, raj_client):
            assert all(visible_cards_ok(m) for m in client.seen)
        room_msg = host_client.latest("room")
        assert [s["name"] for s in room_msg["seats"]] == ["Host", "Ava", "Ben", "Ana", "Raj"]
        assert all(s["is_bot"] is None for s in room_msg["seats"])  # bots not revealed
        await manager.close_all()

    run(scenario())


def test_spectators_get_state_without_cards():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=1)
        watcher, watcher_client = await guest(room, "Watcher")
        await room.start()
        await autoplay(room, host, host_client, 3)
        states = [m for m in watcher_client.seen if m["type"] == "state"]
        assert states and all(m["my_seat"] is None and m["my_hole_cards"] == [] for m in states)
        assert all(visible_cards_ok(m) for m in watcher_client.seen)
        await manager.close_all()

    run(scenario())


# ---- reconnecting ----


def test_refresh_mid_hand_reconnects_to_the_same_seat():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        welcome = client.latest("welcome")
        await room.start()
        state = await client.next("state", lambda m: m["to_act"] == 0)
        cards = state["my_hole_cards"]

        await room.leave(host, client.send)  # the page reloads
        fresh = Client()
        again = await room.join("Host", fresh.send, reconnect_token=welcome["reconnect_token"])
        assert again is host and again.seat == 0
        new_welcome = await fresh.next("welcome")
        assert new_welcome["player_id"] == welcome["player_id"] and new_welcome["is_host"] is True
        state = await fresh.next("state")
        assert state["my_seat"] == 0 and state["my_hole_cards"] == cards
        assert state["to_act"] == 0 and state["clock"]["seat"] == 0  # still my turn
        await room.handle_action(again, call_or_check(state), 0)
        await fresh.next("hand_result")
        await manager.close_all()

    run(scenario())


def test_second_tab_replaces_the_first():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        token = client.latest("welcome")["reconnect_token"]
        second = Client()
        await room.join("Host", second.send, reconnect_token=token)
        assert (await client.next("error"))["code"] == "replaced"
        await room.leave(host, client.send)  # the old socket closing changes nothing
        assert host.connected and host.send == second.send
        await manager.close_all()

    run(scenario())


def test_bad_reconnect_token_makes_a_new_player():
    async def scenario():
        manager, room, host, _ = await host_room(bots=1)
        other = await room.join("Mallory", Client().send, reconnect_token="not-a-real-token")
        assert other is not host and other.seat is None
        await manager.close_all()

    run(scenario())


# ---- the action clock ----


def test_clock_uses_the_time_bank_then_checks_or_folds():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        await room.start()
        state = await client.next("state", lambda m: m["to_act"] == 0)
        assert state["clock"] == {"seat": 0, "action_left_s": pytest.approx(30, abs=1), "bank_left_s": 60}
        # Do nothing: 30 s of action time, then the 60 s bank, then an automatic check/fold.
        last = await client.next("state", lambda m: m["to_act"] != 0, timeout=3)
        my_action = [a for a in last["action_log_this_hand"] if a["seat"] == 0][-1]
        assert my_action["kind"] in ("check", "fold")
        assert host.time_bank_s == pytest.approx(0, abs=2)

        # With the bank spent, the next timeout comes after the action time alone.
        state = await client.next("state", lambda m: m["to_act"] == 0, timeout=5)
        assert state["clock"]["bank_left_s"] == pytest.approx(0, abs=2)
        loop = asyncio.get_running_loop()
        start = loop.time()
        await client.next("state", lambda m: m["to_act"] != 0, timeout=3)
        assert loop.time() - start < 0.55  # well under action time + a full bank (0.9 s)
        await manager.close_all()

    run(scenario())


def test_away_player_skips_the_bank_and_sits_out_until_back():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=1)
        ana, ana_client = await guest(room, "Ana", 3)
        token = ana_client.latest("welcome")["reconnect_token"]
        await room.start()
        host_task = asyncio.create_task(autoplay(room, host, host_client, 1000))

        await wait_for_turn(room, 3)
        watch = host_client.reader()
        await room.leave(ana, ana_client.send)
        assert host_client.latest("room")["seats"][-1] == {"seat": 3, "name": "Ana", "is_bot": None, "away": True}
        await watch.next("hand_result", timeout=5)
        assert ana.time_bank_s == 60  # timed out without touching the bank

        # Next hand Ana is not dealt in, but keeps her seat and chips.
        state = await watch.next("state", lambda m: m["street"] == "preflop")
        assert {p["seat"]: p["status"] for p in state["players"]}[3] == "out"
        assert room.seats[3].player is ana

        back = Client()
        await room.join("Ana", back.send, reconnect_token=token)
        await back.next("state", lambda m: m["street"] == "preflop" and m["my_hole_cards"], timeout=5)
        host_task.cancel()
        await manager.close_all()

    run(scenario())


# ---- seating ----


def test_stand_mid_hand_folds_and_frees_the_seat_after():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=1)
        ana, ana_client = await guest(room, "Ana", 3)
        await room.start()
        host_task = asyncio.create_task(autoplay(room, host, host_client, 1000))
        await wait_for_turn(room, 3)
        watch = ana_client.reader()
        await room.stand(ana)
        result = await watch.next("hand_result")
        assert result["net"]["3"] <= 0
        await watch.next("room", lambda m: all(s["seat"] != 3 for s in m["seats"]))
        assert ana.seat is None and 3 not in room.game.seats
        host_task.cancel()
        await manager.close_all()

    run(scenario())


def test_seat_rules():
    async def scenario():
        manager, room, host, _ = await host_room(bots=1)
        ana, _ = await guest(room, "Ana")
        with pytest.raises(RoomError) as e:
            await room.sit(ana, 1)
        assert e.value.code == "seat_taken"
        with pytest.raises(RoomError) as e:
            await room.sit(ana, 9)
        assert e.value.code == "bad_seat"
        with pytest.raises(RoomError) as e:
            await room.sit(host, 5)
        assert e.value.code == "already_seated"
        with pytest.raises(RoomError):
            await room.stand(ana)  # not seated
        await manager.close_all()

    run(scenario())


def test_seat_approval():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=1, seat_approval=True)
        ana, ana_client = await guest(room, "Ana")
        await room.sit(ana, 4)
        assert ana.seat is None
        room_msg = await host_client.next("room", lambda m: m["pending"])
        assert room_msg["pending"] == [{"player_id": ana.id, "name": "Ana", "seat": 4, "buy_in": 2000}]
        await room.approve(ana.id)
        assert ana.seat == 4 and not room.pending

        bo, _ = await guest(room, "Bo")
        await room.sit(bo, 5)
        await room.deny(bo.id)
        assert bo.seat is None and not room.pending
        with pytest.raises(RoomError):
            await room.approve(bo.id)
        await manager.close_all()

    run(scenario())


# ---- host controls ----


def test_start_pause_resume():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        await asyncio.sleep(0.05)
        assert room.game.hand_count == 0
        with pytest.raises(RoomError):
            await room.resume()
        await room.start()
        with pytest.raises(RoomError):
            await room.start()
        task = asyncio.create_task(autoplay(room, host, client, 1000))
        await client.next("hand_result")
        await room.pause()
        while room.game.hand_in_progress:  # at most the hand in progress finishes
            await asyncio.sleep(0.01)
        count = room.game.hand_count
        await asyncio.sleep(0.1)
        assert room.game.hand_count == count and client.latest("room")["status"] == "paused"
        watch = client.reader()
        await room.resume()
        await watch.next("state", lambda m: m["hand_id"] == count + 1)
        task.cancel()
        await manager.close_all()

    run(scenario())


def test_update_settings():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        await room.update_settings({"small_blind": 50, "big_blind": 100, "reveal_bots": True})
        msg = client.latest("room")
        assert msg["settings"]["big_blind"] == 100
        assert [s["is_bot"] for s in msg["seats"]] == [False, True]
        with pytest.raises(RoomError):
            await room.update_settings({"big_blind": 10})  # below the small blind
        with pytest.raises(RoomError):
            await room.update_settings({"max_seats": 1})
        await room.add_bot(5)
        with pytest.raises(RoomError):
            await room.update_settings({"max_seats": 4})  # seat 5 is taken
        assert room.settings.big_blind == 100 and room.settings.max_seats == 9
        await room.start()
        state = await client.next("state", lambda m: m["street"] == "preflop")
        assert state["big_blind"] == 100
        await manager.close_all()

    run(scenario())


def test_bots_kick_and_set_stack():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        await room.add_bot(2, "nit")
        assert room.seats[2].personality.name == "nit"
        with pytest.raises(RoomError):
            await room.add_bot(2)
        with pytest.raises(RoomError):
            await room.add_bot(3, "shark")
        await room.remove_bot(2)
        assert 2 not in room.seats
        with pytest.raises(RoomError):
            await room.remove_bot(0)  # a human, not a bot

        await room.set_stack(1, 5000)
        assert room.game.seats[1].stack == 5000

        ana, ana_client = await guest(room, "Ana", 3)
        with pytest.raises(RoomError):
            await room.kick(host, 0)  # can't kick yourself
        await room.kick(host, 3)
        assert (await ana_client.next("error"))["code"] == "kicked"
        assert ana.seat is None and 3 not in room.seats
        await manager.close_all()

    run(scenario())


def test_host_changes_during_a_hand_wait_for_it_to_end():
    async def scenario():
        manager, room, host, host_client = await host_room(bots=1)
        ana, ana_client = await guest(room, "Ana", 3)
        await room.start()
        host_task = asyncio.create_task(autoplay(room, host, host_client, 1000))
        await wait_for_turn(room, 3)
        watch = host_client.reader()
        hand_id = room.game.hand_count
        await room.set_stack(1, 7777)  # the bot is in this hand
        assert room.game.seats[1].stack != 7777
        await room.kick(host, 3)  # Ana is folded at once
        result = await watch.next("hand_result")
        assert result["hand_id"] == hand_id
        state = await watch.next("state", lambda m: m["hand_id"] == hand_id + 1)
        bot = next(p for p in state["players"] if p["seat"] == 1)
        assert bot["stack"] + bot["bet_this_street"] == 7777  # blinds already posted
        assert 3 not in {p["seat"] for p in state["players"]}
        host_task.cancel()
        await manager.close_all()

    run(scenario())


def test_bots_wait_for_a_human():
    async def scenario():
        manager = fast_manager()
        room = await manager.create(RoomSettings(), bots=3)
        await room.start()
        await asyncio.sleep(0.05)
        assert room.game.hand_count == 0
        await manager.close_all()

    run(scenario())


def test_actions_are_checked():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        await room.start()
        state = await client.next("state")
        while state["to_act"] != 0:
            if state["to_act"] is not None:
                with pytest.raises(RoomError) as e:
                    await room.handle_action(host, ActionKind.CALL, 0)
                assert e.value.code == "not_your_turn"
            state = await client.next("state")
        with pytest.raises(RoomError) as e:
            await room.handle_action(host, ActionKind.RAISE, 999_999)
        assert e.value.code == "illegal_action"
        with pytest.raises(RoomError):
            await room.handle_action(host, ActionKind.CHECK if "call" in state["legal_actions"] else ActionKind.FOLD, 0)
        await room.handle_action(host, call_or_check(state), 0)
        await manager.close_all()

    run(scenario())


def test_rebuy_rules():
    async def scenario():
        manager, room, host, _ = await host_room(bots=1, max_buy_in=3000)
        with pytest.raises(RoomError):
            await room.handle_rebuy(host, 1001)  # would go past the max buy-in
        await room.handle_rebuy(host, 500)
        assert room.game.seats[0].stack == 2500
        watcher, _ = await guest(room, "Watcher")
        with pytest.raises(RoomError):
            await room.handle_rebuy(watcher, 100)  # no seat
        await room.update_settings({"allow_rebuy": False})
        with pytest.raises(RoomError):
            await room.handle_rebuy(host, 100)
        await manager.close_all()

    run(scenario())


def test_buy_in_range_on_sit():
    async def scenario():
        manager, room, host, _ = await host_room(bots=1, min_buy_in=1000, max_buy_in=4000)
        ana, _ = await guest(room, "Ana")
        for bad in (999, 4001):
            with pytest.raises(RoomError):
                await room.sit(ana, 3, bad)
        await room.sit(ana, 3, 4000)
        assert room.game.seats[3].stack == 4000
        with pytest.raises(RoomError):
            await room.handle_rebuy(ana, 1)  # already at the max
        await manager.close_all()

    run(scenario())


def test_think_time():
    rng = random.Random(0)
    times = [think_time(rng) for _ in range(2000)]
    assert min(times) >= 0.5 and max(times) < 5.5
    assert 2.3 < sum(times) / len(times) < 2.7
    assert think_time(rng, (0.0, 0.0)) == 0.0


def test_insights_come_after_the_hand_and_only_when_allowed():
    async def scenario():
        manager, room, host, client = await host_room(bots=2, show_bot_thinking=True)
        await room.start()
        watch = client.reader()
        await autoplay(room, host, client, 3)
        for _ in range(3):
            await watch.next("insights")
        seen = [m["type"] for m in client.seen]
        insights = [m for m in client.seen if m["type"] == "insights"]
        assert len(insights) >= 3
        for msg in insights:
            # Released right after that hand's result, never before.
            i = client.seen.index(msg)
            assert seen[i - 1] == "hand_result" and client.seen[i - 1]["hand_id"] == msg["hand_id"]
            assert visible_cards_ok(msg)  # no hole cards in insights
        last = insights[-1]
        assert last["stats"]["Host"]["hands"] >= 3
        assert set(last["bots"]) == {s.name for s in room.seats.values() if s.name != "Host"}
        bot_decisions = [d for m in insights for d in m["decisions"]]
        assert bot_decisions and all(d["reason"] and d["name"] != "Host" for d in bot_decisions)

        await room.update_settings({"show_bot_thinking": False})
        watch = client.reader()
        await autoplay(room, host, client, 2)
        msg = await watch.next("insights")
        assert msg["decisions"] == [] and msg["bots"] == {} and msg["stats"]
        await manager.close_all()

    run(scenario())


def test_coach_notes_go_only_to_the_player_who_asked():
    async def scenario():
        manager, room, host, client = await host_room(bots=2)
        ana, ana_client = await guest(room, "Ana", 3)
        room.set_coach(host, True)
        await room.start()
        await asyncio.gather(autoplay(room, host, client, 3), autoplay(room, ana, ana_client, 3))
        notes = [m for m in client.seen if m["type"] == "coach"]
        assert notes and all(n["decisions"] for n in notes)
        for d in notes[0]["decisions"]:
            assert d["you"]["kind"] in ("call", "check", "fold")
            assert d["coach"]["top"] in ("fold", "check", "call", "bet/raise") and isinstance(d["agrees"], bool)
        assert not any(m["type"] == "coach" for m in ana_client.seen)
        assert all(visible_cards_ok(m) for m in client.seen + ana_client.seen)
        await manager.close_all()

    asyncio.run(scenario())


def test_showing_cards_between_hands():
    async def scenario():
        manager = fast_manager(pause_scale=1.0)
        room = await manager.create(RoomSettings(), 1)
        client = Client()
        host = await room.join("Host", client.send, host_token=room.host_token)
        await room.sit(host, 0)
        ana, ana_client = await guest(room, "Ana", 3)
        await room.start()
        fold = lambda m: ActionKind.FOLD if ActionKind.FOLD in m["legal_actions"] else ActionKind.CHECK  # noqa: E731
        await asyncio.gather(autoplay(room, host, client, 1, fold), autoplay(room, ana, ana_client, 1))
        mine = client.latest("state")["my_hole_cards"]
        assert "0" not in client.latest("hand_result")["shown_cards"]
        await room.handle_show(host, (mine[0],))
        seen = await ana_client.next("state", lambda m: m["shown_by_choice"])
        assert seen["shown_by_choice"] == {"0": [mine[0]]}
        with pytest.raises(RoomError, match="own cards"):
            await room.handle_show(host, (next(c for c in ("2c", "2d", "2h") if c not in mine),))
        await manager.close_all()

    asyncio.run(scenario())


def test_host_calls_a_bomb_pot_for_the_next_hand():
    async def scenario():
        manager, room, host, client = await host_room(bots=2)
        ana, ana_client = await guest(room, "Ana", 3)
        with pytest.raises(RoomError):
            room.require_host(ana)
        await room.call_bomb_pot()
        assert client.latest("room")["bomb_next"] is True
        await room.start()
        await asyncio.gather(autoplay(room, host, client, 2), autoplay(room, ana, ana_client, 2))
        states = [m for m in client.seen if m["type"] == "state" and m["hand_id"]]
        first = next(m for m in states if m["hand_id"] == 1)
        later = next(m for m in states if m["hand_id"] == 2)
        assert first["bomb_pot"] == 2 * room.settings.big_blind and later["bomb_pot"] == 0
        assert client.latest("room")["bomb_next"] is False
        await manager.close_all()

    asyncio.run(scenario())


def test_a_bot_shows_its_seven_deuce_to_collect():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        room.settings.seven_deuce = True
        bot = next(s for s, seat in room.seats.items() if isinstance(seat, BotSeat))
        room.game.start_hand(RiggedDeck({0: "KsQh", bot: "7c2d"}, "3h8c9dJc4s"))
        while room.game.hand_in_progress:  # the bot raises, the host folds
            seat = room.game.to_act
            view = room.game.view_for_seat(seat)
            if seat == bot and view.min_raise is not None:
                room.game.act(seat, Action.raise_to(view.min_raise) if view.to_call else Action.bet(view.min_raise))
            elif ActionKind.FOLD in view.legal_actions:
                room.game.act(seat, Action.fold())
            else:
                room.game.act(seat, Action.check())
        room._bots_claim_seven_deuce(room.game.last_result)
        view = room.game.view_for_seat(0)
        assert view.shown_by_choice == {bot: ("7c", "2d")}
        assert {(p.payer, p.payee) for p in view.side_payments} == {(0, bot)}
        await manager.close_all()

    asyncio.run(scenario())


def test_hints_for_practice_and_when_the_host_allows_them():
    async def scenario():
        manager, room, host, client = await host_room(bots=2)
        await room.start()
        await wait_for_turn(room, 0)
        assert client.latest("state")["hints"] is True  # just me and bots: practice
        await room.handle_hint(host)
        hint = await client.next("hint")
        assert hint["coach"]["top"] in ("fold", "check", "call", "bet/raise") and hint["coach"]["mix"]
        assert hint["hand_id"] == room.game.view_for_seat(0).hand_id
        await room.handle_action(host, ActionKind.FOLD if ActionKind.FOLD in room._turn.view.legal_actions else ActionKind.CHECK, 0)
        with pytest.raises(RoomError, match="own turn"):
            await room.handle_hint(host)
        await room.pause()
        ana, ana_client = await guest(room, "Ana", 3)  # another person sits: hints are off
        assert room.hints_allowed(ana) is False and room.hints_allowed(host) is False
        with pytest.raises(RoomError, match="hints are off"):
            await room.handle_hint(ana)
        room.settings.allow_hints = True
        assert room.hints_allowed(ana) is True
        spectator, _ = await guest(room, "Watcher")
        assert room.hints_allowed(spectator) is False
        await manager.close_all()

    run(scenario())


async def shove_and_vote(room, player, client, answer):
    """Go all in (or call it), and answer the run-it-twice question if asked (answer None: stay silent)."""
    inbox = client.reader()
    voted = False
    while True:
        msg = await inbox.next()
        if msg["type"] in ("runouts", "hand_result"):
            if msg["type"] == "runouts":
                return msg | {"hand_id": room.game.hand_count}
            continue
        if msg["type"] != "state":
            continue
        vote = msg["run_twice_vote"]
        if vote and player.seat in vote["asked"] and not voted and answer is not None:
            voted = True
            await room.handle_run_twice_vote(player, answer)
        if msg["to_act"] == player.seat and room._turn and room._turn.seat == player.seat:
            kind = ActionKind.ALL_IN if ActionKind.ALL_IN in room._turn.view.legal_actions else ActionKind.CALL
            await room.handle_action(player, kind, 0)


def test_run_it_twice_asks_the_players():
    async def scenario():
        manager, room, host, client = await host_room(bots=0, run_it_twice=True)
        ana, ana_client = await guest(room, "Ana", 3)
        await room.start()
        mine, hers = await asyncio.gather(shove_and_vote(room, host, client, True), shove_and_vote(room, ana, ana_client, True))
        assert mine == hers and mine["twice"] is True and mine["declined"] == []
        result = await client.next("hand_result", lambda m: m["hand_id"] == mine["hand_id"])
        assert len(result["boards"]) == 2
        with pytest.raises(RoomError, match="nobody is asking"):
            await room.handle_run_twice_vote(host, True)
        await manager.close_all()

    run(scenario())


def test_silence_or_a_no_runs_it_once():
    async def scenario():
        manager, room, host, client = await host_room(bots=0, run_it_twice=True)
        ana, ana_client = await guest(room, "Ana", 3)
        await room.start()
        mine, _ = await asyncio.gather(shove_and_vote(room, host, client, True), shove_and_vote(room, ana, ana_client, None))
        assert mine["twice"] is False and mine["declined"] == ["Ana"]
        result = await client.next("hand_result", lambda m: m["hand_id"] == mine["hand_id"])
        assert len(result["boards"]) == 1
        await manager.close_all()

    run(scenario())


def test_sit_back_down_with_the_chips_you_stood_up_with():
    async def scenario():
        manager, room, host, client = await host_room(bots=1)
        room.game.set_stack(0, 1234)
        await room.stand(host)
        assert host.left_with == 1234
        assert (await client.next("state", lambda m: m["left_with"] == 1234))["my_seat"] is None
        with pytest.raises(RoomError):
            await room.sit(host, 0, 5000)  # outside the buy-in range
        await room.sit(host, 0, 1234)  # what you left with: allowed though the range is 2000
        assert room.game.seats[0].stack == 1234 and host.left_with is None
        await room.stand(host)
        await room.sit(host, 0, 2000)  # or reset to a fresh buy-in
        assert room.game.seats[0].stack == 2000
        await manager.close_all()

    run(scenario())
