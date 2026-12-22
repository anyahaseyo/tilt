"""Phase 4: mood (tilt, confidence), self-calibration and tells."""

import asyncio
import random
from dataclasses import replace

from app.bots.calibrate import DEFAULT_TABLE, run
from app.bots.decide import decide
from app.bots.mood import OFFSET_LIMIT, Calibration, Mood
from app.bots.personality import ARCHETYPES
from app.engine.cards import RiggedDeck
from app.engine.types import Action, ActionKind
from app.rooms.seats import time_tell
from helpers import make_game, play_to_end

TAG = ARCHETYPES["tag"]


def test_a_bad_beat_tilts_the_loser_and_cheers_the_winner():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, "7c2h3s9dKd"))  # the K comes on the river
    game.act(game.to_act, Action.all_in())
    game.act(game.to_act, Action.call())
    loser, winner = Mood(), Mood()
    loser.observe(game.view_for_seat(0), game.last_result, TAG)
    winner.observe(game.view_for_seat(1), game.last_result, TAG)
    assert loser.tilt >= 0.5
    assert any(e.startswith("bad beat") for e in loser.last_events)
    assert any(e.startswith("lost a big pot") for e in loser.last_events)
    assert winner.tilt == 0 and winner.last_events == []
    assert winner.confidence > 0 > loser.confidence


def test_folding_the_best_hand_to_a_bluff_tilts():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "7d2c", 2: "QcJc"}, "Kd9c5h3s4d"))
    while game.hand_in_progress:
        seat, view = game.to_act, game.view_for_seat(game.to_act)
        if view.street == "river" and seat == 1 and not view.to_call:
            game.act(1, Action.bet(200))
        elif view.street == "river" and seat == 0 and view.to_call:
            game.act(0, Action.fold())
        else:
            game.act(seat, Action.call() if view.to_call else Action.check())
    mood = Mood()
    mood.observe(game.view_for_seat(0), game.last_result, TAG)
    assert mood.last_events == ["folded the best hand to a bluff"]
    assert mood.tilt == 0.2


def test_tilt_decays_on_a_quiet_hand():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand(RiggedDeck({0: "7d2c", 1: "KsKh"}))
    play_to_end(game)
    mood = Mood(tilt=0.5)
    mood.observe(game.view_for_seat(0), game.last_result, TAG)
    assert round(mood.tilt, 3) == 0.45  # lost 20, not a big pot


def test_tilt_loosens_and_low_confidence_tightens():
    calm, tilted, shaken = Mood().apply(TAG), Mood(tilt=1).apply(TAG), Mood(confidence=-1).apply(TAG)
    assert calm == TAG
    assert tilted.vpip > TAG.vpip and tilted.pfr > TAG.pfr and tilted.aggression > TAG.aggression
    assert tilted.bluff_rate > TAG.bluff_rate and tilted.fold_to_cbet < TAG.fold_to_cbet
    assert shaken.vpip < TAG.vpip and shaken.pfr < TAG.pfr
    # Tilt-prone personalities move further.
    nit, maniac = ARCHETYPES["nit"], ARCHETYPES["maniac"]
    assert nit.tilt_sensitivity < maniac.tilt_sensitivity
    assert Mood(tilt=1).apply(nit).vpip / nit.vpip < Mood(tilt=1).apply(maniac).vpip / maniac.vpip


def test_calibration_steps_toward_the_target_and_stays_bounded():
    cal = Calibration()
    cal.update(TAG, played=False, raised=False)  # played tighter than the target
    assert cal.vpip_offset > 0 and cal.pfr_offset > 0
    for _ in range(1000):
        cal.update(TAG, played=True, raised=True)
    assert cal.vpip_offset == cal.pfr_offset == -OFFSET_LIMIT and cal.hands == 1001


def test_think_time_tell():
    fish, tag = ARCHETYPES["fish"], ARCHETYPES["tag"]
    trace: dict = {}
    assert time_tell(fish, 0.95, trace) < 1 and "fast" in trace["tell"]
    assert time_tell(fish, 0.1, {}) < 1
    assert time_tell(fish, 0.5, {}) > time_tell(tag, 0.5, {}) > 1
    assert time_tell(fish, 0.75, {}) == 1 and time_tell(fish, None, {}) == 1


def test_sizing_tell_opens_bigger_with_premiums():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "AdAc", 2: "KsKh"}))  # whoever opens has a premium
    view = game.view_for_seat(game.to_act)
    honest = ARCHETYPES["tag"]
    leaky = replace(honest, tells={**honest.tells, "sizing": 1.0})
    sizes = {}
    for p in (honest, leaky):
        raises = []
        for i in range(30):
            trace: dict = {}
            a = decide(view, p, random.Random(i), trace=trace)
            if a.kind is ActionKind.RAISE:
                raises.append(a.amount)
        sizes[p.tells["sizing"]] = sum(raises) / len(raises)
    assert sizes[1.0] > sizes[honest.tells["sizing"]]


def test_bets_log_their_size_as_a_share_of_the_pot():
    game = make_game({0: 1000, 1: 1000}, variant="PLO")
    game.start_hand(RiggedDeck({0: "AsAhKsKh", 1: "QdQcJdJc"}, "2c7d9h3s4d"))
    game.act(game.to_act, Action.raise_to(60))  # heads-up, the button opens: pot 30 + 10 to call
    game.act(game.to_act, Action.call())
    game.act(game.to_act, Action.bet(60))  # half of the 120 pot
    log = game.view_for_seat(None).action_log_this_hand
    assert [a.pot_fraction for a in log] == [1.0, None, 0.5]


def test_acceptance_untilted_bots_play_to_profile_and_tilt_loosens_them():
    """§9 Phase 4: over 2,000 hands each untilted bot's VPIP/PFR is within 3 points of
    its profile; tilted bots measurably loosen up."""
    table = [ARCHETYPES[n] for n in DEFAULT_TABLE]
    calm = asyncio.run(run(table, 2000, seed=3, sims=20, hold_tilt=0.0))
    tilted = asyncio.run(run(table, 500, seed=3, sims=20, hold_tilt=0.8))
    for p, (name, t) in zip(table, calm.items()):
        assert t.calm_hands == 2000
        assert abs(t.calm_vpip / 2000 - p.vpip) <= 0.03, (name, t.calm_vpip / 2000, p.vpip)
        assert abs(t.calm_pfr / 2000 - p.pfr) <= 0.03, (name, t.calm_pfr / 2000, p.pfr)
        # Tilted, every bot plays looser; clearly so for all but the steadiest (a rock
        # barely tilts).
        loose = tilted[name].tilted_vpip / tilted[name].tilted_hands
        assert loose > t.calm_vpip / 2000, name
        if p.tilt_sensitivity >= 0.3:
            assert loose > p.vpip + 0.05, (name, loose, p.vpip)
