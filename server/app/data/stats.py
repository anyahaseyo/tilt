"""Player stats measured from the hands a room has played.

Only public information goes in: who was dealt in, the action log, who went to showdown
and the chip results. The same numbers will feed Phase 4's profile builder.
"""

from dataclasses import dataclass

from app.engine.types import ActionKind, HandResult, LoggedAction

AGGRESSIVE = (ActionKind.BET, ActionKind.RAISE, ActionKind.ALL_IN)


@dataclass
class PlayerStats:
    hands: int = 0
    vpip: int = 0  # put money in preflop voluntarily (call, bet or raise; not just a blind)
    pfr: int = 0  # raised preflop
    saw_flop: int = 0
    showdowns: int = 0
    won: int = 0  # hands with chips won from a pot
    bets_raises: int = 0  # postflop
    calls: int = 0  # postflop
    net: int = 0

    def summary(self) -> dict:
        def pct(n: int, d: int) -> float | None:
            return round(100 * n / d, 1) if d else None

        return {
            "hands": self.hands,
            "vpip_pct": pct(self.vpip, self.hands),
            "pfr_pct": pct(self.pfr, self.hands),
            "aggression": round(self.bets_raises / self.calls, 2) if self.calls else None,
            "wtsd_pct": pct(self.showdowns, self.saw_flop),
            "won_pct": pct(self.won, self.hands),
            "net": self.net,
        }


class SessionStats:
    """Per-player stats for one room, keyed by name (people change seats)."""

    def __init__(self) -> None:
        self.players: dict[str, PlayerStats] = {}

    def record(self, names: dict[int, str], log: list[LoggedAction] | tuple[LoggedAction, ...], result: HandResult) -> None:
        """Add one finished hand. `names` maps each seat dealt in to its player's name."""
        for seat, name in names.items():
            s = self.players.setdefault(name, PlayerStats())
            mine = [a for a in log if a.seat == seat]
            pre = [a for a in mine if a.street == "preflop"]
            post = [a for a in mine if a.street != "preflop"]
            s.hands += 1
            s.vpip += any(a.kind in (ActionKind.CALL, *AGGRESSIVE) for a in pre)
            s.pfr += any(a.kind in AGGRESSIVE for a in pre)
            folded_preflop = any(a.kind is ActionKind.FOLD for a in pre)
            reached_flop = not folded_preflop and (len(result.board) >= 3 or any(a.street != "preflop" for a in log))
            s.saw_flop += reached_flop
            s.showdowns += seat in result.shown_cards
            s.won += result.won.get(seat, 0) > 0
            s.bets_raises += sum(a.kind in AGGRESSIVE for a in post)
            s.calls += sum(a.kind is ActionKind.CALL for a in post)
            s.net += result.net.get(seat, 0)

    def summary(self) -> dict[str, dict]:
        return {name: s.summary() for name, s in self.players.items()}
