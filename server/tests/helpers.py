import random

from app.engine.game import Game
from app.engine.settings import RoomSettings
from app.engine.types import Action


def make_game(stacks: dict[int, int], **settings) -> Game:
    game = Game(RoomSettings(**settings), random.Random(0))
    for seat, stack in stacks.items():
        game.sit(seat, f"P{seat}", stack)
    return game


def play_to_end(game: Game) -> None:
    """Everyone calls or checks down."""
    while game.hand_in_progress:
        view = game.view_for_seat(game.to_act)
        game.act(game.to_act, Action.call() if view.to_call else Action.check())
