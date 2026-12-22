"""One finished hand in a source-neutral form, for stats and profiles.

Hands played in a Tilt room and hands imported from other sites both become HandRecords.
Players are keyed by name, since stats follow a person across seats and sessions. A
record holds only what everyone at the table saw: the actions, the board, the cards
shown at showdown and the chip results. Never a mucked hand.
"""

from dataclasses import asdict, dataclass, field

from app.engine.game import Game
from app.engine.types import HandResult


@dataclass(frozen=True)
class RecordedAction:
    street: str  # preflop, flop, turn, river
    player: str
    kind: str  # fold, check, call, bet, raise, all_in
    amount: int  # chips added for a call; the total "to" for bet/raise/all-in
    pot_fraction: float | None = None  # bet/raise size as a share of the pot


@dataclass
class HandRecord:
    source: str  # "tilt" or an import such as "pokernow"
    hand_id: str
    variant: str
    big_blind: int
    players: list[str]  # dealt in
    actions: list[RecordedAction]
    board: list[str] = field(default_factory=list)
    shown: dict[str, list[str]] = field(default_factory=dict)
    won: dict[str, int] = field(default_factory=dict)
    net: dict[str, int] = field(default_factory=dict)
    bomb_pot: bool = False  # no preflop betting: leave it out of preflop stats
    boards: list[list[str]] = field(default_factory=list)  # all boards, when there were two

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "HandRecord":
        return cls(**{**d, "actions": [RecordedAction(**a) for a in d["actions"]]})


def record_from_game(game: Game, result: HandResult, hand_id: str) -> HandRecord:
    """The hand `game` just finished, from the public view (no hidden cards)."""
    view = game.view_for_seat(None)
    names = {p.seat: p.name for p in view.players if p.status != "out" or p.seat in result.net}
    dealt = {seat: name for seat, name in names.items() if seat in result.net}
    return HandRecord(
        source="tilt",
        hand_id=hand_id,
        variant=view.variant,
        big_blind=view.big_blind,
        players=list(dealt.values()),
        actions=[
            RecordedAction(a.street, dealt[a.seat], a.kind.value, a.amount, a.pot_fraction)
            for a in view.action_log_this_hand
        ],
        board=list(result.board),
        shown={dealt[s]: list(c) for s, c in result.shown_cards.items()},
        won={dealt[s]: c for s, c in result.won.items()},
        net={dealt[s]: c for s, c in result.net.items()},
        bomb_pot=result.bomb_pot > 0,
        boards=[list(b) for b in result.boards] if len(result.boards) > 1 else [],
    )
