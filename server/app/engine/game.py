"""Game: a table of seats around a pokerkit state, one hand at a time.

The server is authoritative: seats send Actions, the game validates them, and every
outbound state is built by view_for_seat so no seat sees another's hole cards.
"""

import random
from dataclasses import dataclass, field

from pokerkit import Automation, Mode, NoLimitTexasHoldem, PotLimitOmahaHoldem, State
from pokerkit.state import ChipsPulling, ChipsPushing, HoleCardsShowingOrMucking

from .cards import Deck
from .hand_name import BestHand, best_hand, hand_rank
from .settings import RoomSettings
from .types import (
    Action,
    ActionKind,
    HandResult,
    IllegalAction,
    LoggedAction,
    PlayerView,
    PotResult,
    SeatView,
)

STREETS = ("preflop", "flop", "turn", "river")
class PotLimitOmaha5(PotLimitOmahaHoldem):
    hole_dealing_count = 5


class PotLimitOmaha6(PotLimitOmahaHoldem):
    hole_dealing_count = 6


VARIANTS = {"NLHE": NoLimitTexasHoldem, "PLO": PotLimitOmahaHoldem, "PLO5": PotLimitOmaha5, "PLO6": PotLimitOmaha6}

AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    # Run it twice is off (RoomSettings rejects it), so never wait for the choice.
    Automation.RUNOUT_COUNT_SELECTION,
    Automation.HOLE_CARDS_SHOWING_OR_MUCKING,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
)


@dataclass
class TableSeat:
    name: str
    stack: int
    is_bot: bool = False
    sitting_out: bool = False  # keeps the seat but is not dealt in


@dataclass
class _Hand:
    hand_id: int
    state: State
    order: list[int]  # pokerkit player index -> table seat
    holes: dict[int, tuple[str, ...]]
    deck: Deck
    start_stacks: dict[int, int]
    small_blind: int
    big_blind: int
    log: list[LoggedAction]
    variant: str = "NLHE"
    rabbit_hunting: bool = False
    rabbit: tuple[str, ...] = ()
    shown_by_choice: dict[int, tuple[str, ...]] = field(default_factory=dict)


class Game:
    def __init__(self, settings: RoomSettings, rng: random.Random) -> None:
        settings.validate()
        self.settings = settings
        self.rng = rng
        self.seats: dict[int, TableSeat] = {}
        self.button: int | None = None
        self.hand_count = 0
        self._hand: _Hand | None = None
        self._last_hand: _Hand | None = None  # shown as "complete" until the next deal
        self.last_result: HandResult | None = None

    # ---- table management (between hands) ----

    def sit(self, seat: int, name: str, stack: int | None = None, is_bot: bool = False) -> None:
        if not 0 <= seat < self.settings.max_seats:
            raise ValueError(f"seat {seat} does not exist")
        if seat in self.seats:
            raise ValueError(f"seat {seat} is taken")
        stack = self.settings.starting_stack if stack is None else stack
        if stack < 0:
            raise ValueError("stack cannot be negative")
        self.seats[seat] = TableSeat(name, stack, is_bot)

    def in_hand(self, seat: int) -> bool:
        """True if `seat` was dealt into the hand in progress."""
        return self._hand is not None and seat in self._hand.order

    def stand(self, seat: int) -> None:
        self._require_not_in_hand(seat)
        del self.seats[seat]

    def set_sitting_out(self, seat: int, sitting_out: bool) -> None:
        """A seat that sits out keeps its place and chips but is not dealt in."""
        self.seats[seat].sitting_out = sitting_out

    def set_stack(self, seat: int, amount: int) -> None:
        """Host override of a seat's chips, outside any hand that seat is in."""
        self._require_not_in_hand(seat)
        if amount < 0:
            raise ValueError("stack cannot be negative")
        self.seats[seat].stack = amount

    def rebuy(self, seat: int, amount: int) -> None:
        self._require_not_in_hand(seat)
        if not self.settings.allow_rebuy:
            raise ValueError("rebuys are off")
        if amount <= 0:
            raise ValueError("rebuy amount must be positive")
        self.seats[seat].stack += amount

    def total_chips(self) -> int:
        """Chips at the table, counting anything currently in the pot."""
        if self._hand is None:
            return sum(s.stack for s in self.seats.values())
        state = self._hand.state
        dealt = sum(state.stacks) + state.total_pot_amount
        sitting_out = sum(s.stack for seat, s in self.seats.items() if seat not in self._hand.order)
        return dealt + sitting_out

    # ---- hand lifecycle ----

    @property
    def hand_in_progress(self) -> bool:
        return self._hand is not None

    @property
    def to_act(self) -> int | None:
        if self._hand is None or self._hand.state.actor_index is None:
            return None
        return self._hand.order[self._hand.state.actor_index]

    def start_hand(self, deck: Deck | None = None) -> int:
        """Move the button, post blinds and deal. Returns the new hand id."""
        self._require_between_hands()
        self.settings.validate()
        eligible = sorted(seat for seat, s in self.seats.items() if s.stack > 0 and not s.sitting_out)
        if len(eligible) < 2:
            raise ValueError("need at least two players with chips")

        self.button = self._next_seat(self.button, eligible)
        # pokerkit order: clockwise from the button's left, button last.
        # (Heads-up, pokerkit itself makes the button post the small blind.)
        i = eligible.index(self.button)
        order = eligible[i + 1 :] + eligible[: i + 1]

        s = self.settings
        state = VARIANTS[s.variant].create_state(
            AUTOMATIONS,
            True,  # ante trimming
            s.ante,
            (s.small_blind, s.big_blind),
            s.big_blind,  # min bet
            tuple(self.seats[seat].stack for seat in order),
            len(order),
            mode=Mode.CASH_GAME,
        )
        deck = deck or Deck(self.rng)
        holes = {}
        for seat in order:
            cards = deck.hole_cards(seat, s.hole_cards)
            state.deal_hole("".join(cards))
            holes[seat] = tuple(cards)

        self.hand_count += 1
        self._hand = _Hand(
            hand_id=self.hand_count,
            state=state,
            order=order,
            holes=holes,
            deck=deck,
            start_stacks={seat: self.seats[seat].stack for seat in order},
            small_blind=s.small_blind,
            big_blind=s.big_blind,
            log=[],
            variant=s.variant,
            rabbit_hunting=s.rabbit_hunting,
        )
        self.last_result = None
        self._advance()
        return self.hand_count

    def act(self, seat: int, action: Action) -> None:
        """Validate and apply one seat's action. Raises IllegalAction if not allowed."""
        hand = self._hand
        if hand is None:
            raise IllegalAction("no hand in progress")
        if seat != self.to_act:
            raise IllegalAction(f"it is not seat {seat}'s turn")
        state = hand.state
        street = STREETS[state.street_index]
        legal = self._legal(state)
        kind = ActionKind(action.kind)
        # For bet sizing stats: the pot (with bets in front) and the bet to match, before acting.
        pot_before = state.total_pot_amount
        facing = max(state.bets)
        mine = state.bets[state.actor_index]
        if kind not in legal.kinds:
            raise IllegalAction(f"{kind} is not legal now; legal: {[str(k) for k in legal.kinds]}")

        if kind is ActionKind.ALL_IN:
            if legal.max_raise is not None:
                kind, amount = ActionKind.ALL_IN, legal.max_raise
                state.complete_bet_or_raise_to(amount)
            else:  # calling puts this player all in; log it as the call it is
                kind, amount = ActionKind.CALL, state.checking_or_calling_amount
                state.check_or_call()
        elif kind in (ActionKind.BET, ActionKind.RAISE):
            amount = action.amount
            assert legal.min_raise is not None and legal.max_raise is not None
            if not legal.min_raise <= amount <= legal.max_raise:
                raise IllegalAction(
                    f"{kind} to {amount} is outside {legal.min_raise}..{legal.max_raise}"
                )
            state.complete_bet_or_raise_to(amount)
        elif kind is ActionKind.CALL:
            amount = state.checking_or_calling_amount
            state.check_or_call()
        elif kind is ActionKind.CHECK:
            amount = 0
            state.check_or_call()
        else:
            amount = 0
            state.fold()

        fraction = None
        if kind in (ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN) and amount > facing:
            # The raise on top of the bet faced, as a share of the pot after calling it.
            fraction = round((amount - facing) / max(1, pot_before + facing - mine), 2)
        hand.log.append(LoggedAction(street, seat, kind, amount, fraction))
        self._advance()

    # ---- views ----

    def view_for_seat(self, seat: int | None) -> SeatView:
        """Everything `seat` may know, and nothing more. seat=None is a spectator.

        Between hands this shows the last hand as "complete" (board, shown cards,
        the seat's own cards) with current table stacks, until the next deal.
        """
        hand = self._hand or self._last_hand
        if hand is None:
            return self._idle_view(seat)
        complete = self._hand is None
        state = hand.state
        index = {s: i for i, s in enumerate(hand.order)}
        # pokerkit marks mucked losers as folded too, so after the hand use our log.
        folded = {a.seat for a in hand.log if a.kind is ActionKind.FOLD}

        players = []
        for s, ts in sorted(self.seats.items()):
            if s in index and complete:
                stack, bet = ts.stack, 0
                status = "folded" if s in folded else "active"
            elif s in index:
                i = index[s]
                stack, bet = state.stacks[i], state.bets[i]
                if not state.statuses[i]:
                    status = "folded"
                elif stack == 0:
                    status = "all_in"
                else:
                    status = "active"
            else:
                stack, bet, status = ts.stack, 0, "out"
            players.append(PlayerView(s, ts.name, stack, bet, status, self._bot_flag(ts)))

        my_turn = seat is not None and seat == self.to_act
        legal = self._legal(state) if my_turn else _Legal((), 0, None, None)
        pots = [p.amount for p in state.pots]
        mine = seat in index
        my_cards = hand.holes[seat] if mine and seat in self.seats else ()
        board = self._board(state)
        folded_hand, verdict = (None, None)
        if complete and seat in folded and my_cards:
            folded_hand, verdict = self._what_if(hand, my_cards, board)
        return SeatView(
            hand_id=hand.hand_id,
            variant=hand.variant,
            street="complete" if complete else STREETS[state.street_index],
            board=board,
            pot=state.total_pot_amount,
            side_pots=tuple(pots[1:]),
            button=self.button,
            small_blind=hand.small_blind,
            big_blind=hand.big_blind,
            my_seat=seat,
            my_hole_cards=my_cards,
            my_stack=(
                state.stacks[index[seat]]
                if mine and not complete
                else (self.seats[seat].stack if seat in self.seats else 0)
            ),
            players=tuple(players),
            to_act=self.to_act,
            legal_actions=legal.kinds,
            to_call=legal.to_call,
            min_raise=legal.min_raise,
            max_raise=legal.max_raise,
            action_log_this_hand=tuple(hand.log),
            shown_cards_at_showdown=self._shown_cards(hand),
            rabbit_cards=hand.rabbit if complete else (),
            my_best_hand=best_hand(my_cards, board),
            my_folded_hand=folded_hand,
            my_fold_verdict=verdict,
            shown_by_choice=dict(hand.shown_by_choice),
        )

    def show_cards(self, seat: int, cards: tuple[str, ...]) -> None:
        """After a hand, `seat` shows some or all of its hole cards to the table."""
        hand = self._last_hand
        if self._hand is not None or hand is None:
            raise IllegalAction("cards can be shown only between hands")
        mine = hand.holes.get(seat)
        if not mine:
            raise IllegalAction("you weren't dealt in last hand")
        if not cards or not set(cards) <= set(mine) or len(set(cards)) != len(cards):
            raise IllegalAction("you can only show your own cards")
        if seat in self._shown_cards(hand):
            raise IllegalAction("your cards were already shown at showdown")
        # Keep the hole cards' order, and add to anything shown already.
        shown = set(cards) | set(hand.shown_by_choice.get(seat, ()))
        hand.shown_by_choice[seat] = tuple(c for c in mine if c in shown)

    # ---- internals ----

    def _require_between_hands(self) -> None:
        if self._hand is not None:
            raise ValueError("not allowed during a hand")

    def _require_not_in_hand(self, seat: int) -> None:
        if seat not in self.seats:
            raise ValueError(f"seat {seat} is empty")
        if self.in_hand(seat):
            raise ValueError("not allowed while this seat is in a hand")

    @staticmethod
    def _next_seat(current: int | None, eligible: list[int]) -> int:
        if current is None:
            return eligible[0]
        return next((s for s in eligible if s > current), eligible[0])

    def _bot_flag(self, ts: TableSeat) -> bool | None:
        return ts.is_bot if self.settings.reveal_bots else None

    @staticmethod
    def _board(state: State) -> tuple[str, ...]:
        return tuple(repr(c) for cards in state.board_cards for c in cards)

    def _legal(self, state: State) -> "_Legal":
        if state.actor_index is None:
            return _Legal((), 0, None, None)
        kinds = []
        to_call = state.checking_or_calling_amount or 0
        stack = state.stacks[state.actor_index]
        if to_call:
            kinds += [ActionKind.FOLD, ActionKind.CALL]
        else:
            kinds.append(ActionKind.CHECK)
        lo = hi = None
        if state.can_complete_bet_or_raise_to():
            hi = state.max_completion_betting_or_raising_to_amount
            lo = min(state.min_completion_betting_or_raising_to_amount, hi)
            kinds.append(ActionKind.RAISE if max(state.bets) else ActionKind.BET)
            kinds.append(ActionKind.ALL_IN)
        elif to_call and to_call >= stack:
            kinds.append(ActionKind.ALL_IN)
        return _Legal(tuple(kinds), to_call, lo, hi)

    def _advance(self) -> None:
        """Deal any board cards pokerkit is waiting for, and finish the hand if it is over."""
        hand = self._hand
        assert hand is not None
        state = hand.state
        while state.status and state.actor_index is None:
            if state.can_burn_card():
                hand.deck.burn()
                state.burn_card("??")
            elif state.can_deal_board():
                n = state.street.board_dealing_count
                state.deal_board("".join(hand.deck.board(n)))
            else:
                raise RuntimeError("pokerkit is waiting on an operation the game does not handle")
        if not state.status:
            self._finish()

    def _finish(self) -> None:
        hand = self._hand
        assert hand is not None
        state = hand.state
        won: dict[int, int] = {}
        pulled: dict[int, int] = {}
        pots = []
        for op in state.operations:
            if isinstance(op, ChipsPushing):
                winners = {hand.order[i]: a for i, a in enumerate(op.amounts) if a}
                pots.append(PotResult(sum(op.amounts), winners))
                for seat, amount in winners.items():
                    won[seat] = won.get(seat, 0) + amount
            elif isinstance(op, ChipsPulling):
                seat = hand.order[op.player_index]
                pulled[seat] = pulled.get(seat, 0) + op.amount
        # pokerkit hands back uncalled bets with the winnings; split them out.
        returned = {s: pulled[s] - won.get(s, 0) for s in pulled if pulled[s] > won.get(s, 0)}
        net = {}
        for i, seat in enumerate(hand.order):
            self.seats[seat].stack = state.stacks[i]
            net[seat] = state.stacks[i] - hand.start_stacks[seat]
        if hand.rabbit_hunting:
            hand.rabbit = self._rabbit(hand)
        self.last_result = HandResult(
            hand_id=hand.hand_id,
            board=self._board(state),
            pots=tuple(pots),
            won=won,
            returned=returned,
            net=net,
            shown_cards=self._shown_cards(hand),
            rabbit_cards=hand.rabbit,
            hand_names={
                seat: best_hand(cards, self._board(state)).name
                for seat, cards in self._shown_cards(hand).items()
            },
        )
        self._last_hand = hand
        self._hand = None

    def _what_if(self, hand: _Hand, cards: tuple[str, ...], board: tuple[str, ...]) -> tuple[BestHand | None, str | None]:
        """What my folded cards would have made, from public cards only (run-out and shows)."""
        runout = board + hand.rabbit
        if len(runout) < 3:
            return None, None
        made = best_hand(cards, runout)
        shown = self._shown_cards(hand)
        winners = {s for s, chips in (self.last_result.won.items() if self.last_result else ()) if chips > 0}
        shown_winners = [shown[s] for s in winners if s in shown]
        if len(runout) < 5 or not shown_winners:
            return made, None  # nobody showed a winning hand to compare against
        mine, best = hand_rank(cards, runout), min(hand_rank(c, runout) for c in shown_winners)
        return made, "won" if mine < best else "split" if mine == best else "lost"

    def _rabbit(self, hand: _Hand) -> tuple[str, ...]:
        """The board cards that would have come, dealt the same way (burn, then deal)."""
        dealt = len(self._board(hand.state))
        cards: list[str] = []
        for street_cards in (3, 1, 1):
            if dealt >= street_cards:
                dealt -= street_cards
                continue
            hand.deck.burn()
            cards += hand.deck.board(street_cards)
            dealt = 0
        return tuple(cards)

    @staticmethod
    def _shown_cards(hand: _Hand) -> dict[int, tuple[str, ...]]:
        shown = {}
        for op in hand.state.operations:
            if isinstance(op, HoleCardsShowingOrMucking) and op.hole_cards:
                shown[hand.order[op.player_index]] = tuple(repr(c) for c in op.hole_cards)
        return shown

    def _idle_view(self, seat: int | None) -> SeatView:
        """Before the first hand."""
        players = tuple(
            PlayerView(s, ts.name, ts.stack, 0, "out", self._bot_flag(ts))
            for s, ts in sorted(self.seats.items())
        )
        return SeatView(
            hand_id=0,
            variant=self.settings.variant,
            street="waiting",
            board=(),
            pot=0,
            side_pots=(),
            button=self.button,
            small_blind=self.settings.small_blind,
            big_blind=self.settings.big_blind,
            my_seat=seat,
            my_hole_cards=(),
            my_stack=self.seats[seat].stack if seat in self.seats else 0,
            players=players,
            to_act=None,
            legal_actions=(),
            to_call=0,
            min_raise=None,
            max_raise=None,
            action_log_this_hand=(),
        )


@dataclass(frozen=True)
class _Legal:
    kinds: tuple[ActionKind, ...]
    to_call: int
    min_raise: int | None
    max_raise: int | None
