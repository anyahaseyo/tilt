"""Hole-card privacy: a view never carries another player's cards unless shown at showdown."""

import json
import random

import pytest

from app.bots.decide import decide
from app.bots.personality import ARCHETYPES
from app.engine.game import Game
from app.engine.settings import RoomSettings

SEATS = (0, 1, 3, 4, 6)


def leaked_cards(view, holes, shown):
    """Cards in this view's JSON that belong to someone else and were not shown."""
    text = json.dumps(view.to_dict())
    hidden = {
        card
        for seat, cards in holes.items()
        if seat != view.my_seat and seat not in shown
        for card in cards
    }
    return {card for card in hidden if f'"{card}"' in text}


def check_all_views(game, holes, shown):
    for seat in (*game.seats, None):  # every seat plus a spectator
        view = game.view_for_seat(seat)
        assert not leaked_cards(view, holes, shown), f"seat {seat} sees hidden cards"
        if seat in holes:  # during the hand and, once it is over, until the next deal
            assert view.my_hole_cards == holes[seat]
        else:
            assert view.my_hole_cards == ()


@pytest.mark.parametrize("variant", ["NLHE", "PLO"])
def test_views_never_leak_hole_cards(variant):
    rng = random.Random(7)
    game = Game(RoomSettings(variant=variant, rabbit_hunting=True), random.Random(11))
    personalities = list(ARCHETYPES.values())
    for i, seat in enumerate(SEATS):
        game.sit(seat, f"P{seat}", is_bot=True)

    showdowns = 0
    for _ in range(300):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 2000)
        game.start_hand()
        holes = dict(game._hand.holes)  # test-only peek at hidden state
        while game.hand_in_progress:
            check_all_views(game, holes, shown={})
            seat = game.to_act
            view = game.view_for_seat(seat)
            game.act(seat, decide(view, personalities[SEATS.index(seat)], rng, sims=30 if variant == "NLHE" else 60))
        shown = game.last_result.shown_cards
        showdowns += bool(shown)
        for seat, cards in shown.items():
            assert cards == holes[seat]
        # After the hand only shown cards are public; mucked hands stay hidden.
        check_all_views(game, holes, shown)
    assert showdowns > 20  # the test exercised real showdowns


def test_bot_flag_hidden_unless_revealed():
    for reveal in (False, True):
        game = Game(RoomSettings(reveal_bots=reveal), random.Random(0))
        game.sit(0, "Human")
        game.sit(1, "Bot", is_bot=True)
        game.start_hand()
        flags = {p.seat: p.is_bot for p in game.view_for_seat(0).players}
        assert flags == ({0: False, 1: True} if reveal else {0: None, 1: None})
