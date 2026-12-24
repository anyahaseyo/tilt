"""After a hand: what my folded cards would have made, showing cards, and coach notes."""

import random

import pytest

from app.bots.coach import coach_advice, coach_decision, coach_hand
from app.bots.equity import equity_vs_hands
from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind, IllegalAction
from helpers import make_game, play_to_end


def fold_then_check_down(game, folder: int) -> None:
    while game.hand_in_progress:
        seat, view = game.to_act, game.view_for_seat(game.to_act)
        if seat == folder and ActionKind.FOLD in view.legal_actions:
            game.act(seat, Action.fold())
        else:
            game.act(seat, Action.call() if view.to_call else Action.check())


def test_folded_hand_would_have_beaten_the_winner():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "7d2c", 1: "AsAh", 2: "KsKh"}, "7h7c2s9dJc"))
    fold_then_check_down(game, 0)
    me = game.view_for_seat(0)
    assert me.my_folded_hand.name == "Full House, Sevens full of Twos"
    assert me.my_fold_verdict == "won"
    # Only the folder learns it.
    assert game.view_for_seat(1).my_folded_hand is None and game.view_for_seat(None).my_folded_hand is None


def test_folded_hand_that_would_have_lost_or_split():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "7d2c", 1: "AsAh", 2: "QsQh"}, "KdKc4s9d5c"))
    fold_then_check_down(game, 0)
    assert game.view_for_seat(0).my_fold_verdict == "lost"

    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "3d3c", 1: "4h4d", 2: "8s8h"}, "AsAhAdAcKd"))  # the board plays
    fold_then_check_down(game, 0)
    assert game.view_for_seat(0).my_fold_verdict == "split"


def test_rabbit_cards_complete_the_what_if_but_no_verdict_without_a_showdown():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, rabbit_hunting=True)
    game.start_hand(RiggedDeck({0: "Ah5h", 1: "QsQd", 2: "KcJc"}, "2h3h4h9cTd"))
    game.act(0, Action.fold())
    game.act(1, Action.fold())  # the hand ends preflop
    me = game.view_for_seat(0)
    assert me.my_folded_hand.name.startswith("Straight Flush")
    assert me.my_fold_verdict is None  # nobody showed a winning hand


def test_no_what_if_without_rabbit_cards_when_the_hand_ends_preflop():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "Ah5h"}))
    game.act(0, Action.fold())
    game.act(1, Action.fold())
    assert game.view_for_seat(0).my_folded_hand is None


def test_showing_cards_after_the_hand():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsKs", 1: "7d2c", 2: "8h3c"}))
    game.act(0, Action.raise_to(60))
    game.act(1, Action.fold())
    with pytest.raises(IllegalAction):
        game.show_cards(0, ("As",))  # not during a hand
    game.act(2, Action.fold())
    game.show_cards(0, ("Ks",))  # show one
    assert game.view_for_seat(2).shown_by_choice == {0: ("Ks",)}
    game.show_cards(0, ("As", "Ks"))  # then both, in hole-card order
    assert game.view_for_seat(None).shown_by_choice == {0: ("As", "Ks")}
    for bad in [("Ah",), ("7d",)]:  # not mine
        with pytest.raises(IllegalAction):
            game.show_cards(0, bad)
    game.start_hand()
    assert game.view_for_seat(1).shown_by_choice == {}  # gone at the next deal


def test_cards_shown_at_showdown_cant_be_shown_again():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand(RiggedDeck({0: "AsKs", 1: "7d2c"}, "2h3h9h4cTd"))
    play_to_end(game)  # 7-2 pairs the deuce and wins; the loser mucks
    with pytest.raises(IllegalAction, match="already shown"):
        game.show_cards(1, ("7d",))
    game.show_cards(0, ("As", "Ks"))  # the mucked hand can still be shown


def test_coach_folds_trash_and_plays_aces():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "7d2c", 1: "AsAh", 2: "8h3c"}))
    trash = game.view_for_seat(0)
    note = coach_decision(trash, Action.call(), random.Random(1), sims=40)
    assert note["coach"]["top"] == "fold" and not note["agrees"]
    assert note["you"] == {"kind": "call", "amount": 0} and note["coach"]["reason"]
    game.act(0, Action.fold())
    aces = game.view_for_seat(1)
    note = coach_decision(aces, Action.raise_to(60), random.Random(1), sims=40)
    assert note["coach"]["top"] == "bet/raise" and note["agrees"] and note["coach"]["size"] >= 40
    assert sum(note["coach"]["mix"].values()) == pytest.approx(1)


def test_equity_against_shown_hands():
    rng = random.Random(3)
    assert equity_vs_hands(("As", "Ah"), ("2c", "7d", "9h", "Jc", "3s"), [("Kd", "Kh")], rng) == 1.0
    assert equity_vs_hands(("Kd", "Kh"), ("2c", "7d", "9h", "Jc", "3s"), [("As", "Ah")], rng) == 0.0
    assert equity_vs_hands(("As", "Kd"), ("2c", "7d", "9h", "Jc", "3s"), [("Ac", "Kh")], rng) == 0.5
    pre = equity_vs_hands(("As", "Ah"), (), [("Kd", "Kh")], rng, sims=600)
    assert 0.75 < pre < 0.90  # aces over kings: about 82%
    omaha = equity_vs_hands(("As", "Ah", "Kd", "Kh"), ("Ac", "Kc", "2d"), [("7s", "8s", "9h", "Th")], rng)
    assert omaha > 0.8


def test_coach_hand_adds_hindsight_against_shown_cards():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "7d2c", 1: "AsAh", 2: "8h3c"}))
    view = game.view_for_seat(0)
    plain = coach_hand([(view, Action.call())], random.Random(1), sims=40)
    assert "hindsight_pct" not in plain[0]
    (note,) = coach_hand([(view, Action.call())], random.Random(1), sims=40, shown=[("As", "Ah")])
    assert 5 <= note["hindsight_pct"] <= 20  # 7-2 off against aces


def test_live_hint_is_the_coaches_pick_for_my_view():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "7d2c", 2: "8h3c"}))
    advice = coach_advice(game.view_for_seat(0), random.Random(1), sims=40)
    assert advice["top"] == "bet/raise" and advice["size"] and advice["reason"]


def test_coach_counts_a_shove_as_the_whole_stack():
    from app.bots import coach as coach_module
    from app.bots.coach import _advise

    game = make_game({0: 300, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "7d2c", 2: "8h3c"}))
    view = game.view_for_seat(0)
    real = coach_module.decide
    coach_module.decide = lambda *a, **k: Action.all_in()
    try:
        advice, _ = _advise(view, random.Random(1), sims=10)
    finally:
        coach_module.decide = real
    assert advice["top"] == "bet/raise" and advice["size"] == view.max_raise == 300
