"""Engine rules through the Game wrapper, with rigged decks for deterministic outcomes."""

import pytest

from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind, IllegalAction

from helpers import make_game, play_to_end

BOARD = "3h8c9dJc4s"  # no straight or flush possible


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


def test_seats_outside_the_hand_can_change_during_it():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    game.sit(2, "Late", 500)  # sits down mid-hand: not dealt in
    assert not game.in_hand(2) and game.in_hand(0)
    game.set_stack(2, 800)
    game.rebuy(2, 200)
    assert game.seats[2].stack == 1000
    with pytest.raises(ValueError):
        game.set_stack(0, 5)
    game.stand(2)
    assert 2 not in game.seats
    with pytest.raises(ValueError):
        game.stand(2)  # already empty


def test_sitting_out_seat_is_not_dealt_and_button_skips_it():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.set_sitting_out(1, True)
    buttons = []
    for _ in range(3):
        game.start_hand()
        buttons.append(game.button)
        assert not game.in_hand(1)
        assert game.view_for_seat(0).player(1).status == "out"
        play_to_end(game)
    assert buttons == [0, 2, 0]
    assert game.seats[1].stack == 1000
    game.set_sitting_out(1, False)
    game.start_hand()
    assert game.in_hand(1)


def test_needs_two_players_not_sitting_out():
    game = make_game({0: 1000, 1: 1000})
    game.set_sitting_out(0, True)
    with pytest.raises(ValueError):
        game.start_hand()


# ---- PLO ----


def test_plo_deals_four_cards_and_limits_raises_to_the_pot():
    game = make_game({0: 2000, 1: 2000, 2: 2000}, variant="PLO")
    game.start_hand()
    view = game.view_for_seat(0)
    assert view.variant == "PLO" and len(view.my_hole_cards) == 4
    # Pot 30 + 20 to call = 50, so the most the first player can raise to is 20 + 50 = 70.
    assert (view.min_raise, view.max_raise) == (40, 70)
    with pytest.raises(IllegalAction):
        game.act(0, Action.raise_to(71))
    game.act(0, Action.raise_to(70))
    assert game.view_for_seat(1).max_raise == 230  # pot 100 + call 60 = 160 on top of 70
    assert ActionKind.ALL_IN not in game.view_for_seat(1).legal_actions  # the pot isn't the whole stack
    game.act(1, Action.raise_to(230))
    assert game.view_for_seat(1).player(1).bet_this_street == 230


def test_plo_showdown_uses_exactly_two_hole_cards():
    # Four spades on board. Seat 0 holds one spade: a flush in hold'em, but in Omaha
    # exactly two hole cards play, so seat 0 has only kings and twos. Seat 1's aces make
    # a set and win.
    board = "As7s2s9sKc"
    game = make_game({0: 1000, 1: 1000}, variant="PLO")
    game.start_hand(RiggedDeck({0: "Ks2c3d4h", 1: "AhAd8c8d"}, board))
    play_to_end(game)
    assert game.last_result.won == {1: 40}


def test_plo_side_pots_and_chips_conserved():
    game = make_game({0: 300, 1: 800, 2: 2000}, variant="PLO")
    for _ in range(30):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 300)
        before = game.total_chips()
        game.start_hand()
        while game.hand_in_progress:
            view = game.view_for_seat(game.to_act)
            if ActionKind.ALL_IN in view.legal_actions:
                move = Action.all_in()
            elif ActionKind.RAISE in view.legal_actions or ActionKind.BET in view.legal_actions:
                move = Action(ActionKind.RAISE if ActionKind.RAISE in view.legal_actions else ActionKind.BET, view.max_raise)
            else:
                move = Action.call() if ActionKind.CALL in view.legal_actions else Action.check()
            game.act(game.to_act, move)
        assert game.total_chips() == before


@pytest.mark.parametrize("variant, cards, seats", [("PLO5", 5, 8), ("PLO6", 6, 7)])
def test_five_and_six_card_plo_deal_a_full_table(variant, cards, seats):
    game = make_game({s: 1000 for s in range(seats)}, variant=variant, max_seats=seats)
    game.start_hand()
    dealt = [c for s in range(seats) for c in game.view_for_seat(s).my_hole_cards]
    assert len(dealt) == len(set(dealt)) == cards * seats
    play_to_end(game)
    assert len(game.last_result.board) == 5 and sum(game.last_result.net.values()) == 0


def test_six_card_plo_still_plays_exactly_two_hole_cards():
    # Seat 0 holds four spades with four on board, but only two hole cards play: still
    # a flush, beaten by seat 1's straight flush using two of its six.
    game = make_game({0: 1000, 1: 1000}, variant="PLO6", max_seats=2)
    game.start_hand(RiggedDeck({0: "AsKsQsJs2c3c", 1: "8s6s4d4h5d5h"}, "7s9sTs2d3d"))
    play_to_end(game)
    assert game.last_result.won == {1: 40}
    assert game.last_result.hand_names[1].startswith("Straight Flush")


# ---- rabbit hunting ----


def test_rabbit_cards_are_the_board_that_would_have_come():
    game = make_game({0: 1000, 1: 1000, 2: 1000}, rabbit_hunting=True)
    game.start_hand(RiggedDeck({}, "3h8c9dJc4s"))
    game.act(0, Action.fold())
    game.act(1, Action.fold())
    assert game.last_result.rabbit_cards == ("3h", "8c", "9d", "Jc", "4s")
    view = game.view_for_seat(0)
    assert view.street == "complete" and view.rabbit_cards == ("3h", "8c", "9d", "Jc", "4s")
    assert view.board == ()


def test_rabbit_after_the_flop_shows_turn_and_river_only():
    game = make_game({0: 1000, 1: 1000}, rabbit_hunting=True)
    game.start_hand(RiggedDeck({}, "3h8c9dJc4s"))
    game.act(0, Action.call())
    game.act(1, Action.check())
    assert game.view_for_seat(0).rabbit_cards == ()  # never during the hand
    game.act(1, Action.bet(20))
    game.act(0, Action.fold())
    assert game.last_result.board == ("3h", "8c", "9d")
    assert game.last_result.rabbit_cards == ("Jc", "4s")


def test_no_rabbit_when_off_or_after_a_full_board():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    game.act(0, Action.fold())
    assert game.last_result.rabbit_cards == ()
    game = make_game({0: 1000, 1: 1000}, rabbit_hunting=True)
    game.start_hand()
    play_to_end(game)
    assert game.last_result.rabbit_cards == ()


# ---- straddles ----


def test_straddle_posts_two_big_blinds_and_acts_last_preflop():
    game = make_game({s: 1000 for s in range(4)}, straddle=True)
    game.start_hand()
    view = game.view_for_seat(0)
    # Button 0, so 1 posts the small blind, 2 the big blind and 3 straddles.
    assert (view.straddle, view.straddle_seat) == (40, 3)
    assert [view.player(s).bet_this_street for s in (1, 2, 3)] == [10, 20, 40]
    assert game.to_act == 0 and view.to_call == 40 and view.min_raise == 80
    for seat in (0, 1, 2):
        game.act(seat, Action.call())
    assert game.to_act == 3  # the straddler's option
    assert ActionKind.CHECK in game.view_for_seat(3).legal_actions
    game.act(3, Action.check())
    assert game.view_for_seat(0).street == "flop" and game.view_for_seat(0).pot == 160


def test_no_straddle_heads_up():
    game = make_game({0: 1000, 1: 1000}, straddle=True)
    game.start_hand()
    view = game.view_for_seat(0)
    assert view.straddle == 0 and view.straddle_seat is None and view.pot == 30


def test_straddle_chips_conserved_over_many_hands():
    game = make_game({0: 300, 1: 800, 2: 2000, 3: 150}, straddle=True)
    for _ in range(40):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 300)
        before = game.total_chips()
        game.start_hand()
        play_to_end(game)
        assert game.total_chips() == before


def test_pot_limit_reraise_is_not_all_in():
    # Pot limit: the biggest raise is the pot, far below the stack, so it isn't "all in".
    game = make_game({0: 2000, 1: 2000, 2: 2000}, variant="PLO")
    game.start_hand()
    view = game.view_for_seat(game.to_act)
    assert ActionKind.ALL_IN not in view.legal_actions and view.max_raise == 70
    seat = game.to_act
    game.act(seat, Action.raise_to(70))
    last = game.view_for_seat(seat).action_log_this_hand[-1]
    assert last.kind == ActionKind.RAISE and game.view_for_seat(seat).my_stack == 1930
    with pytest.raises(IllegalAction):
        game.act(game.to_act, Action.all_in())
    # With a short stack the pot raise is the whole stack, and all in is offered.
    short = make_game({0: 2000, 1: 2000, 2: 50}, variant="PLO")
    short.start_hand()
    assert short.to_act == 0
    short.act(0, Action.call())
    view = short.view_for_seat(1)  # small blind with 1990 behind: no all in
    assert ActionKind.ALL_IN not in view.legal_actions


def test_pot_limit_bot_shoves_the_pot_not_a_call():
    from app.bots.decide import _raise

    game = make_game({0: 2000, 1: 2000, 2: 2000}, variant="PLO")
    game.start_hand()
    view = game.view_for_seat(game.to_act)
    assert _raise(view, 5000) == Action.raise_to(70)
    nl = make_game({0: 2000, 1: 2000, 2: 2000})
    nl.start_hand()
    assert _raise(nl.view_for_seat(nl.to_act), 5000) == Action.all_in()


def test_step_streets_waits_before_each_street():
    game = make_game({0: 1000, 1: 1000})
    game.step_streets = True
    game.start_hand(RiggedDeck({0: "AsKs", 1: "7d2c"}, "2h3h9h4cTd"))
    game.act(game.to_act, Action.call())
    game.act(game.to_act, Action.check())
    assert game.street_pending and game.to_act is None and game.hand_in_progress
    assert game.view_for_seat(0).board == ()
    game.deal_next_street()
    assert not game.street_pending and len(game.view_for_seat(0).board) == 3 and game.to_act is not None
    with pytest.raises(IllegalAction, match="no street"):
        game.deal_next_street()
    # All in on the flop: the turn and the river each wait their turn, then the hand ends.
    game.act(game.to_act, Action.all_in())
    game.act(game.to_act, Action.call())
    boards = []
    while game.hand_in_progress:
        assert game.street_pending
        game.deal_next_street()
        boards.append(len(game.view_for_seat(0).board) if game.hand_in_progress else 5)
    assert boards == [4, 5]
    assert game.last_result.board == ("2h", "3h", "9h", "4c", "Td")


def test_step_streets_with_run_it_twice():
    game = make_game({0: 1000, 1: 1000}, run_it_twice=True)
    game.step_streets = True
    for seat in (0, 1):
        game.set_run_twice(seat, True)
    game.start_hand()
    game.act(game.to_act, Action.all_in())
    game.act(game.to_act, Action.call())
    steps = 0
    while game.hand_in_progress:
        assert game.street_pending
        game.deal_next_street()
        steps += 1
    assert len(game.last_result.boards) == 2 and steps >= 3
    assert sum(game.last_result.net.values()) == 0
