"""Session stats measured from finished hands."""

import random

from app.bots.decide import decide
from app.bots.personality import ARCHETYPES
from app.data.stats import SessionStats
from app.engine.cards import RiggedDeck
from app.engine.types import Action

from helpers import make_game, play_to_end


def record(stats: SessionStats, game) -> None:
    view = game.view_for_seat(None)
    names = {p.seat: p.name for p in view.players if p.status != "out"}
    stats.record(names, view.action_log_this_hand, game.last_result)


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
