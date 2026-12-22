"""Phase 4 acceptance check: do bots play to their profiles, and does tilt loosen them?

    uv run python -m app.bots.calibrate --hands 2000

Plays the same bot-only table three ways: with tilt held at 0 (untilted), with tilt held
high, and with live moods. Reports each bot's measured VPIP and PFR against its profile.
"""

import argparse
import asyncio
import random
from dataclasses import dataclass

from app.bots.mood import Mood
from app.bots.personality import ARCHETYPES, Personality
from app.engine.game import Game
from app.engine.settings import RoomSettings
from app.rooms.seats import BotSeat, play_hand

TILTED = 0.3
DEFAULT_TABLE = ("nit", "rock", "tag", "lag", "calling_station", "maniac")


class HeldTilt(Mood):
    """A mood whose tilt stays put; confidence and calibration still update."""

    def __init__(self, tilt: float) -> None:
        super().__init__(tilt=tilt)
        self.held = tilt

    def observe(self, view, result, p) -> None:
        super().observe(view, result, p)
        self.tilt = self.held


@dataclass
class Tally:
    calm_hands: int = 0
    calm_vpip: int = 0
    calm_pfr: int = 0
    tilted_hands: int = 0
    tilted_vpip: int = 0

    def rate(self, n: int, d: int) -> float:
        return n / d if d else float("nan")


async def run(
    personalities: list[Personality], hands: int, seed: int, sims: int = 40, hold_tilt: float | None = None
) -> dict[str, Tally]:
    """Play `hands` hands. With hold_tilt, every bot's tilt stays at that value."""
    rng = random.Random(seed)
    settings = RoomSettings()
    game = Game(settings, random.Random(rng.random()))
    seats = {}
    for i, p in enumerate(personalities):
        name = f"{p.name}#{i}"
        seats[i] = BotSeat(name, p, random.Random(rng.random()), sims=sims)
        if hold_tilt is not None:
            seats[i].mood = HeldTilt(hold_tilt)
        game.sit(i, name, settings.starting_stack, is_bot=True)
    tallies = {s.name: Tally() for s in seats.values()}
    for _ in range(hands):
        for seat, ts in game.seats.items():
            if ts.stack < settings.starting_stack // 2:  # keep stacks deep, like a cash game
                game.rebuy(seat, settings.starting_stack - ts.stack)
        state = {s.name: (s.mood.calm, s.mood.tilt >= TILTED) for s in seats.values()}
        await play_hand(game, seats)
        log = game.view_for_seat(None).action_log_this_hand
        for seat, bot in seats.items():
            pre = [a for a in log if a.seat == seat and a.street == "preflop"]
            vpip = any(a.kind.value in ("call", "bet", "raise", "all_in") for a in pre)
            pfr = any(a.kind.value in ("bet", "raise", "all_in") for a in pre)
            calm, tilted = state[bot.name]
            t = tallies[bot.name]
            if calm:
                t.calm_hands += 1
                t.calm_vpip += vpip
                t.calm_pfr += pfr
            elif tilted:
                t.tilted_hands += 1
                t.tilted_vpip += vpip
    return tallies


def report(personalities: list[Personality], calm: dict[str, Tally], tilted: dict[str, Tally], live: dict[str, Tally]) -> None:
    print(f"{'bot':18} {'untilted VPIP':>20} {'untilted PFR':>20} {'tilted VPIP':>12} {'live: % calm':>13}")
    for name, p in zip(calm, personalities):
        c, t, lv = calm[name], tilted[name], live[name]
        vpip, pfr = c.rate(c.calm_vpip, c.calm_hands), c.rate(c.calm_pfr, c.calm_hands)
        tv = t.rate(t.tilted_vpip, t.tilted_hands)
        print(
            f"{name:18} {vpip:8.1%} (aim {p.vpip:4.0%}) {pfr:8.1%} (aim {p.pfr:4.0%})"
            f" {tv:12.1%} {lv.calm_hands / max(1, lv.calm_hands + lv.tilted_hands):>12.0%}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hands", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--sims", type=int, default=40)
    args = parser.parse_args()
    table = [ARCHETYPES[n] for n in DEFAULT_TABLE]
    calm = asyncio.run(run(table, args.hands, args.seed, args.sims, hold_tilt=0.0))
    tilted = asyncio.run(run(table, args.hands, args.seed, args.sims, hold_tilt=0.8))
    live = asyncio.run(run(table, args.hands, args.seed, args.sims))
    report(table, calm, tilted, live)


if __name__ == "__main__":
    main()
