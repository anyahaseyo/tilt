"""Values exchanged between the game and its seats.

A SeatView is the ONLY thing a seat ever receives (CLAUDE.md rule 2).
"""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from .hand_name import BestHand


class ActionKind(StrEnum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"
    ALL_IN = "all_in"


@dataclass(frozen=True)
class Action:
    """A seat's intent. For bet and raise, amount is the total to bet or raise TO this street."""

    kind: ActionKind
    amount: int = 0

    @classmethod
    def fold(cls) -> "Action":
        return cls(ActionKind.FOLD)

    @classmethod
    def check(cls) -> "Action":
        return cls(ActionKind.CHECK)

    @classmethod
    def call(cls) -> "Action":
        return cls(ActionKind.CALL)

    @classmethod
    def bet(cls, to: int) -> "Action":
        return cls(ActionKind.BET, to)

    @classmethod
    def raise_to(cls, to: int) -> "Action":
        return cls(ActionKind.RAISE, to)

    @classmethod
    def all_in(cls) -> "Action":
        return cls(ActionKind.ALL_IN)


class IllegalAction(ValueError):
    """The action is not allowed for this seat right now."""


@dataclass(frozen=True)
class LoggedAction:
    """A public record of one action. amount: chips added for a call, the total TO for bet/raise/all-in."""

    street: str
    seat: int
    kind: ActionKind
    amount: int
    pot_fraction: float | None = None  # a bet or raise's size as a share of the pot


@dataclass(frozen=True)
class SidePayment:
    """Chips moved between hands by a side game."""

    game: str  # "seven_deuce", "nit" or "firetruck"
    payer: int
    payee: int
    amount: int


@dataclass(frozen=True)
class PlayerView:
    seat: int
    name: str
    stack: int
    bet_this_street: int
    status: str  # "active", "folded", "all_in", "out" (not dealt in)
    is_bot: bool | None  # None unless the room reveals bots


@dataclass(frozen=True)
class SeatView:
    hand_id: int
    variant: str  # "NLHE", "PLO", "PLO5" or "PLO6"; tells clients how many hole cards to draw
    street: str  # "preflop", "flop", "turn", "river", "complete" (until the next deal), or "waiting" (before the first hand)
    board: tuple[str, ...]
    pot: int  # everything in the middle, including this street's bets
    side_pots: tuple[int, ...]  # collected pots after the main pot
    button: int | None
    small_blind: int
    big_blind: int
    my_seat: int | None
    my_hole_cards: tuple[str, ...]
    my_stack: int
    players: tuple[PlayerView, ...]
    to_act: int | None
    legal_actions: tuple[ActionKind, ...]  # empty unless it is my turn
    to_call: int  # chips I must add to call
    min_raise: int | None  # smallest legal bet/raise TO amount
    max_raise: int | None  # largest legal bet/raise TO amount (all-in)
    action_log_this_hand: tuple[LoggedAction, ...]
    shown_cards_at_showdown: dict[int, tuple[str, ...]] = field(default_factory=dict)
    rabbit_cards: tuple[str, ...] = ()  # after a hand that ended early, if the room hunts rabbits
    my_best_hand: BestHand | None = None  # from my own hole cards and the board only
    # After a hand I folded: the best hand my cards make with the whole run-out (the board
    # plus any rabbit cards), and, when the board was complete and someone won at
    # showdown, whether it would have beaten the winning hand ("won", "split" or "lost").
    boards: tuple[tuple[str, ...], ...] = ()  # all boards; `board` is the first
    my_best_hands: tuple[BestHand | None, ...] = ()  # one per board
    bomb_pot: int = 0  # what each player posted, when this hand is a bomb pot
    side_payments: tuple[SidePayment, ...] = ()  # side-game payments after this hand
    nit_holders: tuple[int, ...] = ()  # nit game: seats that haven't won a pot this round
    win_streaks: dict[int, int] = field(default_factory=dict)  # firetruck: pots won in a row, by seat
    run_twice: bool = False  # the room runs it twice when every all-in player agrees
    straddle: int = 0  # the straddle posted this hand (0: none)
    straddle_seat: int | None = None
    my_folded_hand: BestHand | None = None
    my_fold_verdict: str | None = None
    # Cards players chose to show after the hand (seat -> cards; may be just one card).
    shown_by_choice: dict[int, tuple[str, ...]] = field(default_factory=dict)

    def player(self, seat: int) -> PlayerView:
        return next(p for p in self.players if p.seat == seat)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PotResult:
    amount: int
    winners: dict[int, int]  # seat -> share of this pot
    board: int | None = None  # which board this share was won on, when there are two


@dataclass(frozen=True)
class HandResult:
    hand_id: int
    board: tuple[str, ...]
    pots: tuple[PotResult, ...]  # main pot first, then side pots
    won: dict[int, int]  # seat -> chips won from the pots
    returned: dict[int, int]  # seat -> uncalled bet given back
    net: dict[int, int]  # seat -> stack change over the hand
    shown_cards: dict[int, tuple[str, ...]]
    rabbit_cards: tuple[str, ...] = ()
    hand_names: dict[int, str] = field(default_factory=dict)  # seat -> best hand, for shown cards
    boards: tuple[tuple[str, ...], ...] = ()  # every board (two for double boards or runouts)
    hand_names_by_board: tuple[dict[int, str], ...] = ()
    bomb_pot: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
