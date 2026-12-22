"""Naming a player's best hand from the cards they can see."""

import pytest

from app.engine.cards import RiggedDeck
from app.engine.hand_name import best_hand
from app.engine.types import Action

from helpers import make_game, play_to_end


@pytest.mark.parametrize(
    "hole, board, name, category",
    [
        (("As", "Kd"), (), "Ace High", "high_card"),
        (("7h", "7c"), (), "Pair of Sevens", "pair"),
        (("As", "Kd"), ("Kh", "7c", "2d"), "Pair of Kings", "pair"),
        (("As", "Kd"), ("Kh", "7c", "Ad"), "Two Pair, Aces and Kings", "two_pair"),
        (("7s", "7d"), ("7h", "Kc", "2d"), "Three of a Kind, Sevens", "three_of_a_kind"),
        (("As", "2d"), ("3h", "4c", "5d", "Kc"), "Straight, Five high", "straight"),
        (("9s", "Td"), ("Jh", "Qc", "Kd", "Ac"), "Straight, Ace high", "straight"),
        (("As", "2s"), ("9s", "4s", "Js", "Kd"), "Flush, Ace high", "flush"),
        (("Ks", "Kd"), ("Kh", "7c", "7d"), "Full House, Kings full of Sevens", "full_house"),
        (("7s", "7d"), ("7h", "7c", "Kd"), "Four of a Kind, Sevens", "four_of_a_kind"),
        (("9s", "8s"), ("7s", "6s", "5s"), "Straight Flush, Nine high", "straight_flush"),
        (("As", "Ks"), ("Qs", "Js", "Ts", "2c", "2d"), "Royal Flush", "royal_flush"),
        # Two pair on board plus a higher pair in hand: the best two pairs play.
        (("Qs", "Qd"), ("Kh", "Kc", "7d", "7c", "2h"), "Two Pair, Kings and Queens", "two_pair"),
    ],
)
def test_holdem_names(hole, board, name, category):
    best = best_hand(hole, board)
    assert (best.name, best.category) == (name, category)
    assert len(best.cards) == min(5, len(hole) + len(board))
    assert set(best.cards) <= set(hole) | set(board)


@pytest.mark.parametrize(
    "hole, board, name",
    [
        # Four spades on board and one in hand: no flush in Omaha.
        (("Ks", "2c", "3d", "4h"), ("As", "7s", "2s", "9s", "Kc"), "Two Pair, Kings and Twos"),
        # Board trips and a pocket pair: Omaha must use two hole cards, so a full house.
        (("Qs", "Qd", "3d", "4h"), ("7s", "7d", "7c", "2h", "Kc"), "Full House, Sevens full of Queens"),
        # Quads in hand play only as a pair.
        (("As", "Ad", "Ah", "Ac"), ("7s", "8d", "2c"), "Pair of Aces"),
        (("As", "Ad", "Kh", "Qc"), (), "Pair of Aces"),
        (("As", "Jd", "Kh", "Qc"), (), "Ace High"),
    ],
)
def test_omaha_names_use_exactly_two_hole_cards(hole, board, name):
    assert best_hand(hole, board).name == name


def test_no_cards_no_hand():
    assert best_hand((), ("As", "Kd", "2c")) is None


def test_view_names_only_my_own_hand():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand(RiggedDeck({0: "AsAd", 1: "KsKd"}, "Ah7c2d9sKc"))
    assert game.view_for_seat(0).my_best_hand.name == "Pair of Aces"
    assert game.view_for_seat(1).my_best_hand.name == "Pair of Kings"
    assert game.view_for_seat(None).my_best_hand is None
    game.act(0, Action.call())
    game.act(1, Action.check())
    assert game.view_for_seat(0).my_best_hand.name == "Three of a Kind, Aces"
    play_to_end(game)
    assert game.last_result.hand_names == {0: "Three of a Kind, Aces", 1: "Three of a Kind, Kings"}
