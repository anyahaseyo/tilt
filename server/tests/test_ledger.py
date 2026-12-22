"""The ledger (buy-ins, cash-outs, who pays whom) and hand-history export."""

from fastapi.testclient import TestClient

from app.data.export import hand_text
from app.data.hands import record_from_game
from app.engine.cards import RiggedDeck
from app.engine.game import settle_up
from app.engine.types import Action
from app.main import app

from helpers import make_game, play_to_end


def row(game, name):
    return next(r for r in game.ledger_summary()["players"] if r["name"] == name)


def test_ledger_follows_buy_ins_rebuys_host_changes_and_cash_outs():
    game = make_game({0: 1000, 1: 1000, 2: 500})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh", 2: "7c2d"}, "3h8c9dJc4s"))
    play_to_end(game)
    game.rebuy(1, 300)
    had = game.seats[2].stack
    game.set_stack(2, 600)  # the host's change counts as chips brought in (or taken off)
    assert row(game, "P1")["bought_in"] == 1300 and row(game, "P2")["bought_in"] == 500 + 600 - had
    stack = game.seats[0].stack
    game.stand(0)
    p0 = row(game, "P0")
    assert (p0["cashed_out"], p0["stack"], p0["seated"], p0["net"]) == (stack, 0, False, stack - 1000)
    game.sit(5, "P0", 400)  # back again, in another seat
    p0 = row(game, "P0")
    assert p0["bought_in"] == 1400 and p0["net"] == stack - 1000
    assert sum(r["net"] for r in game.ledger_summary()["players"]) == 0


def test_mid_hand_ledger_counts_chips_in_the_pot_as_their_owners():
    game = make_game({0: 1000, 1: 1000})
    game.start_hand()
    assert all(r["net"] == 0 for r in game.ledger_summary()["players"])


def test_settle_up_squares_everyone():
    nets = {"Ana": 500, "Ben": -300, "Cy": -250, "Dee": 50}
    transfers = settle_up(nets)
    paid = dict.fromkeys(nets, 0)
    for t in transfers:
        paid[t["from"]] -= t["amount"]
        paid[t["to"]] += t["amount"]
    assert paid == nets and len(transfers) <= len(nets) - 1
    assert settle_up({"Ana": 0}) == []


def test_hand_text_shows_only_public_cards():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh", 2: "7c2d"}, "3h8c9dJc4s"))
    game.act(game.to_act, Action.fold())  # seat 0, with the aces
    play_to_end(game)
    record = record_from_game(game, game.last_result, "r-1")
    text = hand_text(record)
    assert "Board: 3h 8c 9d Jc 4s" in text and "PREFLOP" in text and "P0 folds" in text
    assert "P1 shows Ks Kh" in text
    assert "As" not in text and "Ah" not in text  # a folded hand is never in the export


def test_export_endpoint_and_ledger_message():
    with TestClient(app) as client:
        made = client.post("/rooms", json={"bots": 1, "settings": {}}).json()
        room = app.state.rooms.get(made["room_id"])
        game = make_game({0: 1000, 1: 1000})
        game.start_hand(RiggedDeck({0: "AsAh", 1: "KsKh"}, "3h8c9dJc4s"))
        play_to_end(game)
        room.history.append(record_from_game(game, game.last_result, f"{room.id}-1"))
        as_json = client.get(f"/rooms/{room.id}/hands")
        assert as_json.status_code == 200 and as_json.json()[0]["board"] == ["3h", "8c", "9d", "Jc", "4s"]
        assert "attachment" in as_json.headers["content-disposition"]
        as_text = client.get(f"/rooms/{room.id}/hands", params={"format": "text"})
        assert as_text.text.startswith(f"Hand {room.id}-1") and "P0 +20" in as_text.text
        assert client.get("/rooms/nope/hands").status_code == 404
        with client.websocket_connect(f"/rooms/{room.id}/ws") as ws:
            ws.send_json({"type": "join", "name": "Ana"})
            seen = [ws.receive_json() for _ in range(4)]
            ledger = next(m for m in seen if m["type"] == "ledger")
            assert {r["name"] for r in ledger["players"]} == {next(iter(room.game.seats.values())).name}
