"""Room rules. Every rule a host can change lives here (CLAUDE.md rule 4)."""

from dataclasses import dataclass

SUPPORTED_VARIANTS = ("NLHE", "PLO", "PLO5", "PLO6")
HOLE_CARDS = {"NLHE": 2, "PLO": 4, "PLO5": 5, "PLO6": 6}
DECK_SIZE, BOARD_AND_BURNS = 52, 5 + 3


def max_players(variant: str, boards: int = 1) -> int:
    """How many can be dealt in before the deck runs out (PLO6: 7; double-board PLO5: 7)."""
    return min(9, (DECK_SIZE - 5 * boards - 3) // HOLE_CARDS[variant])


MAX_BOMB_POT_BB = 5


@dataclass
class RoomSettings:
    """All host-editable settings. The game reads them at the start of each hand."""

    variant: str = "NLHE"
    small_blind: int = 10
    big_blind: int = 20
    ante: int = 0
    straddle: bool = False
    starting_stack: int = 2000
    max_seats: int = 9
    action_time_s: int = 30
    time_bank_s: int = 60
    # Pacing, in seconds: after a hand that ended at showdown, after any other hand,
    # and when the next street's cards come out (all-in runouts come a street at a time).
    showdown_pause_s: float = 6.0
    hand_pause_s: float = 3.0
    street_pause_s: float = 1.0
    allow_rebuy: bool = True
    run_it_twice: bool = False
    run_twice_vote_s: int = 10  # how long players get to say yes to running it twice
    bomb_pot_every_n: int = 0  # every nth hand is a bomb pot (0: only when the host calls one)
    bomb_pot_bb: int = 2  # what everyone posts, in big blinds (1..5)
    bomb_pot_double_board: bool = False  # two boards, each pot split between them
    bomb_pot_variant: str = ""  # the game bomb pots are played in ("" = the room's variant)
    seven_deuce: bool = False  # 7-2 game: win a pot with 7-2 (and show it) to collect a bounty
    seven_deuce_bb: int = 2  # paid by every other player dealt in, in big blinds
    nit_game: bool = False  # last player who hasn't won a pot pays everyone who has
    nit_game_bb: int = 10  # paid to each winner, in big blinds
    firetruck: bool = False  # win three pots in a row for a bounty
    firetruck_bb: int = 2  # paid by every other player dealt in, in big blinds
    seat_approval: bool = False
    bot_fill: bool = False
    reveal_bots: bool = False
    rabbit_hunting: bool = False  # show the board that would have come after an early end
    min_buy_in: int = 0  # 0 means the starting stack
    max_buy_in: int = 0  # 0 means the starting stack; rebuys can top up to this
    show_bot_thinking: bool = False  # after each hand, show why bots acted (reveals the bots)
    allow_hints: bool = False  # live coach hints for everyone (always on when you're the only person seated)

    def buy_in_range(self) -> tuple[int, int]:
        return (self.min_buy_in or self.starting_stack, self.max_buy_in or self.starting_stack)

    @property
    def hole_cards(self) -> int:
        return HOLE_CARDS[self.variant]

    def validate(self) -> None:
        """Raise ValueError if the settings are inconsistent or not supported yet."""
        if self.variant not in SUPPORTED_VARIANTS:
            raise ValueError(f"variant {self.variant!r} is not supported yet")
        if self.small_blind <= 0:
            raise ValueError("small_blind must be positive")
        if self.big_blind < self.small_blind:
            raise ValueError("big_blind must be at least small_blind")
        if self.ante < 0:
            raise ValueError("ante cannot be negative")
        if self.starting_stack <= 0:
            raise ValueError("starting_stack must be positive")
        if self.min_buy_in < 0 or self.max_buy_in < 0:
            raise ValueError("buy-ins cannot be negative")
        lo, hi = self.buy_in_range()
        if not lo <= self.starting_stack <= hi:
            raise ValueError("starting_stack must be between min_buy_in and max_buy_in")
        if not 2 <= self.max_seats <= max_players(self.variant):
            raise ValueError(f"max_seats must be between 2 and {max_players(self.variant)} for {self.variant}")
        if self.action_time_s <= 0 or self.time_bank_s < 0:
            raise ValueError("action_time_s must be positive and time_bank_s non-negative")
        if not (0 <= self.showdown_pause_s <= 30 and 0 <= self.hand_pause_s <= 30 and 0 <= self.street_pause_s <= 10):
            raise ValueError("pauses must be 0-30 seconds (0-10 between streets)")
        if not 3 <= self.run_twice_vote_s <= 60:
            raise ValueError("run_twice_vote_s must be 3-60 seconds")
        if self.bomb_pot_every_n < 0:
            raise ValueError("bomb_pot_every_n cannot be negative")
        if not 1 <= self.bomb_pot_bb <= MAX_BOMB_POT_BB:
            raise ValueError(f"bomb_pot_bb must be between 1 and {MAX_BOMB_POT_BB}")
        if not all(1 <= bb <= 100 for bb in (self.seven_deuce_bb, self.nit_game_bb, self.firetruck_bb)):
            raise ValueError("side game amounts must be between 1 and 100 big blinds")
        if self.bomb_pot_variant and self.bomb_pot_variant not in SUPPORTED_VARIANTS:
            raise ValueError(f"bomb_pot_variant {self.bomb_pot_variant!r} is not supported")
