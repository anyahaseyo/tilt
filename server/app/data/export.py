"""Hand histories as readable text, for the room's export.

Built from HandRecords, so they hold only what the whole table saw: never a mucked hand.
"""

from app.data.hands import HandRecord

_VERBS = {"fold": "folds", "check": "checks", "call": "calls", "bet": "bets", "raise": "raises to", "all_in": "is all in to"}


def hand_text(hand: HandRecord) -> str:
    title = f"Hand {hand.hand_id} · {hand.variant} · big blind {hand.big_blind}"
    lines = [title + (" · bomb pot" if hand.bomb_pot else ""), "Players: " + ", ".join(hand.players)]
    street = None
    for a in hand.actions:
        if a.street != street:
            street = a.street
            lines.append(street.upper())
        verb = _VERBS.get(a.kind, a.kind)
        amount = f" {a.amount}" if a.kind not in ("fold", "check") else ""
        lines.append(f"  {a.player} {verb}{amount}")
    boards = hand.boards or ([hand.board] if hand.board else [])
    for i, board in enumerate(boards):
        label = "Board" if len(boards) == 1 else f"Board {i + 1}"
        lines.append(f"{label}: {' '.join(board)}")
    for name, cards in hand.shown.items():
        lines.append(f"{name} shows {' '.join(cards)}")
    for name, chips in hand.won.items():
        lines.append(f"{name} wins {chips}")
    lines.append("Net: " + ", ".join(f"{n} {v:+d}" for n, v in hand.net.items()))
    return "\n".join(lines)


def history_text(hands: list[HandRecord]) -> str:
    return "\n\n".join(hand_text(h) for h in hands) + "\n"
