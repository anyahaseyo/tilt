"""Engine rules through the Game wrapper, with rigged decks for deterministic outcomes."""

import pytest

from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind, IllegalAction

from helpers import make_game

BOARD = "3h8c9dJc4s"  # no straight or flush possible


def play_to_end(game):
    """Everyone calls or checks down."""
    while game.hand_in_progress:
        view = game.view_for_seat(game.to_act)
        game.act(game.to_act, Action.call() if view.to_call else Action.check())


# ---- side pots and split pots ----


def test_three_way_all_in_side_pots():
    # Button is seat 0 on the first hand, so seat 0 acts first preflop 3-handed.
    game = make_game({0: 100, 1: 300, 2: 500})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh", 2: "2c7d"}, BOARD))
    assert game.button == 0 and game.to_act == 0
    game.act(0, Action.all_in())
    game.act(1, Action.all_in())
    # Nobody is left to raise against, so seat 2 can only call or fold.
    assert game.view_for_seat(2).legal_actions == (ActionKind.FOLD, ActionKind.CALL)
    game.act(2, Action.call())
    assert not game.hand_in_progress
    # Main 3x100 -> seat 0; side 2x200 -> seat 1; seat 2's uncalled 200 comes back.
    assert {s: game.seats[s].stack for s in game.seats} == {0: 300, 1: 400, 2: 200}
    assert game.last_result.net == {0: 200, 1: 100, 2: -300}
    assert [(p.amount, p.winners) for p in game.last_result.pots] == [(300, {0: 300}), (400, {1: 400})]
    assert game.total_chips() == 900


def test_side_pot_shown_in_view():
    game = make_game({0: 100, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh", 2: "QsQh"}, BOARD))
    game.act(0, Action.all_in())  # 100
    game.act(1, Action.call())
    game.act(2, Action.call())
    view = game.view_for_seat(1)
    assert view.street == "flop" and view.pot == 300 and view.side_pots == ()
    game.act(1, Action.bet(100))
    game.act(2, Action.call())
    view = game.view_for_seat(1)
    assert view.street == "turn"
    assert view.pot == 500 and view.side_pots == (200,)
    play_to_end(game)
    assert {s: game.seats[s].stack for s in game.seats} == {0: 300, 1: 1000, 2: 800}


def test_split_pot():
    game = make_game({0: 200, 1: 200, 2: 200})
    game.start_hand(RiggedDeck({0: "AsKd", 1: "AhKc", 2: "2c7d"}, BOARD))
    game.act(0, Action.all_in())
    game.act(1, Action.all_in())
    game.act(2, Action.call())
    assert {s: game.seats[s].stack for s in game.seats} == {0: 300, 1: 300, 2: 0}
    assert game.last_result.won == {0: 300, 1: 300}
    assert [(p.amount, p.winners) for p in game.last_result.pots] == [(600, {0: 300, 1: 300})]


def test_odd_chip_split_conserves_chips():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, small_blind=5, big_blind=10)
    game.start_hand(RiggedDeck({0: "2c7d", 1: "AsKd", 2: "AhKc"}, BOARD))
    game.act(0, Action.call())
    game.act(1, Action.fold())  # SB folds, leaving 5 dead chips
    play_to_end(game)
    assert sum(game.last_result.won.values()) == 25
    assert game.total_chips() == 3000


def test_everyone_folds_to_big_blind():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand()
    game.act(0, Action.fold())
    game.act(1, Action.fold())
    assert not game.hand_in_progress
    assert game.last_result.net == {0: 0, 1: -10, 2: 10}
    assert game.last_result.won == {2: 10} and game.last_result.returned == {2: 20}
    assert game.last_result.shown_cards == {}


def test_antes_are_posted_and_conserved():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, ante=5)
    game.start_hand()
    assert game.view_for_seat(0).pot == 45
    play_to_end(game)
    assert game.total_chips() == 3000


# ---- min-raise rules ----


def test_min_raise_is_last_raise_size():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand()
    view = game.view_for_seat(0)
    assert view.min_raise == 40 and view.max_raise == 1000
    with pytest.raises(IllegalAction):
        game.act(0, Action.raise_to(30))  # raise of 10 is below the big blind
    game.act(0, Action.raise_to(70))  # raise of 50
    view = game.view_for_seat(1)
    assert view.to_call == 60 and view.min_raise == 120
    with pytest.raises(IllegalAction):
        game.act(1, Action.raise_to(119))
    game.act(1, Action.raise_to(120))


def test_postflop_min_bet_is_big_blind():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    game.act(0, Action.call())
    game.act(1, Action.check())
    view = game.view_for_seat(1)
    assert view.street == "flop" and view.min_raise == 20
    assert ActionKind.BET in view.legal_actions and ActionKind.RAISE not in view.legal_actions
    with pytest.raises(IllegalAction):
        game.act(1, Action.bet(19))
    game.act(1, Action.bet(20))


def test_short_stack_can_go_all_in_below_min_raise():
    game = make_game({0: 30, 1: 1000, 2: 1000})
    game.start_hand()
    view = game.view_for_seat(0)
    assert view.min_raise == view.max_raise == 30
    game.act(0, Action.all_in())
    view = game.view_for_seat(1)
    assert view.to_call == 20 and game.view_for_seat(1).player(0).status == "all_in"


def test_all_in_for_less_than_a_call_is_a_call():
    # Button 0, so seat 1 is the small blind with 40 behind.
    game = make_game({0: 1000, 1: 50, 2: 1000, 3: 1000})
    game.start_hand()
    game.act(3, Action.raise_to(200))
    game.act(0, Action.call())
    view = game.view_for_seat(1)
    assert view.legal_actions == (ActionKind.FOLD, ActionKind.CALL, ActionKind.ALL_IN)
    game.act(1, Action.all_in())
    last = game.view_for_seat(2).action_log_this_hand[-1]
    assert (last.seat, last.kind, last.amount) == (1, ActionKind.CALL, 40)
    assert game.to_act == 2


# ---- heads-up and button ----


def test_heads_up_blind_order():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    view = game.view_for_seat(0)
    assert game.button == 0
    assert view.player(0).bet_this_street == 10  # button posts the small blind
    assert view.player(1).bet_this_street == 20
    assert game.to_act == 0  # and acts first preflop
    game.act(0, Action.call())
    game.act(1, Action.check())
    assert game.view_for_seat(1).street == "flop"
    assert game.to_act == 1  # big blind acts first postflop
    game.act(1, Action.check())
    game.act(0, Action.check())
    play_to_end(game)

    game.start_hand()
    assert game.button == 1
    view = game.view_for_seat(1)
    assert view.player(1).bet_this_street == 10 and view.player(0).bet_this_street == 20
    assert game.to_act == 1


def test_button_moves_and_skips_empty_and_busted_seats():
    game = make_game({0: 1000, 2: 0, 4: 1000, 7: 1000})
    buttons = []
    for _ in range(4):
        game.start_hand()
        buttons.append(game.button)
        assert game.view_for_seat(2).player(2).status == "out"
        play_to_end(game)
    assert buttons == [0, 4, 7, 0]


# ---- validation ----


def test_actions_are_validated():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    with pytest.raises(IllegalAction):
        game.act(0, Action.call())  # no hand yet
    game.start_hand()
    with pytest.raises(IllegalAction):
        game.act(1, Action.call())  # out of turn
    with pytest.raises(IllegalAction):
        game.act(0, Action.check())  # facing the big blind
    with pytest.raises(IllegalAction):
        game.act(0, Action.bet(100))  # it is a raise, not a bet
    game.act(0, Action.call())
    game.act(1, Action.call())
    with pytest.raises(IllegalAction):
        game.act(2, Action.fold())  # checking is free, so no fold
    game.act(2, Action.check())


def test_table_changes_blocked_during_a_hand():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    with pytest.raises(ValueError):
        game.start_hand()
    with pytest.raises(ValueError):
        game.rebuy(0, 100)
    with pytest.raises(ValueError):
        game.stand(0)


def test_rebuy_respects_setting():
    game = make_game({0: 1000, 1: 1000}, allow_rebuy=False)
    with pytest.raises(ValueError):
        game.rebuy(0, 100)


def test_needs_two_players_with_chips():
    game = make_game({0: 1000, 1: 0})
    with pytest.raises(ValueError):
        game.start_hand()


def test_finished_hand_stays_visible_until_next_deal():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "2c7d", 1: "AsKd", 2: "QhQc"}, BOARD))
    game.act(0, Action.fold())
    play_to_end(game)
    view = game.view_for_seat(0)
    assert view.street == "complete" and view.to_act is None and view.legal_actions == ()
    assert view.board == ("3h", "8c", "9d", "Jc", "4s")
    assert view.my_hole_cards == ("2c", "7d")
    assert {p.seat: p.status for p in view.players} == {0: "folded", 1: "active", 2: "active"}
    assert view.shown_cards_at_showdown == game.last_result.shown_cards
    assert 2 in view.shown_cards_at_showdown  # queens win and are shown
    game.rebuy(0, 500)
    assert game.view_for_seat(0).my_stack == 1500 == game.view_for_seat(1).player(0).stack
    game.start_hand()
    assert game.view_for_seat(0).street == "preflop"
