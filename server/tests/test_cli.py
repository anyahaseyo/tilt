from app.cli import main, parse
from app.engine.types import Action

from helpers import make_game


def test_parse_commands():
    game = make_game({0: 1000, 1: 1000, 2: 1000})
    game.start_hand()
    view = game.view_for_seat(0)
    assert parse("c", view) == Action.call()
    assert parse("f", view) == Action.fold()
    assert parse("r 60", view) == Action.raise_to(60)
    assert parse("b 60", view) == Action.raise_to(60)  # bet means raise when facing a bet
    assert parse("a", view) == Action.all_in()
    assert isinstance(parse("k", view), str)  # can't check facing the big blind
    assert isinstance(parse("r 30", view), str)  # below min raise
    assert isinstance(parse("r", view), str)
    assert isinstance(parse("xyz", view), str)


def test_auto_mode_runs(capsys):
    assert main(["--auto", "--hands", "30", "--bots", "4", "--seed", "1", "--sims", "30"]) == 0
    assert "chips conserved" in capsys.readouterr().out
