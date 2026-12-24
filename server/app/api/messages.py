"""Client -> server messages (spec §6). Everything a client sends is validated here first."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from app.engine.types import ActionKind

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Token = Annotated[str, StringConstraints(min_length=1, max_length=64)]
SeatNo = Annotated[int, Field(ge=0, le=8)]
Chips = Annotated[int, Field(ge=0, le=10**9)]


class _Message(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Join(_Message):
    type: Literal["join"]
    name: Name
    reconnect_token: Token | None = None
    host_token: Token | None = None


class Sit(_Message):
    type: Literal["sit"]
    seat: SeatNo
    buy_in: Annotated[int, Field(gt=0, le=10**9)] | None = None  # default: the starting stack


class Stand(_Message):
    type: Literal["stand"]


class ActionMessage(_Message):
    type: Literal["action"]
    kind: ActionKind
    amount: Chips = 0


class Rebuy(_Message):
    type: Literal["rebuy"]
    amount: Annotated[int, Field(gt=0, le=10**9)]


class Show(_Message):
    """Between hands: show some or all of my cards from the hand that just ended."""

    type: Literal["show"]
    cards: Annotated[list[Annotated[str, StringConstraints(pattern=r"^[2-9TJQKA][cdhs]$")]], Field(min_length=1, max_length=6)]


class Coach(_Message):
    """Turn coach notes on my own decisions on or off."""

    type: Literal["coach"]
    on: bool


class Hint(_Message):
    """On my turn: what would the coach do here?"""

    type: Literal["hint"]


class RunTwiceVote(_Message):
    """My answer when the table asks whether to run it twice."""

    type: Literal["run_twice_vote"]
    yes: bool


# ---- host only ----


class SettingsChanges(_Message):
    """Any subset of RoomSettings. RoomSettings.validate() checks the combination."""

    variant: str | None = None
    small_blind: Annotated[int, Field(gt=0, le=10**7)] | None = None
    big_blind: Annotated[int, Field(gt=0, le=10**7)] | None = None
    ante: Annotated[int, Field(ge=0, le=10**7)] | None = None
    straddle: bool | None = None
    starting_stack: Annotated[int, Field(gt=0, le=10**9)] | None = None
    max_seats: Annotated[int, Field(ge=2, le=9)] | None = None
    action_time_s: Annotated[int, Field(ge=5, le=600)] | None = None
    time_bank_s: Annotated[int, Field(ge=0, le=3600)] | None = None
    allow_rebuy: bool | None = None
    run_it_twice: bool | None = None
    run_twice_vote_s: int | None = None
    bomb_pot_every_n: Annotated[int, Field(ge=0, le=100)] | None = None
    bomb_pot_bb: Annotated[int, Field(ge=1, le=5)] | None = None
    bomb_pot_double_board: bool | None = None
    bomb_pot_variant: Literal["", "NLHE", "PLO", "PLO5", "PLO6"] | None = None
    seven_deuce: bool | None = None
    seven_deuce_bb: Annotated[int, Field(ge=1, le=100)] | None = None
    nit_game: bool | None = None
    nit_game_bb: Annotated[int, Field(ge=1, le=100)] | None = None
    firetruck: bool | None = None
    firetruck_bb: Annotated[int, Field(ge=1, le=100)] | None = None
    seat_approval: bool | None = None
    bot_fill: bool | None = None
    reveal_bots: bool | None = None
    rabbit_hunting: bool | None = None
    show_bot_thinking: bool | None = None
    showdown_pause_s: float | None = None
    hand_pause_s: float | None = None
    street_pause_s: float | None = None
    allow_hints: bool | None = None
    min_buy_in: Annotated[int, Field(ge=0, le=10**9)] | None = None
    max_buy_in: Annotated[int, Field(ge=0, le=10**9)] | None = None


class UpdateSettings(_Message):
    type: Literal["update_settings"]
    settings: SettingsChanges


class AddBot(_Message):
    type: Literal["add_bot"]
    seat: SeatNo
    profile_id: Annotated[str, StringConstraints(min_length=1, max_length=40)] = "random"


class RemoveBot(_Message):
    type: Literal["remove_bot"]
    seat: SeatNo


class Kick(_Message):
    type: Literal["kick"]
    seat: SeatNo


class SetStack(_Message):
    type: Literal["set_stack"]
    seat: SeatNo
    amount: Chips


class Approve(_Message):
    type: Literal["approve"]
    player_id: Token


class Deny(_Message):
    type: Literal["deny"]
    player_id: Token


class BombPot(_Message):
    """Make the next hand a bomb pot."""

    type: Literal["bomb_pot"]


class Pause(_Message):
    type: Literal["pause"]


class Resume(_Message):
    type: Literal["resume"]


class Start(_Message):
    type: Literal["start"]


HOST_ONLY = (UpdateSettings, AddBot, RemoveBot, Kick, SetStack, Approve, Deny, BombPot, Pause, Resume, Start)

ClientMessage = Annotated[
    Join | Sit | Stand | ActionMessage | Rebuy | Show | Coach | Hint | RunTwiceVote
    | UpdateSettings | AddBot | RemoveBot | Kick | SetStack | Approve | Deny | BombPot | Pause | Resume | Start,
    Field(discriminator="type"),
]
client_message = TypeAdapter(ClientMessage)
