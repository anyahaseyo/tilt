"""Room rules. Every rule a host can change lives here (CLAUDE.md rule 4)."""

from dataclasses import dataclass

SUPPORTED_VARIANTS = ("NLHE",)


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
    allow_rebuy: bool = True
    run_it_twice: bool = False
    bomb_pot_every_n: int = 0
    seat_approval: bool = False
    bot_fill: bool = False
    reveal_bots: bool = False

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
        if not 2 <= self.max_seats <= 9:
            raise ValueError("max_seats must be between 2 and 9")
        if self.action_time_s <= 0 or self.time_bank_s < 0:
            raise ValueError("action_time_s must be positive and time_bank_s non-negative")
        if self.bomb_pot_every_n < 0:
            raise ValueError("bomb_pot_every_n cannot be negative")
        # Phase 5 features: refuse rather than silently ignore.
        if self.straddle:
            raise ValueError("straddle is not supported yet")
        if self.run_it_twice:
            raise ValueError("run_it_twice is not supported yet")
        if self.bomb_pot_every_n:
            raise ValueError("bomb pots are not supported yet")
