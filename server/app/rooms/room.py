"""A room: one Game, its seats, its connected players and the loop that deals hands.

Every message to a player is built from game.view_for_seat(seat) or public results,
so nobody ever receives another player's hidden cards (CLAUDE.md rule 2).
"""

import asyncio
import logging
import random
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Any

from app.bots.decide import legalize
from app.bots.equity import DEFAULT_SIMS
from app.bots.personality import random_personality
from app.engine.game import Game
from app.engine.settings import RoomSettings
from app.engine.types import Action, ActionKind, IllegalAction, SeatView

from .seats import THINK_RANGE_S, BotSeat, Seat

log = logging.getLogger(__name__)

Send = Callable[[dict[str, Any]], Awaitable[None]]

BOT_NAMES = ["Ava", "Ben", "Cleo", "Dev", "Eli", "Fay", "Gus", "Hana", "Ivo", "Jun"]
PAUSE_BETWEEN_HANDS_S = 3.0


class RoomError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class HumanSeat:
    """A seat whose action arrives over the player's connection."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.connected = True
        self._pending: asyncio.Future[Action] | None = None
        self._view: SeatView | None = None

    @property
    def waiting(self) -> bool:
        return self._pending is not None and not self._pending.done()

    async def act(self, view: SeatView) -> Action:
        if not self.connected:
            return legalize(view, Action.fold())
        self._view = view
        self._pending = asyncio.get_running_loop().create_future()
        try:
            return await self._pending
        finally:
            self._pending = None

    def submit(self, action: Action) -> bool:
        if not self.waiting:
            return False
        assert self._pending is not None
        self._pending.set_result(action)
        return True

    def disconnect(self) -> None:
        self.connected = False
        if self.waiting and self._view is not None:
            assert self._pending is not None
            self._pending.set_result(legalize(self._view, Action.fold()))


class Room:
    def __init__(
        self,
        room_id: str,
        settings: RoomSettings,
        rng: random.Random,
        *,
        bot_think_range: tuple[float, float] = THINK_RANGE_S,
        pause_between_hands_s: float = PAUSE_BETWEEN_HANDS_S,
        bot_sims: int = DEFAULT_SIMS,
    ) -> None:
        self.id = room_id
        self.settings = settings
        self.rng = rng
        self.game = Game(settings, random.Random(rng.random()))
        self.seats: dict[int, Seat] = {}
        self.clients: dict[int, Send] = {}
        self.bot_think_range = bot_think_range
        self.pause_between_hands_s = pause_between_hands_s
        self.bot_sims = bot_sims
        self._queued_rebuys: dict[int, int] = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

    # ---- seating ----

    def _free_seat(self) -> int:
        free = [s for s in range(self.settings.max_seats) if s not in self.seats]
        if not free:
            raise RoomError("room_full", "every seat is taken")
        return free[0]

    def add_bot(self, seat: int | None = None) -> int:
        seat = self._free_seat() if seat is None else seat
        used = {s.name for s in self.seats.values()}
        name = next(n for n in BOT_NAMES + [f"Bot{seat}"] if n not in used)
        bot_rng = random.Random(self.rng.random())
        personality = random_personality(bot_rng)
        self.seats[seat] = BotSeat(name, personality, bot_rng, self.bot_sims, self.bot_think_range)
        self.game.sit(seat, name, is_bot=True)
        self._wake.set()
        return seat

    async def join(self, name: str, send: Send) -> int:
        seat = self._free_seat()
        self.seats[seat] = HumanSeat(name)
        self.clients[seat] = send
        self.game.sit(seat, name)
        await self._broadcast_room()
        await self._send_state(seat)
        self._wake.set()
        return seat

    async def leave(self, seat: int) -> None:
        self.clients.pop(seat, None)
        human = self.seats.get(seat)
        if isinstance(human, HumanSeat):
            human.disconnect()
        if not self.game.hand_in_progress:
            self._remove_departed()
            await self._broadcast_room()

    def _remove_departed(self) -> None:
        for seat, s in list(self.seats.items()):
            if isinstance(s, HumanSeat) and not s.connected:
                self.game.stand(seat)
                del self.seats[seat]
                self._queued_rebuys.pop(seat, None)

    # ---- client messages (already schema-validated) ----

    async def handle_action(self, seat: int, kind: ActionKind, amount: int) -> None:
        human = self.seats.get(seat)
        if not isinstance(human, HumanSeat) or self.game.to_act != seat or not human.waiting:
            raise RoomError("not_your_turn", "it is not your turn")
        human.submit(Action(kind, amount))

    async def handle_rebuy(self, seat: int, amount: int) -> None:
        if not self.settings.allow_rebuy:
            raise RoomError("rebuy_off", "rebuys are off in this room")
        if not 0 < amount <= self.settings.starting_stack:
            raise RoomError("bad_amount", f"rebuy must be 1..{self.settings.starting_stack}")
        if self.game.hand_in_progress:
            self._queued_rebuys[seat] = self._queued_rebuys.get(seat, 0) + amount
            return
        self.game.rebuy(seat, amount)
        await self._broadcast_state()
        self._wake.set()

    # ---- the loop ----

    def start(self) -> None:
        self._task = asyncio.create_task(self.run(), name=f"room-{self.id}")
        self._task.add_done_callback(self._on_loop_done)

    def _on_loop_done(self, task: asyncio.Task) -> None:
        if not task.cancelled() and task.exception():
            log.error("room %s loop crashed", self.id, exc_info=task.exception())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def run(self) -> None:
        while True:
            while not self._prepare_hand():
                self._wake.clear()
                await self._wake.wait()
            await self.play_hand()
            await asyncio.sleep(self.pause_between_hands_s)

    def _prepare_hand(self) -> bool:
        """Apply between-hand changes. True if a hand can be dealt now."""
        self._remove_departed()
        for seat, amount in self._queued_rebuys.items():
            if seat in self.game.seats:
                self.game.rebuy(seat, amount)
        self._queued_rebuys.clear()
        if self.settings.allow_rebuy:
            for seat, s in self.seats.items():
                if isinstance(s, BotSeat) and self.game.seats[seat].stack == 0:
                    self.game.rebuy(seat, self.settings.starting_stack)
        # Deal only while someone is here to play, so bots don't play on alone.
        human_playing = any(
            isinstance(s, HumanSeat) and s.connected and self.game.seats[seat].stack > 0
            for seat, s in self.seats.items()
        )
        with_chips = sum(1 for ts in self.game.seats.values() if ts.stack > 0)
        return human_playing and with_chips >= 2

    async def play_hand(self) -> None:
        self.game.start_hand()
        await self._broadcast_state()
        while self.game.hand_in_progress:
            seat = self.game.to_act
            assert seat is not None
            player = self.seats[seat]
            action = await player.act(self.game.view_for_seat(seat))
            try:
                self.game.act(seat, action)
            except IllegalAction as e:
                if isinstance(player, HumanSeat):
                    await self._send(seat, error_message("illegal_action", str(e)))
                    continue
                log.error("bot %s chose an illegal action %s: %s", player.name, action, e)
                self.game.act(seat, legalize(self.game.view_for_seat(seat), Action.fold()))
            await self._broadcast_state()
        result = self.game.last_result
        assert result is not None
        await self._broadcast({"type": "hand_result", **result.to_dict()})
        await self._broadcast_state()

    # ---- outbound ----

    def room_message(self) -> dict[str, Any]:
        reveal = self.settings.reveal_bots
        seats = [
            {"seat": seat, "name": s.name, "is_bot": isinstance(s, BotSeat) if reveal else None}
            for seat, s in sorted(self.seats.items())
        ]
        return {"type": "room", "room_id": self.id, "settings": asdict(self.settings),
                "seats": seats, "host_id": None}

    async def _send(self, seat: int, message: dict[str, Any]) -> None:
        send = self.clients.get(seat)
        if send is None:
            return
        try:
            await send(message)
        except Exception:  # a dead socket must not stop the room
            log.info("dropping client at seat %s", seat)
            self.clients.pop(seat, None)
            human = self.seats.get(seat)
            if isinstance(human, HumanSeat):
                human.disconnect()

    async def _send_state(self, seat: int) -> None:
        await self._send(seat, {"type": "state", **self.game.view_for_seat(seat).to_dict()})

    async def _broadcast_state(self) -> None:
        for seat in list(self.clients):
            await self._send_state(seat)

    async def _broadcast(self, message: dict[str, Any]) -> None:
        for seat in list(self.clients):
            await self._send(seat, message)

    async def _broadcast_room(self) -> None:
        await self._broadcast(self.room_message())


def error_message(code: str, message: str) -> dict[str, Any]:
    return {"type": "error", "code": code, "message": message}


class RoomManager:
    def __init__(
        self,
        rng: random.Random | None = None,
        new_id: Callable[[], str] = lambda: secrets.token_urlsafe(6),
        **room_options: Any,
    ) -> None:
        self.rng = rng or random.Random()
        self.new_id = new_id
        self.room_options = room_options
        self.rooms: dict[str, Room] = {}

    def create(self, settings: RoomSettings, bots: int) -> Room:
        settings.validate()
        if not 0 <= bots < settings.max_seats:
            raise RoomError("bad_bots", f"bots must be 0..{settings.max_seats - 1}")
        room_id = self.new_id()
        room = Room(room_id, settings, random.Random(self.rng.random()), **self.room_options)
        for seat in range(1, bots + 1):  # leave seat 0 for the first human
            room.add_bot(seat)
        self.rooms[room_id] = room
        room.start()
        return room

    def get(self, room_id: str) -> Room:
        room = self.rooms.get(room_id)
        if room is None:
            raise RoomError("no_room", "that room does not exist")
        return room

    async def close_all(self) -> None:
        for room in self.rooms.values():
            await room.stop()
        self.rooms.clear()
