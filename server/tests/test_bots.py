import asyncio
import random
from dataclasses import fields

import pytest

from app.bots.decide import decide, legalize
from app.bots.equity import estimate_equity
from app.bots.personality import ARCHETYPES, Personality, random_personality
from app.bots.preflop import PERCENTILE, hand_class, percentile
from app.bots.preflop_chart import CHART
from app.engine.cards import Deck, RiggedDeck
from app.engine.types import Action, ActionKind
from app.rooms.seats import BotSeat, play_hand

from helpers import make_game

RATES = ("vpip", "pfr", "three_bet", "cbet", "fold_to_cbet", "bluff_rate", "wtsd", "tilt_sensitivity")


# ---- personalities ----


def test_archetype_presets():
    assert set(ARCHETYPES) == {"nit", "tag", "lag", "calling_station", "maniac", "fish", "rock"}
    for p in ARCHETYPES.values():
        assert all(0 <= getattr(p, r) <= 1 for r in RATES)
        assert p.three_bet <= p.pfr <= p.vpip
        assert p.aggression > 0 and p.sizing and all(w > 0 for w in p.sizing.values())


def test_random_personality_jitters_within_15_percent():
    rng = random.Random(3)
    for _ in range(200):
        p = random_personality(rng)
        base = ARCHETYPES[p.name]
        assert p.three_bet <= p.pfr <= p.vpip
        for f in fields(Personality):
            value = getattr(p, f.name)
            if isinstance(value, float) and f.name not in ("pfr", "three_bet"):
                assert 0.85 * getattr(base, f.name) - 1e-9 <= value <= 1.15 * getattr(base, f.name) + 1e-9


def test_random_personality_is_seeded():
    assert random_personality(random.Random(5)) == random_personality(random.Random(5))


# ---- preflop chart ----


def test_chart_covers_all_169_hands():
    assert len(CHART) == len(set(CHART)) == 169
    assert CHART[0] == "AA" and CHART[1] == "KK"
    assert CHART.index("AKs") < CHART.index("AKo") < CHART.index("72o")
    assert abs(PERCENTILE[CHART[-1]] - 1.0) < 1e-12


def test_hand_class_and_percentile():
    assert hand_class(("Kd", "As")) == "AKo"
    assert hand_class(("7h", "8h")) == "87s"
    assert hand_class(("Tc", "Td")) == "TT"
    assert percentile(("As", "Ah")) == 6 / 1326
    assert percentile(("As", "Kh")) > percentile(("As", "Ks"))


# ---- equity ----


def test_aces_vs_one_random_hand():
    eq = estimate_equity(("As", "Ah"), (), 1, random.Random(1), sims=4000)
    assert 0.82 <= eq <= 0.88


def test_equity_extremes_and_determinism():
    royal = ("Ts", "Js", "Qs")
    assert estimate_equity(("As", "Ks"), royal, 3, random.Random(1), sims=200) == 1.0
    a = estimate_equity(("7h", "2c"), ("Ah", "Kd", "9s"), 2, random.Random(9), sims=300)
    b = estimate_equity(("7h", "2c"), ("Ah", "Kd", "9s"), 2, random.Random(9), sims=300)
    assert a == b and a < 0.2


# ---- decide ----


def test_decide_always_returns_a_legal_action():
    rng = random.Random(2)
    game = make_game({s: 2000 for s in range(6)})
    personalities = [random_personality(rng) for _ in range(6)] + list(ARCHETYPES.values())
    decisions = 0
    for hand in range(150):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 2000)
        game.start_hand()
        while game.hand_in_progress:
            seat = game.to_act
            view = game.view_for_seat(seat)
            action = decide(view, personalities[(seat + hand) % len(personalities)], rng, sims=40)
            assert action.kind in view.legal_actions
            if action.kind in (ActionKind.BET, ActionKind.RAISE):
                assert view.min_raise <= action.amount <= view.max_raise
            game.act(seat, action)
            decisions += 1
    assert decisions > 500


def test_legalize_clamps_to_legal_actions():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand()
    view = game.view_for_seat(0)  # facing the big blind
    assert legalize(view, Action.raise_to(10**6)) == Action.raise_to(1000)
    assert legalize(view, Action.raise_to(1)) == Action.raise_to(40)
    assert legalize(view, Action.check()) == Action.fold()
    assert legalize(view, Action.bet(100)) == Action.raise_to(100)
    game.act(0, Action.call())
    game.act(1, Action.call())
    view = game.view_for_seat(2)  # big blind option
    assert legalize(view, Action.fold()) == Action.check()
    assert legalize(view, Action.call()) == Action.check()


def test_premium_hands_raise_and_trash_folds_preflop():
    rng = random.Random(0)
    for name, p in ARCHETYPES.items():
        # 6-handed, button 0, so seat 3 is first to act (UTG).
        game = make_game({s: 2000 for s in range(6)})
        game.start_hand(RiggedDeck({3: "AsAh", 4: "7c2d"}))
        view = game.view_for_seat(3)
        assert decide(view, p, rng).kind in (ActionKind.RAISE, ActionKind.ALL_IN), name
        game.act(3, Action.raise_to(60))
        assert decide(game.view_for_seat(4), p, rng).kind is ActionKind.FOLD, name


def test_looser_archetypes_open_more_hands():
    def open_rate(p: Personality) -> float:
        deal_rng, rng = random.Random(4), random.Random(5)
        played = 0
        for _ in range(600):
            game = make_game({s: 2000 for s in range(6)})
            game.start_hand(Deck(deal_rng))
            view = game.view_for_seat(game.to_act)  # first to act, unopened pot
            played += decide(view, p, rng).kind is not ActionKind.FOLD
        return played / 600

    rates = [open_rate(ARCHETYPES[n]) for n in ("nit", "tag", "lag", "maniac")]
    assert rates == sorted(rates) and rates[0] < rates[-1] / 3


@pytest.mark.parametrize("name", sorted(ARCHETYPES))
def test_bot_seat_plays_through_the_seat_protocol(name):
    game = make_game({0: 2000, 1: 2000, 2: 2000})
    seats = {s: BotSeat(f"B{s}", ARCHETYPES[name], random.Random(s), sims=30) for s in game.seats}
    for _ in range(20):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 2000)
        asyncio.run(play_hand(game, seats))


# ---- PLO ----


def test_plo_preflop_percentile_orders_hands_sensibly():
    from app.bots.omaha import plo_percentile

    aakk_ds = plo_percentile(("As", "Ad", "Ks", "Kd"))
    rundown = plo_percentile(("9h", "8h", "7d", "6d"))
    junk = plo_percentile(("2c", "7d", "Kh", "4s"))
    quads = plo_percentile(("2c", "2d", "2h", "2s"))
    assert aakk_ds < 0.01 < rundown < 0.3 < 0.8 < junk <= quads <= 1.0


def test_omaha_rank_uses_exactly_two_hole_cards():
    from treys import Card

    from app.bots.omaha import omaha_rank

    board = [Card.new(c) for c in ("As", "7s", "2s", "9s", "Kc")]
    one_spade = [Card.new(c) for c in ("Ks", "2c", "3d", "4h")]
    two_spades = [Card.new(c) for c in ("Qs", "Js", "3d", "4h")]
    aces = [Card.new(c) for c in ("Ah", "Ad", "8c", "8d")]
    assert omaha_rank(two_spades, board) < omaha_rank(aces, board) < omaha_rank(one_spade, board)


def test_plo_equity():
    eq = estimate_equity(("As", "Ad", "Ks", "Kd"), (), 1, random.Random(1), sims=3000)
    assert 0.6 <= eq <= 0.75  # double-suited AAKK vs a random PLO hand


@pytest.mark.parametrize("variant", ["PLO", "PLO5", "PLO6"])
def test_decide_is_legal_in_plo(variant):
    rng = random.Random(8)
    game = make_game({s: 2000 for s in range(5)}, variant=variant, max_seats=6)
    personalities = list(ARCHETYPES.values())
    for hand in range(60):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, 2000)
        game.start_hand()
        while game.hand_in_progress:
            seat = game.to_act
            view = game.view_for_seat(seat)
            action = decide(view, personalities[(seat + hand) % 7], rng, sims=100)
            assert action.kind in view.legal_actions
            game.act(seat, action)
