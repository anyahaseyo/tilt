"""Phase 4: the hand store and bots built from a player's hands (spec §7.4)."""

import pytest

from app.bots.personality import ARCHETYPES
from app.data.hands import HandRecord, RecordedAction, record_from_game
from app.data.profiles import FULL_TRUST_HANDS, build_personality, closest_archetype
from app.data.stats import PlayerStats
from app.data.store import Store
from app.engine.cards import RiggedDeck
from app.engine.types import Action
from helpers import make_game, play_to_end


def a_hand(i: int, players=("Ana", "Ben")) -> HandRecord:
    return HandRecord(
        source="tilt", hand_id=f"h{i}", variant="NLHE", big_blind=20, players=list(players),
        actions=[RecordedAction("preflop", players[0], "raise", 60, 1.0), RecordedAction("preflop", players[1], "fold", 0)],
        won={players[0]: 90}, net={players[0]: 20, players[1]: -20},
    )


def test_store_keeps_hands_once_and_lists_players():
    store = Store()
    assert store.add_hand(a_hand(1)) and store.add_hand(a_hand(2))
    assert not store.add_hand(a_hand(1))  # same id: not stored twice
    store.add_hand(a_hand(3, ("Ana", "Cy")))
    assert store.players() == [
        {"name": "Ana", "hands": 3, "sources": ["tilt"]},
        {"name": "Ben", "hands": 2, "sources": ["tilt"]},
        {"name": "Cy", "hands": 1, "sources": ["tilt"]},
    ]
    assert [h.hand_id for h in store.hands_for("Ben")] == ["h1", "h2"]
    assert store.hands_for("Ben")[0] == a_hand(1)


def test_store_round_trips_a_profile(tmp_path):
    store = Store(tmp_path / "t.db")
    pid = store.save_profile("like Ana", "Ana", "tilt", 300, ARCHETYPES["lag"], {"trust": 1.0})
    store.close()
    store = Store(tmp_path / "t.db")  # survives a restart
    saved = store.profile(pid)
    assert saved["personality"] == ARCHETYPES["lag"] and saved["stats"] == {"trust": 1.0}
    assert store.delete_profile(pid) and store.profile(pid) is None and not store.delete_profile(pid)


def test_rebuilding_a_players_bot_replaces_it():
    store = Store()
    first = store.save_profile("like Ana", "Ana", "tilt", 30, ARCHETYPES["lag"], {})
    second = store.save_profile("like Ana", "Ana", "tilt", 90, ARCHETYPES["tag"], {})
    store.save_profile("like Ben", "Ben", "tilt", 30, ARCHETYPES["nit"], {})
    assert store.profile(first) is None
    assert sorted(p["id"] for p in store.profiles()) == sorted([second, second + 1])


def test_a_record_holds_only_public_cards():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh", 2: "7d2c"}, "Kd9c5h3s4d"))
    game.act(game.to_act, Action.fold())
    play_to_end(game)
    record = record_from_game(game, game.last_result, "x")
    assert set(record.players) == {"P0", "P1", "P2"}
    folded = record.actions[0].player
    assert folded not in record.shown  # a folded hand is never recorded
    assert "P1" in record.shown and set(record.shown) <= set(record.players) - {folded}  # losers may muck
    assert sum(record.net.values()) == 0


def stats(hands: int, vpip: float, pfr: float, af: float) -> PlayerStats:
    return PlayerStats(hands=hands, vpip=round(vpip * hands), pfr=round(pfr * hands), bets_raises=round(af * 100), calls=100)


def test_closest_archetype():
    assert closest_archetype(stats(100, 0.6, 0.45, 5).rates()).name == "maniac"
    assert closest_archetype(stats(100, 0.12, 0.09, 1.5).rates()).name == "nit"
    assert closest_archetype(stats(100, 0.45, 0.06, 0.7).rates()).name == "calling_station"


def test_few_hands_shrink_toward_the_archetype_and_many_follow_the_player():
    # Someone between a TAG and a LAG: VPIP 27, PFR 21.
    few, notes = build_personality("Ana", stats(30, 0.27, 0.21, 2.5))
    many, _ = build_personality("Ana", stats(FULL_TRUST_HANDS * 2, 0.27, 0.21, 2.5))
    base = ARCHETYPES[notes["closest_archetype"]]
    assert notes["trust"] == 0.1 and notes["hands"] == 30
    assert abs(few.vpip - base.vpip) < abs(many.vpip - base.vpip)
    assert (many.vpip, many.pfr, many.aggression) == (0.27, 0.21, 2.5)
    assert many.name == few.name == "like Ana"
    assert many.tells == base.tells  # what hand histories can't show comes from the archetype


def test_too_few_hands_is_refused():
    with pytest.raises(ValueError, match="at least"):
        build_personality("Ana", stats(5, 0.3, 0.2, 2))
