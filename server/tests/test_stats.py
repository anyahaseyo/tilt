"""Session stats measured from finished hands."""

import random

from app.bots.decide import decide
from app.bots.personality import ARCHETYPES
from app.data.hands import record_from_game
from app.data.stats import SessionStats
from app.engine.cards import RiggedDeck
from app.engine.types import Action

from helpers import make_game, play_to_end


def record(stats: SessionStats, game) -> None:
    stats.record(record_from_game(game, game.last_result, str(game.hand_count)))


def test_counts_one_hand():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    stats = SessionStats()
    # Seat 0 opens, seat 1 folds, seat 2 (big blind) calls; both check it down.
    game.start_hand(RiggedDeck({0: "AsAd", 2: "7c2d"}, "Kh8c4s3d9h"))
    game.act(0, Action.raise_to(60))
    game.act(1, Action.fold())
    game.act(2, Action.call())
    play_to_end(game)
    record(stats, game)
    s = stats.summary()
    p0, p1, p2 = (s[game.seats[i].name] for i in range(3))
    assert (p0["hands"], p0["vpip_pct"], p0["pfr_pct"], p0["wtsd_pct"], p0["won_pct"]) == (1, 100, 100, 100, 100)
    assert (p1["vpip_pct"], p1["wtsd_pct"], p1["net"]) == (0, None, -10)  # folded the small blind
    assert (p2["vpip_pct"], p2["pfr_pct"], p2["net"]) == (100, 0, -60)
    assert p0["net"] == 70
    # Seat 0 raised preflop and was first to act on the flop, but checked: a missed c-bet.
    assert p0["cbet_pct"] == 0 and p2["fold_to_cbet_pct"] is None
    assert (p0["wsd_pct"], p2["wsd_pct"]) == (100, 0)


def test_three_bets_cbets_and_sizing():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    stats = SessionStats()
    # Seat 0 opens to 60, seat 1 3-bets to 180, seat 2 folds, seat 0 calls.
    game.start_hand(RiggedDeck({0: "AsKs", 1: "QdQc"}, "Kh8c4s3d9h"))
    game.act(0, Action.raise_to(60))
    game.act(1, Action.raise_to(180))
    game.act(2, Action.fold())
    game.act(0, Action.call())
    # Flop: seat 1 (the 3-bettor, so the preflop raiser) c-bets half pot; seat 0 folds.
    game.act(1, Action.bet(190))
    game.act(0, Action.fold())
    record(stats, game)
    s = stats.summary()
    a, b, c = (s[game.seats[i].name] for i in range(3))
    assert (b["three_bet_pct"], c["three_bet_pct"], a["three_bet_pct"]) == (100, None, None)  # c faced a 4-bet spot
    assert (b["cbet_pct"], a["fold_to_cbet_pct"]) == (100, 100)
    assert stats.players[game.seats[1].name].sizes == {0.5: 1}


def test_measured_stats_track_a_bots_style():
    """A nit plays far fewer hands than a maniac, and the stats show it."""
    rng = random.Random(3)
    game = make_game({0: 5000, 1: 5000, 2: 5000, 3: 5000})
    styles = {0: "nit", 1: "maniac", 2: "tag", 3: "calling_station"}
    stats = SessionStats()
    for _ in range(300):
        for seat, ts in game.seats.items():
            if ts.stack < 1000:
                game.rebuy(seat, 5000 - ts.stack)
        game.start_hand()
        while game.hand_in_progress:
            seat = game.to_act
            game.act(seat, decide(game.view_for_seat(seat), ARCHETYPES[styles[seat]], rng, sims=40))
        record(stats, game)
    s = stats.summary()
    nit, maniac = s[game.seats[0].name], s[game.seats[1].name]
    assert nit["hands"] == 300
    assert nit["vpip_pct"] < 25 < 45 < maniac["vpip_pct"]
    assert nit["pfr_pct"] < maniac["pfr_pct"]


def test_bomb_pots_count_chips_but_not_style():
    game = make_game({0: 1000, 1: 1000}, bomb_pot_bb=2)
    game.start_hand(RiggedDeck({0: "AsAh", 1: "7c2d"}, "AdKs9h4c5d"), bomb_pot=True)
    play_to_end(game)
    record = record_from_game(game, game.last_result, "r:1")
    assert record.bomb_pot and record.actions[0].street == "flop"
    stats = SessionStats()
    stats.record(record)
    summary = stats.summary()
    assert summary["P0"]["hands"] == 0 and summary["P0"]["net"] == 40
