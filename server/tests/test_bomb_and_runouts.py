"""Bomb pots, double boards and run it twice."""

import pytest

from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind, IllegalAction

from helpers import make_game, play_to_end


def all_in_and_call(game):
    game.act(game.to_act, Action.all_in())
    game.act(game.to_act, Action.call())


# ---- bomb pots ----


def test_bomb_pot_everyone_posts_and_play_starts_on_the_flop():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, bomb_pot_bb=2, straddle=True)
    game.start_hand(bomb_pot=True)
    view = game.view_for_seat(0)
    assert view.bomb_pot == 40 and view.straddle == 0  # no blinds or straddle in a bomb pot
    assert view.street == "flop" and len(view.board) == 3 and view.pot == 120
    assert view.action_log_this_hand == ()  # nobody acted preflop
    assert all(p.stack == 960 for p in view.players)
    play_to_end(game)
    assert game.total_chips() == 3000


def test_every_nth_hand_is_a_bomb_pot():
    game = make_game({0: 5000, 1: 5000, 2: 5000}, bomb_pot_every_n=3)
    bombs = []
    for _ in range(7):
        game.start_hand()
        bombs.append(game.view_for_seat(0).bomb_pot > 0)
        play_to_end(game)
    assert bombs == [False, False, True, False, False, True, False]


def test_short_stack_is_all_in_for_the_bomb():
    game = make_game({0: 1000, 1: 30, 2: 1000}, bomb_pot_bb=2)
    game.start_hand(RiggedDeck({1: "AsAh", 0: "7c2d", 2: "8c3d"}, "AdKs9h4c5d"), bomb_pot=True)
    assert next(p for p in game.view_for_seat(0).players if p.seat == 1).status == "all_in"
    play_to_end(game)
    result = game.last_result
    assert result.won[1] == 90  # the main pot: 30 from each
    assert game.total_chips() == 2030


def test_double_board_splits_the_pot_between_boards():
    game = make_game({0: 1000, 1: 1000}, variant="PLO", bomb_pot_bb=2, bomb_pot_double_board=True)
    # Dealt flop 1, flop 2, turn 1, turn 2, river 1, river 2.
    deck = RiggedDeck({0: "AsAdKhQh", 1: "8s8d7c6c"}, "AhAc2d" "8h8cKd" "3s" "2s" "5h" "9c")
    game.start_hand(deck, bomb_pot=True)
    view = game.view_for_seat(0)
    assert view.boards == (("Ah", "Ac", "2d"), ("8h", "8c", "Kd"))
    assert [h.name for h in view.my_best_hands] == ["Four of a Kind, Aces", "Two Pair, Aces and Eights"]
    play_to_end(game)
    result = game.last_result
    assert result.boards == (("Ah", "Ac", "2d", "3s", "5h"), ("8h", "8c", "Kd", "2s", "9c"))
    assert {(p.board, tuple(p.winners)) for p in result.pots} == {(0, (0,)), (1, (1,))}
    assert result.net == {0: 0, 1: 0}
    assert result.hand_names_by_board[1][1] == "Four of a Kind, Eights"


def test_double_board_omaha_drops_to_fewer_cards_when_the_deck_is_short():
    settings = dict(bomb_pot_double_board=True, bomb_pot_variant="PLO5")
    for players, variant, cards in ((7, "PLO5", 5), (8, "PLO", 4)):
        game = make_game({s: 1000 for s in range(players)}, **settings)
        game.start_hand(bomb_pot=True)
        view = game.view_for_seat(0)
        assert (view.variant, len(view.my_hole_cards), len(view.boards)) == (variant, cards, 2)
        play_to_end(game)
        assert game.view_for_seat(0).variant == variant
        assert game.total_chips() == players * 1000


def test_double_board_bomb_pots_conserve_chips():
    game = make_game({0: 500, 1: 900, 2: 2000, 3: 60, 4: 1200}, variant="PLO", bomb_pot_every_n=1,
                     bomb_pot_bb=5, bomb_pot_double_board=True)
    for _ in range(25):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 200)
        before = game.total_chips()
        game.start_hand()
        while game.hand_in_progress:
            view = game.view_for_seat(game.to_act)
            kind = ActionKind.BET if ActionKind.BET in view.legal_actions else None
            game.act(game.to_act, Action.bet(view.max_raise) if kind else Action.call() if view.to_call else Action.check())
        assert game.total_chips() == before
        assert sum(p.amount for p in game.last_result.pots) == sum(game.last_result.won.values())


# ---- run it twice ----

RUN_1, RUN_2 = "2c3d7h8sJc", "Kd4c9d2h3s"  # aces win the first, kings make trips on the second


def test_run_it_twice_when_both_agree():
    game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, RUN_1 + RUN_2))
    all_in_and_call(game)
    result = game.last_result
    assert result.boards == (tuple(RUN_1[i:i + 2] for i in range(0, 10, 2)), tuple(RUN_2[i:i + 2] for i in range(0, 10, 2)))
    assert sorted((p.board, p.amount, tuple(p.winners)) for p in result.pots) == [(0, 1000, (0,)), (1, 1000, (1,))]
    assert result.net == {0: 0, 1: 0}
    view = game.view_for_seat(0)
    assert len(view.boards) == 2 and view.run_twice


def test_run_once_when_anyone_declines():
    game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
    game.set_run_twice(1, False)
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, RUN_1 + RUN_2))
    all_in_and_call(game)
    assert len(game.last_result.boards) == 1 and game.last_result.net == {0: 1000, 1: -1000}


def test_run_once_when_the_room_has_it_off():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, RUN_1 + RUN_2))
    all_in_and_call(game)
    assert len(game.last_result.boards) == 1


def test_run_twice_from_the_flop_shares_the_flop():
    game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, "2c3d7h" "8sJc" "Kd4c"))
    game.act(game.to_act, Action.call())
    game.act(game.to_act, Action.check())
    all_in_and_call(game)
    first, second = game.last_result.boards
    assert first == ("2c", "3d", "7h", "8s", "Jc") and second == ("2c", "3d", "7h", "Kd", "4c")
    assert game.last_result.net == {0: 0, 1: 0}


def _all_in_preflop(game):
    game.start_hand()
    game.act(game.to_act, Action.all_in())
    while game.hand_in_progress and game.to_act is not None:
        game.act(game.to_act, Action.call())


def test_run_it_twice_waits_for_every_player_to_vote():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, run_it_twice=True)
    game.ask_runouts = True
    _all_in_preflop(game)
    assert game.hand_in_progress and game.to_act is None
    assert sorted(game.runout_voters) == [0, 1, 2]
    assert game.decide_runouts({0: True, 1: True, 2: True}) is True
    assert not game.runout_voters and not game.hand_in_progress
    assert len(game.last_result.boards) == 2
    with pytest.raises(IllegalAction, match="no run it twice"):
        game.decide_runouts({})


def test_one_no_or_a_missing_vote_runs_it_once():
    for votes in ({0: True, 1: False}, {0: True}):
        game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
        game.ask_runouts = True
        _all_in_preflop(game)
        assert game.decide_runouts(votes) is False
        assert len(game.last_result.boards) == 1


def test_without_asking_standing_choices_decide():
    game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
    game.set_run_twice(0, True)
    game.set_run_twice(1, False)
    _all_in_preflop(game)
    assert len(game.last_result.boards) == 1 and not game.runout_voters
