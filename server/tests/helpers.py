import random

from app.engine.game import Game
from app.engine.settings import RoomSettings


def make_game(stacks: dict[int, int], **settings) -> Game:
    game = Game(RoomSettings(**settings), random.Random(0))
    for seat, stack in stacks.items():
        game.sit(seat, f"P{seat}", stack)
    return game
