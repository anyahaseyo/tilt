"""Side games: the 7-2 bounty and the nit game."""

from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind

from helpers import make_game, play_to_end

BOARD = "3h8c9dJc4s"  # no straight or flush possible


def fold_out(game, winner):
    """`winner` bets or raises; everyone else folds to it (or checks until it does)."""
    while game.hand_in_progress:
        seat = game.to_act
        view = game.view_for_seat(seat)
        if seat == winner and view.min_raise is not None and not view.to_call:
            kind = ActionKind.BET if ActionKind.BET in view.legal_actions else ActionKind.RAISE
            game.act(seat, Action(kind, view.min_raise))
        elif seat == winner and view.min_raise is not None and view.to_call:
            game.act(seat, Action.raise_to(view.min_raise))
        elif seat != winner and ActionKind.FOLD in view.legal_actions:
            game.act(seat, Action.fold())
        else:
            game.act(seat, Action.call() if view.to_call else Action.check())


# ---- 7-2 ----


def test_seven_deuce_wins_a_showdown_and_collects():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, seven_deuce=True, seven_deuce_bb=2)
    game.start_hand(RiggedDeck({0: "7c2d", 1: "KsQh", 2: "6s5h"}, "7h2s3dTcAh"))
    play_to_end(game)  # two pair, sevens and twos, at showdown
    assert game.last_result.net[0] == 40
    view = game.view_for_seat(1)
    assert [(p.game, p.payer, p.payee, p.amount) for p in view.side_payments] == [
        ("seven_deuce", 1, 0, 40), ("seven_deuce", 2, 0, 40)]
    assert [game.seats[s].stack for s in (0, 1, 2)] == [1120, 940, 940]
    assert game.total_chips() == 3000


def test_seven_deuce_without_a_showdown_is_claimed_by_showing_it():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, seven_deuce=True)
    game.start_hand(RiggedDeck({1: "7c2d", 0: "KsQh", 2: "6s5h"}, BOARD))
    fold_out(game, 1)
    assert game.last_result.won.get(1, 0) > 0 and not game.view_for_seat(0).side_payments
    game.show_cards(1, ("7c",))  # one card isn't enough
    assert not game.view_for_seat(0).side_payments
    game.show_cards(1, ("2d",))
    assert {p.payer for p in game.view_for_seat(0).side_payments} == {0, 2}
    game.show_cards(1, ("7c", "2d"))  # showing again pays nothing more
    assert len(game.view_for_seat(0).side_payments) == 2
    assert game.total_chips() == 3000


def test_no_bounty_when_the_seven_deuce_loses_or_the_game_is_off():
    for settings, holes, board in (({"seven_deuce": True}, {0: "7c2d", 1: "AsAh"}, "7h3s4dTc9h"),
                                   ({}, {0: "7c2d", 1: "KsQh"}, "7h2s3dTc9h")):
        game = make_game({0: 1000, 1: 1000}, **settings)
        game.start_hand(RiggedDeck(holes, board))
        play_to_end(game)
        assert not game.view_for_seat(0).side_payments


def test_seven_deuce_bounty_is_capped_at_what_a_player_has():
    game = make_game({0: 1000, 1: 1000, 2: 50}, seven_deuce=True, seven_deuce_bb=5)
    game.start_hand(RiggedDeck({0: "7c2d", 1: "KsQh", 2: "6s5h"}, "7h2s3dTcAh"))
    play_to_end(game)  # seat 2 has 30 left after the hand
    paid = {p.payer: p.amount for p in game.view_for_seat(0).side_payments}
    assert paid == {1: 100, 2: 30} and game.seats[2].stack == 0


# ---- nit game ----


def play_hand_won_by(game, winner):
    game.start_hand()
    fold_out(game, winner)
    assert set(game.last_result.won) == {winner}


def test_last_nit_pays_each_winner():
    game = make_game({s: 1000 for s in range(4)}, nit_game=True, nit_game_bb=10)
    play_hand_won_by(game, 1)
    assert game.view_for_seat(0).nit_holders == (0, 2, 3)
    play_hand_won_by(game, 1)  # winning twice changes nothing
    play_hand_won_by(game, 3)
    assert game.view_for_seat(0).nit_holders == (0, 2) and not game.view_for_seat(0).side_payments
    before = {s: ts.stack for s, ts in game.seats.items()}
    play_hand_won_by(game, 2)  # seat 0 is the last nit
    view = game.view_for_seat(0)
    assert [(p.game, p.payer, p.payee, p.amount) for p in view.side_payments] == [
        ("nit", 0, 1, 200), ("nit", 0, 3, 200), ("nit", 0, 2, 200)]
    assert view.nit_holders == ()  # the round is over
    net = game.last_result.net
    assert game.seats[0].stack == before[0] + net[0] - 600
    assert game.total_chips() == 4000
    play_hand_won_by(game, 1)  # a new round starts
    assert game.view_for_seat(0).nit_holders == (0, 2, 3)


def test_nit_round_drops_players_who_leave_and_ends_when_turned_off():
    game = make_game({s: 1000 for s in range(4)}, nit_game=True)
    play_hand_won_by(game, 1)
    game.stand(3)
    assert game.view_for_seat(0).nit_holders == (0, 2)
    game.settings.nit_game = False
    play_hand_won_by(game, 2)
    assert game.view_for_seat(0).nit_holders == () and not game.view_for_seat(0).side_payments


# ---- firetruck ----


def test_three_wins_in_a_row_collects_the_firetruck_bounty():
    game = make_game({s: 1000 for s in range(3)}, firetruck=True, firetruck_bb=2)
    play_hand_won_by(game, 1)
    play_hand_won_by(game, 1)
    assert game.view_for_seat(0).win_streaks == {1: 2} and not game.view_for_seat(0).side_payments
    before = {s: ts.stack for s, ts in game.seats.items()}
    play_hand_won_by(game, 1)
    view = game.view_for_seat(0)
    assert [(p.game, p.payer, p.payee, p.amount) for p in view.side_payments] == [
        ("firetruck", 0, 1, 40), ("firetruck", 2, 1, 40)]
    net = game.last_result.net
    assert game.seats[1].stack == before[1] + net[1] + 80
    assert view.win_streaks == {}  # the count starts again
    assert game.total_chips() == 3000


def test_losing_a_hand_breaks_the_streak_but_sitting_out_does_not():
    game = make_game({s: 1000 for s in range(3)}, firetruck=True)
    play_hand_won_by(game, 1)
    play_hand_won_by(game, 1)
    play_hand_won_by(game, 2)
    assert game.view_for_seat(0).win_streaks == {2: 1}
    play_hand_won_by(game, 2)
    game.set_sitting_out(2, True)
    play_hand_won_by(game, 0)
    game.set_sitting_out(2, False)
    assert game.view_for_seat(0).win_streaks == {0: 1, 2: 2}
    play_hand_won_by(game, 2)
    assert {p.payer for p in game.view_for_seat(0).side_payments if p.game == "firetruck"} == {0, 1}


def test_firetruck_off_keeps_no_streaks():
    game = make_game({s: 1000 for s in range(3)})
    for _ in range(3):
        play_hand_won_by(game, 1)
    assert game.view_for_seat(0).win_streaks == {} and not game.view_for_seat(0).side_payments
