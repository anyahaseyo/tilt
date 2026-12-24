import random

import pytest

from app.engine.game import Game
from app.engine.settings import RoomSettings


def test_defaults_match_spec():
    s = RoomSettings()
    assert (s.variant, s.small_blind, s.big_blind, s.ante) == ("NLHE", 10, 20, 0)
    assert (s.starting_stack, s.max_seats, s.action_time_s, s.time_bank_s) == (2000, 9, 30, 60)
    assert s.allow_rebuy and not s.reveal_bots and not s.bot_fill and not s.seat_approval
    s.validate()


@pytest.mark.parametrize(
    "changes",
    [
        {"showdown_pause_s": -1},
        {"hand_pause_s": 31},
        {"street_pause_s": 11},
        {"big_blind": 5},
        {"small_blind": 0},
        {"ante": -1},
        {"starting_stack": 0},
        {"max_seats": 1},
        {"max_seats": 10},
        {"action_time_s": 0},
        {"variant": "PLO8"},
        {"variant": "PLO6", "max_seats": 8},  # 8 x 6 cards + board and burns > 52
        {"min_buy_in": 3000},  # above the starting stack
        {"max_buy_in": 1000},  # below the starting stack
        {"bomb_pot_bb": 0},
        {"bomb_pot_bb": 6},  # bomb pots go up to 5 big blinds
        {"bomb_pot_variant": "PLO8"},
    ],
)
def test_invalid_or_unsupported_settings_are_rejected(changes):
    with pytest.raises(ValueError):
        RoomSettings(**changes).validate()


def test_game_rejects_bad_settings():
    with pytest.raises(ValueError):
        Game(RoomSettings(big_blind=1), random.Random(0))


def test_settings_changes_apply_from_next_hand():
    game = Game(RoomSettings(), random.Random(0))
    game.sit(0, "A")
    game.sit(1, "B")
    game.settings.small_blind, game.settings.big_blind = 50, 100
    game.start_hand()
    view = game.view_for_seat(0)
    assert (view.small_blind, view.big_blind, view.pot) == (50, 100, 150)


def test_seats_are_bounded_by_max_seats():
    game = Game(RoomSettings(max_seats=2), random.Random(0))
    game.sit(1, "A")
    with pytest.raises(ValueError):
        game.sit(2, "B")
    with pytest.raises(ValueError):
        game.sit(1, "C")


def test_buy_in_range_defaults_to_the_starting_stack():
    assert RoomSettings().buy_in_range() == (2000, 2000)
    s = RoomSettings(min_buy_in=1000, max_buy_in=5000)
    s.validate()
    assert s.buy_in_range() == (1000, 5000)


def test_hole_cards_by_variant():
    assert RoomSettings().hole_cards == 2
    assert RoomSettings(variant="PLO").hole_cards == 4
    assert RoomSettings(variant="PLO6", max_seats=7).hole_cards == 6
