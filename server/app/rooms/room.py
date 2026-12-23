"""A room: one Game, its players and seats, the host's controls and the loop that deals hands.

Every message to a player is built from game.view_for_seat(seat) or public results,
so nobody ever receives another player's hidden cards (CLAUDE.md rule 2).

People and seats are separate: a Player joins the room (and can reconnect with their
token), and may hold one seat. A seat is a HumanSeat (owned by a player) or a BotSeat.
"""

import asyncio
import logging
import random
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from app.bots.coach import coach_advice, coach_hand
from app.bots.decide import legalize
from app.bots.equity import DEFAULT_SIMS
from app.bots.personality import ARCHETYPES, random_personality
from app.data.hands import HandRecord, record_from_game
from app.data.stats import SessionStats
from app.data.store import Store
from app.engine.game import Game, is_seven_deuce
from app.engine.settings import RoomSettings
from app.engine.types import Action, ActionKind, HandResult, IllegalAction, SeatView

from .seats import THINK_RANGE_S, BotSeat, Seat, notify_hand_over

COACH_SIMS = 100  # equity samples per coach decision (it decides several times each)
MAX_HISTORY = 1000  # hands kept for export
log = logging.getLogger(__name__)

Send = Callable[[dict[str, Any]], Awaitable[None]]

BOT_NAMES = ["Ava", "Ben", "Cleo", "Dev", "Eli", "Fay", "Gus", "Hana", "Ivo", "Jun"]


def _token() -> str:
    return secrets.token_urlsafe(16)


def _short_id() -> str:
    return secrets.token_urlsafe(6)


class RoomError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def error_message(code: str, message: str) -> dict[str, Any]:
    return {"type": "error", "code": code, "message": message}


@dataclass(eq=False)
class Player:
    id: str
    name: str
    token: str  # secret; lets this person reconnect to the same seat
    is_host: bool = False
    send: Send | None = None  # None while disconnected
    seat: int | None = None
    time_bank_s: float = 0.0
    coach: bool = False  # wants coach notes on their own decisions after each hand
    left_with: int | None = None  # chips they stood up with: they may sit back down with them

    @property
    def connected(self) -> bool:
        return self.send is not None


@dataclass
class RunoutVote:
    """The table is asking the people in an all-in hand whether to run it twice."""

    asked: set[int]  # seats of the people asked
    deadline: float
    votes: dict[int, bool] = field(default_factory=dict)
    done: asyncio.Event = field(default_factory=asyncio.Event)


class HumanSeat:
    """A seat whose action arrives from its player's connection."""

    def __init__(self, player: Player) -> None:
        self.player = player
        self._turn: asyncio.Future[Action] | None = None

    @property
    def name(self) -> str:
        return self.player.name

    @property
    def waiting(self) -> bool:
        return self._turn is not None and not self._turn.done()

    def begin_turn(self) -> asyncio.Future[Action]:
        self._turn = asyncio.get_running_loop().create_future()
        return self._turn

    def submit(self, action: Action) -> bool:
        if not self.waiting:
            return False
        assert self._turn is not None
        self._turn.set_result(action)
        return True

    def end_turn(self) -> None:
        if self._turn is not None and not self._turn.done():
            self._turn.cancel()
        self._turn = None

    async def act(self, view: SeatView) -> Action:  # the Seat protocol, without a clock
        try:
            return await self.begin_turn()
        finally:
            self.end_turn()


@dataclass
class Turn:
    """The action clock for a human seat that is to act."""

    seat: int
    view: SeatView
    action_deadline: float
    bank_s: float  # time bank available, in real seconds
    bank_deadline: float | None = None  # set once the time bank is in use


@dataclass
class _Queued:
    rebuys: dict[int, int] = field(default_factory=dict)
    stacks: dict[int, int] = field(default_factory=dict)


class Room:
    def __init__(
        self,
        room_id: str,
        settings: RoomSettings,
        rng: random.Random,
        *,
        host_token: str | None = None,
        new_token: Callable[[], str] = _token,
        new_player_id: Callable[[], str] = _short_id,
        bot_think_range: tuple[float, float] = THINK_RANGE_S,
        pause_scale: float | None = None,  # real seconds per pause second (default: clock_scale)
        bot_sims: int = DEFAULT_SIMS,
        clock_scale: float = 1.0,  # real seconds per settings second (tests shrink it)
        now: Callable[[], float] = time.monotonic,
        store: Store | None = None,  # where finished hands are saved (None: not saved)
    ) -> None:
        self.id = room_id
        self.settings = settings
        self.rng = rng
        self.game = Game(settings, random.Random(rng.random()))
        self.game.step_streets = True  # a beat before each street (settings.street_pause_s)
        self.game.ask_runouts = True  # the people in the hand vote on running it twice
        self._vote: RunoutVote | None = None
        self.host_token = host_token or new_token()
        self.new_token = new_token
        self.new_player_id = new_player_id
        self.bot_think_range = bot_think_range
        self.pause_scale = clock_scale if pause_scale is None else pause_scale
        self.bot_sims = bot_sims
        self.clock_scale = clock_scale
        self.store = store
        self.now = now

        self.players: dict[str, Player] = {}
        self.seats: dict[int, Seat] = {}
        self.host_id: str | None = None
        self.status = "waiting"  # "waiting" for the host to start, "running" or "paused"
        self.pending: dict[str, tuple[int, int]] = {}  # player id -> (seat, buy-in) awaiting approval
        self.leaving: set[int] = set()  # seats to free once the hand ends
        self.bomb_next = False  # the host called a bomb pot for the next hand
        self._hint_cache: dict[int, tuple[tuple[int, int], dict[str, Any]]] = {}  # seat -> (decision, advice)
        self.history: list[HandRecord] = []  # this room's hands, for export (public info only)
        self._sent_ledger: dict[str, Any] | None = None
        self.stats = SessionStats()  # measured from every hand this room plays
        self._queued = _Queued()
        self._turn: Turn | None = None
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None

    # ---- people ----

    async def join(
        self, name: str, send: Send, reconnect_token: str | None = None, host_token: str | None = None
    ) -> Player:
        """Join as a new player, or come back as an existing one with their reconnect token."""
        player = self._player_by_token(reconnect_token) if reconnect_token else None
        if player is None:
            player = Player(self.new_player_id(), name, self.new_token())
            self.players[player.id] = player
        elif player.send is not None:
            old = player.send
            player.send = None
            try:
                await old(error_message("replaced", "You opened this table somewhere else."))
            except Exception:
                pass
        player.send = send
        if host_token and secrets.compare_digest(host_token, self.host_token):
            player.is_host = True
            self.host_id = self.host_id or player.id

        await self._send(player, {"type": "welcome", "player_id": player.id,
                                  "reconnect_token": player.token, "is_host": player.is_host})
        await self._broadcast_room()
        await self._send_state(player)
        await self._send(player, {"type": "ledger", **self.game.ledger_summary()})
        self._wake.set()
        return player

    async def leave(self, player: Player, send: Send) -> None:
        """A connection closed. The seat stays reserved; the clock decides any turn."""
        if player.send != send:  # == not `is`: bound methods are new objects each time
            return  # an older connection that was already replaced
        player.send = None
        self.pending.pop(player.id, None)
        await self._broadcast_room()

    def _player_by_token(self, token: str) -> Player | None:
        for p in self.players.values():
            if secrets.compare_digest(p.token, token):
                return p
        return None

    # ---- seating ----

    async def sit(self, player: Player, seat: int, buy_in: int | None = None) -> None:
        if player.seat is not None:
            raise RoomError("already_seated", "you already have a seat")
        self._check_free(seat)
        lo, hi = self.settings.buy_in_range()
        buy_in = self.settings.starting_stack if buy_in is None else buy_in
        # Sitting back down with the chips you stood up with is always allowed.
        if not lo <= buy_in <= hi and buy_in != player.left_with:
            raise RoomError("bad_amount", f"buy in for {lo}..{hi}")
        if self.settings.seat_approval and not player.is_host:
            self.pending[player.id] = (seat, buy_in)
            await self._broadcast_room()
            return
        await self._seat_player(player, seat, buy_in)

    async def stand(self, player: Player) -> None:
        if player.seat is None:
            if self.pending.pop(player.id, None) is None:
                raise RoomError("not_seated", "you don't have a seat")
            await self._broadcast_room()
            return
        await self._release(player.seat)

    def _check_free(self, seat: int) -> None:
        if not 0 <= seat < self.settings.max_seats:
            raise RoomError("bad_seat", f"seats are 0..{self.settings.max_seats - 1}")
        if seat in self.seats:
            raise RoomError("seat_taken", "that seat is taken")

    async def _seat_player(self, player: Player, seat: int, buy_in: int) -> None:
        self._check_free(seat)
        self.pending.pop(player.id, None)
        self.seats[seat] = HumanSeat(player)
        self.game.sit(seat, player.name, buy_in)
        player.seat = seat
        player.left_with = None
        player.time_bank_s = float(self.settings.time_bank_s)
        await self._broadcast_room()
        await self._broadcast_state()
        self._wake.set()

    async def _release(self, seat: int) -> None:
        """Free a seat now, or once the hand ends if it was dealt in (folding its turns)."""
        if self.game.in_hand(seat):
            self.leaving.add(seat)
            self._fold_if_waiting(seat)
        else:
            self._remove_seat(seat)
            await self._broadcast_room()
            await self._broadcast_state()

    def _remove_seat(self, seat: int) -> None:
        s = self.seats.pop(seat)
        if isinstance(s, HumanSeat):
            s.player.seat = None
            s.player.left_with = self.game.seats[seat].stack or None
        self.game.stand(seat)
        self.leaving.discard(seat)
        self._queued.rebuys.pop(seat, None)
        self._queued.stacks.pop(seat, None)

    def _fold_if_waiting(self, seat: int) -> None:
        human = self.seats.get(seat)
        if isinstance(human, HumanSeat) and human.waiting and self._turn and self._turn.seat == seat:
            human.submit(legalize(self._turn.view, Action.fold()))

    # ---- player requests (already schema-validated) ----

    async def handle_action(self, player: Player, kind: ActionKind, amount: int) -> None:
        seat = player.seat
        human = self.seats.get(seat) if seat is not None else None
        turn = self._turn
        if not isinstance(human, HumanSeat) or not human.waiting or turn is None or turn.seat != seat:
            raise RoomError("not_your_turn", "it is not your turn")
        view = turn.view
        if kind not in view.legal_actions:
            raise RoomError("illegal_action", f"{kind} is not legal now")
        if kind in (ActionKind.BET, ActionKind.RAISE):
            assert view.min_raise is not None and view.max_raise is not None
            if not view.min_raise <= amount <= view.max_raise:
                raise RoomError("illegal_action", f"amount must be {view.min_raise}..{view.max_raise}")
        human.submit(Action(kind, amount))

    async def handle_show(self, player: Player, cards: tuple[str, ...]) -> None:
        if player.seat is None:
            raise RoomError("not_seated", "you don't have a seat")
        try:
            self.game.show_cards(player.seat, cards)
        except IllegalAction as e:
            raise RoomError("cannot_show", str(e)) from e
        await self._broadcast_state()

    def set_coach(self, player: Player, on: bool) -> None:
        player.coach = on

    def _bots_claim_seven_deuce(self, result: HandResult) -> None:
        """A bot that wins a pot with 7-2 and no showdown shows it to collect the bounty."""
        if not self.settings.seven_deuce:
            return
        for seat, chips in result.won.items():
            mine = self.game.view_for_seat(seat).my_hole_cards  # the bot's own cards only
            if chips > 0 and isinstance(self.seats.get(seat), BotSeat) and is_seven_deuce(mine) \
                    and seat not in result.shown_cards:
                self.game.show_cards(seat, mine)

    def hints_allowed(self, player: Player) -> bool:
        """Live hints: when the host allows them, or for practice with nobody else seated but bots."""
        if player.seat is None:
            return False
        others = any(isinstance(s, HumanSeat) and s.player is not player for s in self.seats.values())
        return self.settings.allow_hints or not others

    async def handle_hint(self, player: Player) -> None:
        if not self.hints_allowed(player):
            raise RoomError("no_hints", "hints are off at this table")
        seat, turn = player.seat, self._turn
        human = self.seats.get(seat) if seat is not None else None
        if not isinstance(human, HumanSeat) or not human.waiting or turn is None or turn.seat != seat:
            raise RoomError("not_your_turn", "hints are for your own turn")
        view = turn.view  # exactly what the player can see
        key = (view.hand_id, len(view.action_log_this_hand))
        if self._hint_cache.get(seat, (None,))[0] != key:
            rng = random.Random(self.rng.random())
            advice = await asyncio.to_thread(coach_advice, view, rng, min(self.bot_sims, COACH_SIMS))
            self._hint_cache[seat] = (key, advice)
        advice = self._hint_cache[seat][1]
        await self._send(player, {"type": "hint", "hand_id": key[0], "actions": key[1],
                                  "street": view.street, "to_call": view.to_call, "coach": advice})

    async def _run_twice_vote(self) -> None:
        """Everyone left in an all-in hand says whether to run it twice; one no runs it once.
        Bots answer at once; people get settings.run_twice_vote_s, and no answer is a no."""
        votes: dict[int, bool] = {}
        asked: set[int] = set()
        for seat in self.game.runout_voters:
            s = self.seats.get(seat)
            if isinstance(s, HumanSeat):
                if s.player.connected and seat not in self.leaving:
                    asked.add(seat)
                else:
                    votes[seat] = False
            else:
                votes[seat] = self.game.seats[seat].run_twice  # the bot's own leaning
        if asked and all(votes.values()):  # no point asking once someone has said no
            scale = self.clock_scale
            self._vote = vote = RunoutVote(asked, self.now() + self.settings.run_twice_vote_s * scale)
            await self._broadcast_state()
            try:
                await asyncio.wait_for(vote.done.wait(), self.settings.run_twice_vote_s * scale)
            except TimeoutError:
                pass
            self._vote = None
            votes |= {seat: vote.votes.get(seat, False) for seat in asked}
        twice = self.game.decide_runouts(votes)
        no = [self.game.seats[s].name for s, yes in sorted(votes.items()) if not yes]
        await self._broadcast({"type": "runouts", "twice": twice, "declined": no})

    async def handle_run_twice_vote(self, player: Player, yes: bool) -> None:
        vote = self._vote
        if vote is None or player.seat not in vote.asked:
            raise RoomError("no_vote", "nobody is asking you about running it twice")
        vote.votes[player.seat] = yes
        if not yes or vote.asked <= vote.votes.keys():
            vote.done.set()
        else:
            await self._broadcast_state()

    def vote_message(self) -> dict[str, Any] | None:
        vote = self._vote
        if vote is None:
            return None
        left = max(0.0, vote.deadline - self.now()) / self.clock_scale
        return {"asked": sorted(vote.asked), "answered": sorted(vote.votes), "left_s": round(left, 1)}

    async def call_bomb_pot(self) -> None:
        """Host: the next hand is a bomb pot."""
        self.bomb_next = True
        await self._broadcast_room()

    async def handle_rebuy(self, player: Player, amount: int) -> None:
        seat = player.seat
        if seat is None:
            raise RoomError("not_seated", "you don't have a seat")
        if not self.settings.allow_rebuy:
            raise RoomError("rebuy_off", "rebuys are off in this room")
        _, most = self.settings.buy_in_range()
        after = self.game.seats[seat].stack + self._queued.rebuys.get(seat, 0) + amount
        if amount <= 0 or after > most:
            raise RoomError("bad_amount", f"you can top up to at most {most} in chips")
        if self.game.in_hand(seat):
            self._queued.rebuys[seat] = self._queued.rebuys.get(seat, 0) + amount
            return
        self.game.rebuy(seat, amount)
        await self._broadcast_state()
        self._wake.set()

    # ---- host controls ----

    def require_host(self, player: Player) -> None:
        if not player.is_host:
            raise RoomError("not_host", "only the host can do that")

    async def update_settings(self, changes: dict[str, Any]) -> None:
        merged = RoomSettings(**(asdict(self.settings) | changes))
        try:
            merged.validate()
        except ValueError as e:
            raise RoomError("bad_settings", str(e)) from e
        if any(seat >= merged.max_seats for seat in self.seats):
            raise RoomError("bad_settings", "a seat beyond max_seats is taken")
        for key, value in changes.items():
            setattr(self.settings, key, value)  # the Game reads these at the next deal
        for pid, (seat, _) in list(self.pending.items()):
            if seat >= self.settings.max_seats:
                del self.pending[pid]
        await self._broadcast_room()
        await self._broadcast_state()

    async def add_bot(self, seat: int, profile: str = "random") -> None:
        self._check_free(seat)
        bot_rng = random.Random(self.rng.random())
        saved = self.store.profiles() if self.store is not None else []
        if profile == "random":
            # Any archetype (jittered) or any saved profile, equally likely.
            pick = bot_rng.randrange(len(ARCHETYPES) + len(saved)) if saved else 0
            personality = random_personality(bot_rng) if pick < len(ARCHETYPES) else saved[pick - len(ARCHETYPES)]["personality"]
        elif profile in ARCHETYPES:
            personality = ARCHETYPES[profile]
        elif profile.startswith("profile:") and profile[8:].isdigit() and self.store is not None:
            found = self.store.profile(int(profile[8:]))
            if found is None:
                raise RoomError("bad_profile", "that saved profile no longer exists")
            personality = found["personality"]
        else:
            raise RoomError("bad_profile", f"unknown profile {profile!r}")
        used = {s.name for s in self.seats.values()}
        name = next(n for n in BOT_NAMES + [f"Bot{seat}"] if n not in used)
        self.seats[seat] = BotSeat(name, personality, bot_rng, self.bot_sims, self.bot_think_range)
        self.game.sit(seat, name, is_bot=True)
        self.game.set_run_twice(seat, bot_rng.random() < 0.75)  # most bots will run it twice
        await self._broadcast_room()
        await self._broadcast_state()
        self._wake.set()

    async def remove_bot(self, seat: int) -> None:
        if not isinstance(self.seats.get(seat), BotSeat):
            raise RoomError("not_a_bot", "there is no bot in that seat")
        await self._release(seat)

    async def kick(self, by: Player, seat: int) -> None:
        s = self.seats.get(seat)
        if s is None:
            raise RoomError("empty_seat", "that seat is empty")
        if isinstance(s, HumanSeat):
            if s.player is by:
                raise RoomError("bad_seat", "use stand to leave your own seat")
            await self._send(s.player, error_message("kicked", "The host removed you from your seat."))
        await self._release(seat)

    async def set_stack(self, seat: int, amount: int) -> None:
        if seat not in self.seats:
            raise RoomError("empty_seat", "that seat is empty")
        if self.game.in_hand(seat):
            self._queued.stacks[seat] = amount  # applied after this hand
            return
        self.game.set_stack(seat, amount)
        await self._broadcast_state()
        self._wake.set()

    async def approve(self, player_id: str) -> None:
        request = self.pending.get(player_id)
        player = self.players.get(player_id)
        if request is None or player is None:
            raise RoomError("no_request", "no such seat request")
        if player.seat is not None:
            del self.pending[player_id]
            raise RoomError("already_seated", "that player already has a seat")
        seat, buy_in = request
        await self._seat_player(player, seat, buy_in)

    async def deny(self, player_id: str) -> None:
        if self.pending.pop(player_id, None) is None:
            raise RoomError("no_request", "no such seat request")
        await self._broadcast_room()

    async def start(self) -> None:
        if self.status != "waiting":
            raise RoomError("already_started", "the game has already started")
        await self._set_status("running")

    async def pause(self) -> None:
        if self.status != "running":
            raise RoomError("not_running", "the game is not running")
        await self._set_status("paused")  # takes effect when the current hand ends

    async def resume(self) -> None:
        if self.status != "paused":
            raise RoomError("not_paused", "the game is not paused")
        await self._set_status("running")

    async def _set_status(self, status: str) -> None:
        self.status = status
        await self._broadcast_room()
        self._wake.set()

    # ---- the loop ----

    def start_loop(self) -> None:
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
            result = await self.play_hand()
            # Longer after a showdown, so everyone can see who had what.
            pause = self.settings.showdown_pause_s if result and result.shown_cards else self.settings.hand_pause_s
            await asyncio.sleep(pause * self.pause_scale)

    def _prepare_hand(self) -> bool:
        """Apply between-hand changes. True if a hand can be dealt now."""
        for seat in list(self.leaving):
            self._remove_seat(seat)
        for seat, amount in self._queued.stacks.items():
            self.game.set_stack(seat, amount)
        for seat, amount in self._queued.rebuys.items():
            self.game.rebuy(seat, amount)
        self._queued = _Queued()
        for seat, s in self.seats.items():
            if isinstance(s, BotSeat):
                if self.settings.allow_rebuy and self.game.seats[seat].stack == 0:
                    self.game.rebuy(seat, self.settings.starting_stack)
            else:
                assert isinstance(s, HumanSeat)
                # Away players keep their seat but aren't dealt in until they come back.
                self.game.set_sitting_out(seat, not s.player.connected)
        if self.status != "running":
            return False
        # Deal only while someone is here to play, so bots don't play on alone.
        human_playing = any(
            isinstance(s, HumanSeat) and s.player.connected and self.game.seats[seat].stack > 0
            for seat, s in self.seats.items()
        )
        dealable = sum(1 for ts in self.game.seats.values() if ts.stack > 0 and not ts.sitting_out)
        return human_playing and dealable >= 2

    async def play_hand(self) -> HandResult:
        self.game.start_hand(bomb_pot=self.bomb_next)
        if self.bomb_next:
            self.bomb_next = False
            await self._broadcast_room()
        decisions: list[dict[str, Any]] = []
        human_moves: dict[int, list[tuple[SeatView, Action]]] = {}  # for coach notes
        while self.game.hand_in_progress:
            if self.game.runout_voters:
                await self._run_twice_vote()
                continue
            if self.game.street_pending:  # betting's done: show it, then the next cards
                await self._broadcast_state()
                await asyncio.sleep(self.settings.street_pause_s * self.pause_scale)
                self.game.deal_next_street()
                continue
            seat = self.game.to_act
            assert seat is not None
            player = self.seats[seat]
            view = self.game.view_for_seat(seat)
            if seat in self.leaving:
                await self._broadcast_state()
                action = legalize(view, Action.fold())
            elif isinstance(player, HumanSeat):
                action = await self._human_turn(seat, player, view)
                human_moves.setdefault(seat, []).append((view, action))
            else:
                await self._broadcast_state()
                action = await player.act(view)
                decisions.append(self._decision(seat, player, view, action))
            try:
                self.game.act(seat, action)
            except IllegalAction as e:  # handle_action validates, so this is a bug
                log.error("seat %s sent an illegal action %s: %s", seat, action, e)
                self.game.act(seat, legalize(view, Action.fold()))
        result = self.game.last_result
        assert result is not None
        notify_hand_over(self.game, self.seats, result)
        self._bots_claim_seven_deuce(result)
        await self._broadcast_state()  # the finished hand, including its last action
        await self._broadcast({"type": "hand_result", **result.to_dict()})
        await self._broadcast(self._insights(result, decisions))
        await self._send_coaching(result, human_moves)
        if self.leaving:
            for seat in list(self.leaving):
                self._remove_seat(seat)
            await self._broadcast_room()
        await self._broadcast_state()
        return result

    async def _human_turn(self, seat: int, human: HumanSeat, view: SeatView) -> Action:
        """Wait for the player, using the action clock and then their time bank."""
        player = human.player
        turn_done = human.begin_turn()
        scale = self.clock_scale
        start = self.now()
        bank_s = player.time_bank_s * scale if self.settings.time_bank_s > 0 else 0.0
        self._turn = Turn(seat, view, start + self.settings.action_time_s * scale, bank_s)
        await self._broadcast_state()
        try:
            await asyncio.wait({turn_done}, timeout=self.settings.action_time_s * scale)
            if not turn_done.done() and player.connected and self._turn.bank_s > 0:
                bank_start = self.now()
                self._turn.bank_deadline = bank_start + self._turn.bank_s
                await asyncio.wait({turn_done}, timeout=self._turn.bank_s)
                used = (self.now() - bank_start) / scale
                player.time_bank_s = max(0.0, player.time_bank_s - used)
            if turn_done.done():
                return turn_done.result()
            return legalize(view, Action.fold())  # out of time: check if possible, else fold
        finally:
            human.end_turn()
            self._turn = None

    async def _send_coaching(self, result: HandResult, moves: dict[int, list[tuple[SeatView, Action]]]) -> None:
        """Coach notes go privately to each player who asked, on their own decisions."""
        hand_id = result.hand_id
        for seat, decisions in moves.items():
            human = self.seats.get(seat)
            if not isinstance(human, HumanSeat) or not human.player.coach:
                continue
            rng = random.Random(self.rng.random())
            sims = min(self.bot_sims, COACH_SIMS)
            # A few dozen bot decisions: off the event loop so the table stays responsive.
            # Hindsight only on one board, against cards opponents showed down (public).
            shown = [c for s, c in result.shown_cards.items() if s != seat] if len(result.boards) <= 1 else []
            notes = await asyncio.to_thread(coach_hand, decisions, rng, sims, shown)
            await self._send(human.player, {"type": "coach", "hand_id": hand_id, "decisions": notes})

    # ---- insights: released only after the hand is over ----

    def _decision(self, seat: int, bot: Seat, view: SeatView, action: Action) -> dict[str, Any]:
        assert isinstance(bot, BotSeat)
        return {
            "seat": seat,
            "name": bot.name,
            "street": view.street,
            "action": {"kind": action.kind.value, "amount": action.amount},
            "pot": view.pot,
            **bot.last_trace,
        }

    def _insights(self, result: HandResult, decisions: list[dict[str, Any]]) -> dict[str, Any]:
        record = record_from_game(self.game, result, f"{self.id}-{result.hand_id}")
        self.stats.record(record)
        self.history.append(record)
        del self.history[:-MAX_HISTORY]
        if self.store is not None:
            try:
                self.store.add_hand(record)  # the history profiles are built from
            except Exception:  # a storage problem must not stop the game
                log.exception("could not save hand %s", record.hand_id)
        show = self.settings.show_bot_thinking
        bots = {}
        if show:
            for s in self.seats.values():
                if isinstance(s, BotSeat):
                    p, mood = s.personality, s.mood
                    bots[s.name] = {
                        "style": p.name,
                        "vpip_pct": round(p.vpip * 100, 1),
                        "pfr_pct": round(p.pfr * 100, 1),
                        "aggression": round(p.aggression, 2),
                        "bluff_pct": round(p.bluff_rate * 100, 1),
                        "cbet_pct": round(p.cbet * 100, 1),
                        "tilt_sensitivity": round(p.tilt_sensitivity, 2),
                        "tells": {k: round(v, 2) for k, v in p.tells.items()},
                        "mood": {
                            "tilt": round(mood.tilt, 2),
                            "confidence": round(mood.confidence, 2),
                            "events": mood.last_events,
                        },
                        "calibration": {
                            "vpip_offset": round(mood.calibration.vpip_offset, 3),
                            "pfr_offset": round(mood.calibration.pfr_offset, 3),
                            "hands": mood.calibration.hands,
                        },
                    }
        return {
            "type": "insights",
            "hand_id": result.hand_id,
            "decisions": decisions if show else [],
            "bots": bots,
            "stats": self.stats.summary(),
        }

    # ---- outbound ----

    def clock(self) -> dict[str, Any] | None:
        turn = self._turn
        if turn is None:
            return None
        t, scale = self.now(), self.clock_scale
        if turn.bank_deadline is None:
            action_left, bank_left = max(0.0, turn.action_deadline - t), turn.bank_s
        else:
            action_left, bank_left = 0.0, max(0.0, turn.bank_deadline - t)
        return {"seat": turn.seat, "action_left_s": round(action_left / scale, 2),
                "bank_left_s": round(bank_left / scale, 2)}

    def room_message(self) -> dict[str, Any]:
        reveal = self.settings.reveal_bots
        seats = []
        for seat, s in sorted(self.seats.items()):
            human = isinstance(s, HumanSeat)
            seats.append({
                "seat": seat,
                "name": s.name,
                "is_bot": (not human) if reveal else None,
                "away": human and not s.player.connected,
            })
        pending = [
            {"player_id": pid, "name": self.players[pid].name, "seat": seat, "buy_in": buy_in}
            for pid, (seat, buy_in) in self.pending.items()
        ]
        return {"type": "room", "room_id": self.id, "settings": asdict(self.settings),
                "status": self.status, "host_id": self.host_id, "seats": seats, "pending": pending,
                "bomb_next": self.bomb_next}

    async def _send(self, player: Player, message: dict[str, Any]) -> None:
        send = player.send
        if send is None:
            return
        try:
            await send(message)
        except Exception:  # a dead socket must not stop the room
            log.info("dropping connection of player %s", player.id)
            if player.send == send:
                player.send = None

    async def _send_state(self, player: Player) -> None:
        view = self.game.view_for_seat(player.seat)
        await self._send(player, {"type": "state", **view.to_dict(), "clock": self.clock(),
                                  "hints": self.hints_allowed(player), "run_twice_vote": self.vote_message(),
                                  "left_with": player.left_with})

    async def _broadcast_state(self) -> None:
        for player in list(self.players.values()):
            await self._send_state(player)
        ledger = {"type": "ledger", **self.game.ledger_summary()}
        if ledger != self._sent_ledger:  # chips came in or went out
            self._sent_ledger = ledger
            await self._broadcast(ledger)

    async def _broadcast(self, message: dict[str, Any]) -> None:
        for player in list(self.players.values()):
            await self._send(player, message)

    async def _broadcast_room(self) -> None:
        await self._broadcast(self.room_message())


class RoomManager:
    def __init__(
        self,
        rng: random.Random | None = None,
        new_id: Callable[[], str] = _short_id,
        **room_options: Any,
    ) -> None:
        self.rng = rng or random.Random()
        self.new_id = new_id
        self.room_options = room_options
        self.rooms: dict[str, Room] = {}

    async def create(self, settings: RoomSettings, bots: int) -> Room:
        settings.validate()
        if not 0 <= bots < settings.max_seats:
            raise RoomError("bad_bots", f"bots must be 0..{settings.max_seats - 1}")
        room_id = self.new_id()
        room = Room(room_id, settings, random.Random(self.rng.random()), **self.room_options)
        for seat in range(1, bots + 1):  # leave seat 0 for the host
            await room.add_bot(seat)
        self.rooms[room_id] = room
        room.start_loop()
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
