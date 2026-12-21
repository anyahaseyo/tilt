"""Play Tilt in the terminal: you against up to 5 archetype bots.

    uv run python -m app.cli --bots 5 --seed 42
    uv run python -m app.cli --auto --hands 1000      # bot-only, no prompts
"""

import argparse
import asyncio
import random
import sys

from app.bots.equity import DEFAULT_SIMS
from app.bots.personality import ARCHETYPES, random_personality
from app.engine.game import Game
from app.engine.settings import RoomSettings
from app.engine.types import Action, ActionKind, HandResult, SeatView
from app.rooms.seats import BotSeat, Seat, play_hand

BOT_NAMES = ["Ava", "Ben", "Cleo", "Dev", "Eli", "Fay", "Gus", "Hana"]
SUIT_SYMBOLS = {"c": "♣", "d": "♦", "h": "♥", "s": "♠"}
HELP = "f=fold  k=check  c=call  b N=bet to N  r N=raise to N  a=all in  q=quit"


def fmt_cards(cards) -> str:
    return " ".join(c[0] + SUIT_SYMBOLS[c[1]] for c in cards) or "-"


def render(view: SeatView) -> str:
    lines = [f"\n== Hand #{view.hand_id}  {view.street.upper()}  board: {fmt_cards(view.board)}"
             f"  pot: {view.pot}" + (f"  side pots: {list(view.side_pots)}" if view.side_pots else "")]
    for p in view.players:
        marks = ("D " if p.seat == view.button else "  ") + ("> " if p.seat == view.to_act else "  ")
        you = " (you)" if p.seat == view.my_seat else ""
        bet = f"  bet {p.bet_this_street}" if p.bet_this_street else ""
        lines.append(f"{marks}[{p.seat}] {p.name:<6}{you:<6} stack {p.stack:>6}{bet}  {p.status}")
    if view.my_hole_cards:
        lines.append(f"Your cards: {fmt_cards(view.my_hole_cards)}")
    return "\n".join(lines)


def describe(name: str, action: Action) -> str:
    kind = action.kind
    if kind in (ActionKind.BET, ActionKind.RAISE):
        return f"{name} {kind}s to {action.amount}"
    if kind is ActionKind.ALL_IN:
        return f"{name} goes all in"
    return f"{name} {kind}s"


def parse(text: str, view: SeatView) -> Action | str:
    """Return an Action, or an error message for the player."""
    parts = text.strip().lower().split()
    if not parts:
        return HELP
    cmd, args = parts[0], parts[1:]
    kinds = {"f": ActionKind.FOLD, "k": ActionKind.CHECK, "c": ActionKind.CALL,
             "b": ActionKind.BET, "r": ActionKind.RAISE, "a": ActionKind.ALL_IN}
    if cmd not in kinds:
        return HELP
    kind = kinds[cmd]
    # Be forgiving about bet vs raise and check vs call.
    if kind in (ActionKind.BET, ActionKind.RAISE):
        kind = ActionKind.RAISE if ActionKind.RAISE in view.legal_actions else ActionKind.BET
    if kind is ActionKind.CALL and ActionKind.CALL not in view.legal_actions:
        kind = ActionKind.CHECK
    if kind not in view.legal_actions:
        return f"can't {kind} now. Legal: {', '.join(view.legal_actions)}"
    if kind in (ActionKind.BET, ActionKind.RAISE):
        if len(args) != 1 or not args[0].isdigit():
            return f"say how much: {cmd} {view.min_raise}..{view.max_raise}"
        amount = int(args[0])
        if not view.min_raise <= amount <= view.max_raise:
            return f"amount must be {view.min_raise}..{view.max_raise}"
        return Action(kind, amount)
    return Action(kind)


class TerminalSeat:
    def __init__(self, name: str) -> None:
        self.name = name

    async def act(self, view: SeatView) -> Action:
        print(render(view))
        options = ", ".join(view.legal_actions)
        if view.to_call:
            options += f"  (to call: {view.to_call})"
        if view.min_raise is not None:
            options += f"  (bet/raise to {view.min_raise}..{view.max_raise})"
        while True:
            text = await asyncio.to_thread(input, f"Your move [{options}]: ")
            if text.strip().lower() == "q":
                raise KeyboardInterrupt
            result = parse(text, view)
            if isinstance(result, Action):
                return result
            print(result)


def print_result(game: Game, result: HandResult) -> None:
    print(f"-- Board: {fmt_cards(result.board)}")
    for seat, cards in sorted(result.shown_cards.items()):
        print(f"   {game.seats[seat].name} shows {fmt_cards(cards)}")
    for seat, amount in sorted(result.won.items()):
        print(f"   {game.seats[seat].name} wins {amount}")


async def run(args: argparse.Namespace) -> int:
    settings = RoomSettings(small_blind=args.sb, big_blind=args.bb, starting_stack=args.stack)
    rng = random.Random(args.seed)
    game = Game(settings, random.Random(rng.random()))
    seats: dict[int, Seat] = {}

    first_bot = 0
    if not args.auto:
        seats[0] = TerminalSeat(args.name)
        game.sit(0, args.name)
        first_bot = 1
    for i in range(args.bots):
        seat = first_bot + i
        personality = ARCHETYPES[args.archetype] if args.archetype else random_personality(rng)
        bot_rng = random.Random(rng.random())
        seats[seat] = BotSeat(BOT_NAMES[i], personality, bot_rng, sims=args.sims)
        game.sit(seat, BOT_NAMES[i], is_bot=True)

    total = game.total_chips()
    hands = args.hands if args.auto else sys.maxsize
    for _ in range(hands):
        for seat, ts in game.seats.items():
            if ts.stack == 0:
                game.rebuy(seat, settings.starting_stack)
                total += settings.starting_stack
                if not args.auto:
                    print(f"{ts.name} rebuys for {settings.starting_stack}")

        def on_action(seat: int, action: Action) -> None:
            if not args.auto and seat != 0:
                print("   " + describe(game.seats[seat].name, action))

        result = await play_hand(game, seats, on_action=on_action)
        if game.total_chips() != total:
            raise AssertionError(f"chips not conserved in hand {result.hand_id}")
        if not args.auto:
            print_result(game, result)

    if args.auto:
        print(f"Played {args.hands} hands, chips conserved every hand.")
        for seat, ts in sorted(game.seats.items()):
            bot = seats[seat]
            label = bot.personality.name if isinstance(bot, BotSeat) else "human"
            print(f"  [{seat}] {ts.name:<6} {label:<16} stack {ts.stack}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bots", type=int, default=5, help="number of bots (1-5 with you, 2-8 auto)")
    parser.add_argument("--name", default="You")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--archetype", choices=sorted(ARCHETYPES), help="make every bot this archetype")
    parser.add_argument("--sb", type=int, default=10)
    parser.add_argument("--bb", type=int, default=20)
    parser.add_argument("--stack", type=int, default=2000)
    parser.add_argument("--sims", type=int, default=DEFAULT_SIMS, help="Monte Carlo sims per bot decision")
    parser.add_argument("--auto", action="store_true", help="bots only, no prompts")
    parser.add_argument("--hands", type=int, default=1000, help="hands to play with --auto")
    args = parser.parse_args(argv)
    limit = (2, 8) if args.auto else (1, 5)
    if not limit[0] <= args.bots <= limit[1]:
        parser.error(f"--bots must be {limit[0]}-{limit[1]}")
    try:
        return asyncio.run(run(args))
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
