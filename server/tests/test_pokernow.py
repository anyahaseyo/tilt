"""PokerNow log import: a log written the way PokerNow exports it (newest row first)."""

import csv
import io

from app.data import pokernow
from app.data.stats import SessionStats
from app.data.store import Store

A, B, C = '"Alice @ a1B2"', '"Bob @ x9Y8"', '"Cy @ q7W6"'

HAND_1 = [  # a showdown: Cy's set of jacks beats Alice
    f'-- starting hand #1 (id: h1abc) (No Limit Texas Hold\'em) (dealer: {A}) --',
    f"Player stacks: #1 {A} (1000) | #2 {B} (1000) | #3 {C} (1000)",
    f"{B} posts a small blind of 10",
    f"{C} posts a big blind of 20",
    "Your hand is A♠, K♦",
    f"{A} raises to 60",
    f"{B} folds",
    f"{C} calls 60",
    "Flop:  [J♠, 8♦, 3♣]",
    f"{C} checks",
    f"{A} bets 80",
    f"{C} calls 80",
    "Turn: J♠, 8♦, 3♣ [5♥]",
    f"{C} checks",
    f"{A} checks",
    "River: J♠, 8♦, 3♣, 5♥ [K♠]",
    f"{C} bets 100",
    f"{A} calls 100",
    f"{C} shows a J♣, J♦.",
    f"{C} collected 490 from pot with Three of a Kind, J's (combination: J♣, J♦, J♠, K♠, 8♦)",
    "-- ending hand #1 --",
]
HAND_2 = [  # no showdown: an all-in shove and an uncalled bet
    f"-- starting hand #2 (id: h2def) (No Limit Texas Hold'em) (dealer: {B}) --",
    f"Player stacks: #1 {A} (760) | #2 {B} (990) | #3 {C} (1250)",
    f"{C} posts a small blind of 10",
    f"{A} posts a big blind of 20",
    f"{B} raises to 50",
    f"{C} folds",
    f"{A} raises to 760 and go all in",
    f"{B} folds",
    f"Uncalled bet of 710 returned to {A}",
    f"{A} collected 110 from pot",
    "-- ending hand #2 --",
]
HAND_3 = [  # run it twice, heads-up, all in on the flop
    f"-- starting hand #3 (id: h3ghi) (No Limit Texas Hold'em) (dealer: {A}) --",
    f"Player stacks: #1 {A} (870) | #2 {B} (940)",
    f"{A} posts a small blind of 10",
    f"{B} posts a big blind of 20",
    f"{A} calls 20",
    f"{B} checks",
    "Flop:  [2♣, 7♦, 10♥]",
    f"{B} bets 40",
    f"{A} raises to 850 and go all in",
    f"{B} calls 850",
    "All players in hand choose to run it twice.",
    "Turn: 2♣, 7♦, 10♥ [Q♠]",
    "River: 2♣, 7♦, 10♥, Q♠ [4♦]",
    "Turn (second run): 2♣, 7♦, 10♥ [A♣]",
    "River (second run): 2♣, 7♦, 10♥, A♣ [9♠]",
    f"{A} shows a 10♠, 10♦.",
    f"{B} shows a A♦, Q♦.",
    f"{A} collected 870 from pot",
    f"{B} collected 870 from pot",
    "-- ending hand #3 --",
]


def export(*hands, extra_before=(), newest_first=True) -> str:
    """Rows as PokerNow writes them: entry, at, order, newest first."""
    entries = [*extra_before, *(line for h in hands for line in h)]
    rows = [(e, f"2026-12-20T20:{i // 60:02d}:{i % 60:02d}.000Z", 1700000000000 + i * 10) for i, e in enumerate(entries)]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["entry", "at", "order"])
    w.writerows(reversed(rows) if newest_first else rows)
    return out.getvalue()


def test_parses_actions_boards_shows_and_chips():
    result = pokernow.parse(export(HAND_1, HAND_2, HAND_3))
    assert result.problems == [] and result.skipped_hands == 0
    h1, h2, h3 = result.hands
    assert (h1.hand_id, h1.variant, h1.big_blind, h1.players) == ("pokernow-h1abc", "NLHE", 20, ["Alice", "Bob", "Cy"])
    assert [(a.street, a.player, a.kind, a.amount) for a in h1.actions[:3]] == [
        ("preflop", "Alice", "raise", 60), ("preflop", "Bob", "fold", 0), ("preflop", "Cy", "call", 40)]
    assert h1.actions[4].pot_fraction == round(80 / 130, 2)  # the flop bet: 80 into 130
    assert h1.board == ["Js", "8d", "3c", "5h", "Ks"]
    assert h1.shown == {"Cy": ["Jc", "Jd"]}  # never the exporter's own "Your hand is"
    assert h1.net == {"Alice": -240, "Bob": -10, "Cy": 250} and h1.won == {"Cy": 490}
    assert h2.net == {"Alice": 60, "Bob": -50, "Cy": -10}
    assert h2.actions[2].kind == "all_in" and h2.actions[2].amount == 760 and h2.board == []
    assert h3.boards == [["2c", "7d", "Th", "Qs", "4d"], ["2c", "7d", "Th", "Ac", "9s"]]
    assert h3.net == {"Alice": 0, "Bob": 0}
    assert result.players() == {"Alice": 3, "Bob": 3, "Cy": 2}


def test_calls_written_as_chips_added_are_understood_too():
    added = [line.replace(f"{C} calls 60", f"{C} calls 40") for line in HAND_1]
    (hand,) = pokernow.parse(export(added)).hands
    assert hand.net == {"Alice": -240, "Bob": -10, "Cy": 250}


def test_oldest_first_logs_and_logs_without_an_order_column():
    assert len(pokernow.parse(export(HAND_1, HAND_2, newest_first=False)).hands) == 2
    plain = "\n".join(f'"{line.replace(chr(34), chr(34) * 2)}"' for line in reversed(HAND_1 + HAND_2))
    assert [h.hand_id for h in pokernow.parse(plain).hands] == ["pokernow-h1abc", "pokernow-h2def"]


def test_partial_hands_unknown_lines_and_broken_chips_are_reported():
    cut = HAND_2[3:]  # the export started mid-hand
    odd = HAND_1[:5] + [f"{A} does a little dance"] + HAND_1[5:]
    broken = [line.replace("collected 490", "collected 900") for line in HAND_1]
    broken[0] = broken[0].replace("h1abc", "h1bad")
    result = pokernow.parse(export(cut, odd, broken))
    assert [h.hand_id for h in result.hands] == ["pokernow-h1abc"]
    assert result.unknown_lines == 1 and result.skipped_hands == 1
    assert any("does a little dance" in p for p in result.problems)
    assert any("don't add up" in p for p in result.problems)


def test_renames_merge_spellings():
    hands = pokernow.parse(export(HAND_1, HAND_2)).hands
    renamed = pokernow.rename(hands, {"Cy": "Cyrus", "Bob": "Robert"})
    assert renamed[0].players == ["Alice", "Robert", "Cyrus"]
    assert renamed[0].net["Cyrus"] == 250 and renamed[0].shown == {"Cyrus": ["Jc", "Jd"]}
    assert {a.player for a in renamed[1].actions} == {"Robert", "Cyrus", "Alice"}
    # Renaming two people in the same hand to one name would merge their chips: those hands are left out.
    assert pokernow.rename(hands, {"Bob": "Alice"}) == []


def test_imported_hands_feed_stats_and_are_stored_once():
    hands = pokernow.parse(export(HAND_1, HAND_2, HAND_3)).hands
    stats = SessionStats()
    for h in hands:
        stats.record(h)
    alice = stats.summary()["Alice"]
    assert alice["hands"] == 3 and alice["vpip_pct"] == 100.0
    store = Store(":memory:")
    assert sum(store.add_hand(h) for h in hands) == 3
    assert sum(store.add_hand(h) for h in hands) == 0  # importing the same log again adds nothing
    assert len(store.hands_for("Alice", source="pokernow")) == 3


def test_import_endpoint_needs_a_host_previews_renames_and_replaces():
    from fastapi.testclient import TestClient

    from app.main import app

    text = export(HAND_1, HAND_2, HAND_3)
    with TestClient(app) as client:
        made = client.post("/rooms", json={"bots": 0}).json()
        host = {"room_id": made["room_id"], "host_token": made["host_token"]}
        post = lambda **body: client.post("/imports/pokernow", json={"csv": text, **host, **body})  # noqa: E731
        bad = client.post("/imports/pokernow", json={"csv": text, "room_id": made["room_id"], "host_token": "nope"})
        assert bad.status_code == 403 and bad.json()["detail"]["code"] == "not_host"
        preview = post(dry_run=True).json()
        assert preview["hands"] == 3 and preview["saved"] == 0
        assert preview["players"][0] == {"name": "Alice", "hands": 3}
        first = post().json()
        assert first["saved"] + first["already_had"] == 3
        # Importing again with a rename replaces those hands under the new name.
        again = post(names={"Cy": "Cyrus"}).json()
        assert again["saved"] == 0 and again["already_had"] == 3
        players = {p["name"]: p for p in client.get("/players").json()}
        assert players["Cyrus"]["hands"] >= 2 and "Cy" not in players
        assert client.post("/imports/pokernow", json={"csv": "", **host}).status_code == 422


def test_logs_played_in_cents():
    cents = [line.replace("of 10", "of 0.10").replace("of 20", "of 0.20") for line in HAND_1]
    cents = [line.replace("raises to 60", "raises to 0.60").replace("calls 60", "calls 0.60") for line in cents]
    cents = [line.replace("bets 80", "bets 0.80").replace("calls 80", "calls 0.80") for line in cents]
    cents = [line.replace("bets 100", "bets 1.00").replace("calls 100", "calls 1.00") for line in cents]
    cents = [line.replace("collected 490", "collected 4.90").replace("(1000)", "(10.00)") for line in cents]
    (hand,) = pokernow.parse(export(cents)).hands
    assert hand.big_blind == 20  # counted in cents
    assert hand.net == {"Alice": -240, "Bob": -10, "Cy": 250}


def test_ids_with_dashes_and_first_run_labels():
    dashed = [HAND_1[0].replace("(id: h1abc)", "(id: h1-a_b)").replace("No Limit Texas Hold'em", "Pot Limit Omaha Hi")]
    (hand,) = pokernow.parse(export(dashed + HAND_1[1:])).hands
    assert hand.hand_id == "pokernow-h1-a_b" and hand.variant.startswith("PLO")
    labelled = [line.replace("Turn: ", "Turn (first run): ").replace("River: ", "River (first run): ") for line in HAND_3]
    result = pokernow.parse(export(labelled))
    assert result.unknown_lines == 0
    assert result.hands[0].boards == [["2c", "7d", "Th", "Qs", "4d"], ["2c", "7d", "Th", "Ac", "9s"]]
