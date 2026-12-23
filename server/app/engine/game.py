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
from .settings import HOLE_CARDS, RoomSettings, max_players
from .types import (
    Action,
    ActionKind,
    HandResult,
    IllegalAction,
    LoggedAction,
    PlayerView,
    PotResult,
    SeatView,
    SidePayment,
)

STREETS = ("preflop", "flop", "turn", "river")
class PotLimitOmaha5(PotLimitOmahaHoldem):
    hole_dealing_count = 5


class PotLimitOmaha6(PotLimitOmahaHoldem):
    hole_dealing_count = 6


VARIANTS = {"NLHE": NoLimitTexasHoldem, "PLO": PotLimitOmahaHoldem, "PLO5": PotLimitOmaha5, "PLO6": PotLimitOmaha6}
_FEWER_CARDS = {"PLO6": "PLO5", "PLO5": "PLO"}


def _fitting_variant(variant: str, players: int, boards: int) -> str:
    """`variant`, or the Omaha with fewer hole cards whose deal fits the deck (PLO5 -> PLO)."""
    while players > max_players(variant, boards) and variant in _FEWER_CARDS:
        variant = _FEWER_CARDS[variant]
    return variant

RUN_TWICE_AUTOMATIONS = (
    Automation.ANTE_POSTING,
    Automation.BET_COLLECTION,
    Automation.BLIND_OR_STRADDLE_POSTING,
    Automation.HOLE_CARDS_SHOWING_OR_MUCKING,
    Automation.HAND_KILLING,
    Automation.CHIPS_PUSHING,
    Automation.CHIPS_PULLING,
)
# With run it twice off, never wait for the all-in players' choice of runouts.
AUTOMATIONS = RUN_TWICE_AUTOMATIONS + (Automation.RUNOUT_COUNT_SELECTION,)


@dataclass
class TableSeat:
    name: str
    stack: int
    is_bot: bool = False
    sitting_out: bool = False  # keeps the seat but is not dealt in
    run_twice: bool = True  # agrees to run it twice when all in (if the room allows it)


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
    straddle: int = 0  # posted by order[2] when on
    bomb_pot: int = 0  # what each player posted, when this hand is a bomb pot
    boards: int = 1  # dealt boards (2 for a double-board bomb pot)
    variant: str = "NLHE"
    rabbit_hunting: bool = False
    rabbit: tuple[str, ...] = ()
    shown_by_choice: dict[int, tuple[str, ...]] = field(default_factory=dict)
    seven_deuce: int = 0  # the 7-2 bounty each other player pays (0: off)
    nit_bounty: int = 0  # what the last nit pays each winner (0: nit game off)
    firetruck: int = 0  # what everyone pays a player on their third win in a row (0: off)
    side_payments: list[SidePayment] = field(default_factory=list)


@dataclass
class LedgerLine:
    """One person's chips in and out of the table, by name (they may change seats)."""

    name: str
    bought_in: int = 0  # buy-ins, rebuys and host stack changes
    cashed_out: int = 0  # chips taken away when standing up


@dataclass
class _NitRound:
    """Nit game: everyone holds a nit until they win a pot."""

    holders: set[int] = field(default_factory=set)
    winners: list[int] = field(default_factory=list)  # in the order they won
    seen: set[int] = field(default_factory=set)


def settle_up(nets: dict[str, int]) -> list[dict]:
    """The fewest simple payments that square everyone up: biggest loser pays biggest winner."""
    owe = sorted(([n, -v] for n, v in nets.items() if v < 0), key=lambda x: -x[1])
    due = sorted(([n, v] for n, v in nets.items() if v > 0), key=lambda x: -x[1])
    transfers, i, j = [], 0, 0
    while i < len(owe) and j < len(due):
        amount = min(owe[i][1], due[j][1])
        transfers.append({"from": owe[i][0], "to": due[j][0], "amount": amount})
        owe[i][1] -= amount
        due[j][1] -= amount
        i += owe[i][1] == 0
        j += due[j][1] == 0
    return transfers


def is_seven_deuce(cards: tuple[str, ...]) -> bool:
    return len(cards) == 2 and sorted(c[0] for c in cards) == ["2", "7"]


class Game:
    def __init__(self, settings: RoomSettings, rng: random.Random) -> None:
        settings.validate()
        self.settings = settings
        self.rng = rng
        self.seats: dict[int, TableSeat] = {}
        self.button: int | None = None
        self.hand_count = 0
        # Stop before dealing each street (the room pauses there): street_pending is
        # True until deal_next_street(). All-in runouts then come a street at a time.
        self.step_streets = False
        self._street_pending = False
        # Ask before running it twice: the hand waits (runout_voters) until decide_runouts().
        # Off, each seat's standing choice (set_run_twice) answers at once.
        self.ask_runouts = False
        self._runout_voters: tuple[int, ...] = ()
        self._hand: _Hand | None = None
        self._last_hand: _Hand | None = None  # shown as "complete" until the next deal
        self.last_result: HandResult | None = None
        self.nit_round: _NitRound | None = None
        self.win_streaks: dict[int, int] = {}  # firetruck: pots won in a row, by seat
        self.ledger: dict[str, LedgerLine] = {}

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
        self._ledger(seat).bought_in += stack

    def in_hand(self, seat: int) -> bool:
        """True if `seat` was dealt into the hand in progress."""
        return self._hand is not None and seat in self._hand.order

    def stand(self, seat: int) -> None:
        self._require_not_in_hand(seat)
        self._ledger(seat).cashed_out += self.seats[seat].stack
        del self.seats[seat]
        self.win_streaks.pop(seat, None)
        if self.nit_round is not None:  # a player who leaves is out of the nit game
            self.nit_round.holders.discard(seat)
            self.nit_round.seen.discard(seat)
            self.nit_round.winners = [s for s in self.nit_round.winners if s != seat]

    def set_sitting_out(self, seat: int, sitting_out: bool) -> None:
        """A seat that sits out keeps its place and chips but is not dealt in."""
        self.seats[seat].sitting_out = sitting_out

    def set_stack(self, seat: int, amount: int) -> None:
        """Host override of a seat's chips, outside any hand that seat is in."""
        self._require_not_in_hand(seat)
        if amount < 0:
            raise ValueError("stack cannot be negative")
        self._ledger(seat).bought_in += amount - self.seats[seat].stack
        self.seats[seat].stack = amount

    def rebuy(self, seat: int, amount: int) -> None:
        self._require_not_in_hand(seat)
        if not self.settings.allow_rebuy:
            raise ValueError("rebuys are off")
        if amount <= 0:
            raise ValueError("rebuy amount must be positive")
        self.seats[seat].stack += amount
        self._ledger(seat).bought_in += amount

    def _ledger(self, seat: int) -> LedgerLine:
        name = self.seats[seat].name
        return self.ledger.setdefault(name, LedgerLine(name))

    def ledger_summary(self) -> dict:
        """Each person's buy-ins, cash-outs, chips on the table and net, plus who pays whom."""
        on_table = {ts.name: ts.stack for ts in self.seats.values()}
        if self._hand is not None:  # mid-hand: count chips in the pot as their owners'
            for seat in self._hand.order:
                on_table[self.seats[seat].name] = self._hand.start_stacks[seat]
        rows = []
        for line in self.ledger.values():
            stack = on_table.get(line.name, 0)
            rows.append({
                "name": line.name,
                "bought_in": line.bought_in,
                "cashed_out": line.cashed_out,
                "stack": stack,
                "seated": line.name in on_table,
                "net": stack + line.cashed_out - line.bought_in,
            })
        return {"players": rows, "transfers": settle_up({r["name"]: r["net"] for r in rows})}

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
    def runout_voters(self) -> tuple[int, ...]:
        """Everyone is all in (or covered) and run it twice is possible: these seats choose."""
        return self._runout_voters

    def decide_runouts(self, votes: dict[int, bool]) -> bool:
        """Run it twice only if every voter said yes. Returns whether it runs twice."""
        hand = self._hand
        if hand is None or not self._runout_voters:
            raise IllegalAction("no run it twice choice is waiting")
        twice = all(votes.get(seat, False) for seat in self._runout_voters)
        self._runout_voters = ()
        self._select_runouts(hand, 2 if twice else 1)
        self._advance()
        return twice

    def _select_runouts(self, hand: "_Hand", count: int) -> None:
        state = hand.state
        while state.can_select_runout_count():
            # Leave player_index out: pokerkit 0.6 passes it on as the runout count.
            state.select_runout_count(count)

    @property
    def street_pending(self) -> bool:
        """Betting on this street is over and the next street's cards wait to be dealt."""
        return self._street_pending

    def deal_next_street(self) -> None:
        """Deal the waiting street; the hand goes on (or stops before the next one)."""
        if not self._street_pending:
            raise IllegalAction("no street is waiting to be dealt")
        self._advance(deal=True)

    @property
    def to_act(self) -> int | None:
        if self._hand is None or self._hand.state.actor_index is None:
            return None
        return self._hand.order[self._hand.state.actor_index]

    def start_hand(self, deck: Deck | None = None, bomb_pot: bool = False) -> int:
        """Move the button, post blinds and deal. Returns the new hand id.

        bomb_pot: make this hand a bomb pot whatever the schedule (the host called one).
        """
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
        n = s.bomb_pot_every_n
        bomb = bomb_pot or bool(n and (self.hand_count + 1) % n == 0)
        variant, boards, ante = s.variant, 1, s.ante
        # A straddle: the player after the big blind posts two big blinds and acts last
        # preflop. Only with three or more dealt in (heads-up there's nobody after the BB).
        straddle = 2 * s.big_blind if s.straddle and len(order) >= 3 and not bomb else 0
        blinds = (s.small_blind, s.big_blind, straddle) if straddle else (s.small_blind, s.big_blind)
        if bomb:  # everyone posts the same, there are no blinds, and play starts on the flop
            boards = 2 if s.bomb_pot_double_board else 1
            variant = _fitting_variant(s.bomb_pot_variant or s.variant, len(order), boards)
            ante, blinds = s.bomb_pot_bb * s.big_blind, (0, 0)
        run_twice = s.run_it_twice and boards == 1
        state = VARIANTS[variant].create_state(
            RUN_TWICE_AUTOMATIONS if run_twice else AUTOMATIONS,
            True,  # ante trimming
            ante,
            blinds,
            s.big_blind,  # min bet
            tuple(self.seats[seat].stack for seat in order),
            len(order),
            mode=Mode.CASH_GAME,
            starting_board_count=boards,
        )
        deck = deck or Deck(self.rng)
        holes = {}
        for seat in order:
            cards = deck.hole_cards(seat, HOLE_CARDS[variant])
            state.deal_hole("".join(cards))
            holes[seat] = tuple(cards)
        if bomb:  # no preflop betting: everyone checks through to the flop
            while state.street_index == 0 and state.actor_index is not None:
                state.check_or_call()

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
            straddle=straddle,
            bomb_pot=ante if bomb else 0,
            boards=boards,
            log=[],
            variant=variant,
            rabbit_hunting=s.rabbit_hunting,
            seven_deuce=s.seven_deuce_bb * s.big_blind if s.seven_deuce else 0,
            nit_bounty=s.nit_game_bb * s.big_blind if s.nit_game else 0,
            firetruck=s.firetruck_bb * s.big_blind if s.firetruck else 0,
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
        boards = self._boards(state)
        board = boards[0]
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
            straddle=hand.straddle,
            straddle_seat=hand.order[2] if hand.straddle else None,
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
            boards=boards,
            my_best_hands=tuple(best_hand(my_cards, b) for b in boards),
            bomb_pot=hand.bomb_pot,
            side_payments=tuple(hand.side_payments),
            nit_holders=tuple(sorted(self.nit_round.holders)) if self.nit_round else (),
            win_streaks={s: n for s, n in self.win_streaks.items() if n},
            run_twice=self.settings.run_it_twice,
            my_folded_hand=folded_hand,
            my_fold_verdict=verdict,
            shown_by_choice=dict(hand.shown_by_choice),
        )

    def set_run_twice(self, seat: int, on: bool) -> None:
        """Whether `seat` agrees to run it twice when all in. Takes effect at the next all-in."""
        self.seats[seat].run_twice = on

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
        # 7-2 game: a pot won without a showdown is claimed by showing the 7-2.
        won = self.last_result.won.get(seat, 0) if self.last_result else 0
        if hand.seven_deuce and won > 0 and is_seven_deuce(hand.shown_by_choice[seat]):
            self._pay_seven_deuce(hand, seat)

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
        """The first board (the only one, unless there are two boards or two runouts)."""
        return Game._boards(state)[0]

    @staticmethod
    def _boards(state: State) -> tuple[tuple[str, ...], ...]:
        if not state.board_cards:
            return ((),) * max(1, state.board_count)
        return tuple(tuple(repr(c) for c in state.get_board_cards(i)) for i in state.board_indices)

    @staticmethod
    def _room_for_second_runout(hand: _Hand) -> bool:
        """Can the deck deal the rest of the board (and burns) twice over?"""
        dealt = len(Game._board(hand.state))
        streets_left = {0: 3, 3: 2, 4: 1}.get(dealt, 0)
        cards = (5 - dealt) + streets_left  # board cards plus one burn per street
        return hand.deck.remaining() >= 2 * cards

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
            straddle = self._hand.straddle if self._hand else 0
            if straddle and state.street_index == 0 and max(state.bets) == straddle:
                lo = min(2 * straddle, hi)  # the straddle is the big blind: raise at least its size
            kinds.append(ActionKind.RAISE if max(state.bets) else ActionKind.BET)
            # Only when the biggest raise is the whole stack: in pot limit it's usually the pot.
            if hi >= stack + state.bets[state.actor_index]:
                kinds.append(ActionKind.ALL_IN)
        elif to_call and to_call >= stack:
            kinds.append(ActionKind.ALL_IN)
        return _Legal(tuple(kinds), to_call, lo, hi)

    def _advance(self, deal: bool = False) -> None:
        """Deal any board cards pokerkit is waiting for, and finish the hand if it is over.
        With step_streets, stop before each street unless `deal` allows one."""
        hand = self._hand
        assert hand is not None
        state = hand.state
        self._street_pending = False
        while state.status and state.actor_index is None:
            if state.can_select_runout_count():
                # Two runouts only if every player left agrees and the deck can deal them.
                voters = tuple(hand.order[i] for i in state.runout_count_selector_indices)
                if not self._room_for_second_runout(hand):
                    self._select_runouts(hand, 1)
                elif self.ask_runouts:
                    self._runout_voters = voters
                    return
                else:
                    twice = all(self.seats[s].run_twice for s in voters)
                    self._select_runouts(hand, 2 if twice else 1)
            elif state.can_burn_card():
                hand.deck.burn()
                state.burn_card("??")
            elif state.can_deal_board():
                if self.step_streets and not deal:
                    self._street_pending = True
                    return
                deal = False  # one street per allowance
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
                pots.append(PotResult(sum(op.amounts), winners, op.board_index))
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
        boards = self._boards(state)
        if hand.rabbit_hunting and len(boards) == 1:
            hand.rabbit = self._rabbit(hand)
        shown = self._shown_cards(hand)
        self.last_result = HandResult(
            hand_id=hand.hand_id,
            board=boards[0],
            pots=tuple(pots),
            won=won,
            returned=returned,
            net=net,
            shown_cards=self._shown_cards(hand),
            rabbit_cards=hand.rabbit,
            hand_names={seat: best_hand(cards, boards[0]).name for seat, cards in shown.items()},
            boards=boards,
            hand_names_by_board=tuple(
                {seat: best_hand(cards, board).name for seat, cards in shown.items()} for board in boards
            ),
            bomb_pot=hand.bomb_pot,
        )
        self._last_hand = hand
        self._hand = None
        self._settle_side_games(hand, won, shown)

    # ---- side games ----

    def _settle_side_games(self, hand: _Hand, won: dict[int, int], shown: dict[int, tuple[str, ...]]) -> None:
        winners = [seat for seat in hand.order if won.get(seat, 0) > 0]
        for seat in winners:
            if hand.seven_deuce and is_seven_deuce(shown.get(seat, ())):
                self._pay_seven_deuce(hand, seat)
        self._settle_firetruck(hand, winners)
        if not hand.nit_bounty:
            self.nit_round = None  # the nit game is off: any round in play is dropped
            return
        r = self.nit_round or _NitRound()
        for seat in hand.order:  # newcomers join the round holding a nit
            if seat not in r.seen:
                r.seen.add(seat)
                r.holders.add(seat)
        for seat in winners:
            if seat in r.holders:
                r.holders.discard(seat)
                r.winners.append(seat)
        self.nit_round = r
        if len(r.holders) == 1 and r.winners:  # the last nit pays every winner
            (payer,) = r.holders
            for payee in r.winners:
                if payee in self.seats:
                    self._pay(hand, "nit", payer, payee, hand.nit_bounty)
            self.nit_round = None
        elif not r.holders:  # everyone left won at once: nobody pays
            self.nit_round = None

    def _settle_firetruck(self, hand: _Hand, winners: list[int]) -> None:
        """Three pots won in a row (hands dealt in; sitting out doesn't break it) pays a bounty."""
        if not hand.firetruck:
            self.win_streaks.clear()
            return
        for seat in hand.order:
            self.win_streaks[seat] = self.win_streaks.get(seat, 0) + 1 if seat in winners else 0
        for seat in winners:
            if self.win_streaks[seat] >= 3:
                for payer in hand.order:
                    if payer != seat:
                        self._pay(hand, "firetruck", payer, seat, hand.firetruck)
                self.win_streaks[seat] = 0  # paid: the count starts again

    def _pay_seven_deuce(self, hand: _Hand, winner: int) -> None:
        if any(p.game == "seven_deuce" and p.payee == winner for p in hand.side_payments):
            return  # already collected for this hand
        for seat in hand.order:
            if seat != winner and seat in self.seats:
                self._pay(hand, "seven_deuce", seat, winner, hand.seven_deuce)

    def _pay(self, hand: _Hand, game: str, payer: int, payee: int, amount: int) -> None:
        """Move up to `amount` (what the payer has) between two seats, between hands."""
        if payer not in self.seats or payee not in self.seats:
            return
        amount = min(amount, self.seats[payer].stack)
        if amount <= 0:
            return
        self.seats[payer].stack -= amount
        self.seats[payee].stack += amount
        hand.side_payments.append(SidePayment(game, payer, payee, amount))

    def _what_if(self, hand: _Hand, cards: tuple[str, ...], board: tuple[str, ...]) -> tuple[BestHand | None, str | None]:
        """What my folded cards would have made, from public cards only (run-out and shows)."""
        runout = board + hand.rabbit
        if len(runout) < 3 or len(self._boards(hand.state)) > 1:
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
