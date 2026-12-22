"""Player stats measured from hand records (spec §7.4).

Only public information goes in (HandRecord holds nothing else). Each stat counts how
often a player took an action out of the times they had the chance:

- VPIP: put money in preflop voluntarily (call, bet or raise; a blind alone isn't).
- PFR: raised preflop.  3-bet: re-raised when facing exactly one raise preflop.
- AF: postflop bets and raises per call.
- C-bet: as the last preflop raiser, bet the flop when checked to (or first to act).
- Fold to c-bet: folded to that flop c-bet.
- WTSD: reached showdown after seeing the flop.  W$SD: won chips at showdown.
- Sizing: postflop bets and raises as shares of the pot.
"""

from collections import Counter
from dataclasses import dataclass, field

from .hands import HandRecord

AGGRESSIVE = ("bet", "raise", "all_in")
SIZE_BUCKETS = (0.33, 0.5, 0.75, 1.0, 1.5)


@dataclass
class PlayerStats:
    hands: int = 0
    vpip: int = 0
    pfr: int = 0
    three_bet_chances: int = 0
    three_bets: int = 0
    cbet_chances: int = 0
    cbets: int = 0
    fold_to_cbet_chances: int = 0
    folds_to_cbet: int = 0
    saw_flop: int = 0
    showdowns: int = 0
    showdowns_won: int = 0
    won: int = 0  # hands with chips won
    bets_raises: int = 0  # postflop
    calls: int = 0  # postflop
    net: int = 0
    net_bb: float = 0.0
    sizes: Counter = field(default_factory=Counter)  # bucketed pot fractions

    def rates(self) -> dict[str, float | None]:
        """Each stat as a share 0..1 (None with no chances yet); aggression as a ratio."""
        def r(n: int, d: int) -> float | None:
            return n / d if d else None

        return {
            "vpip": r(self.vpip, self.hands),
            "pfr": r(self.pfr, self.hands),
            "three_bet": r(self.three_bets, self.three_bet_chances),
            "aggression": self.bets_raises / self.calls if self.calls else (float(self.bets_raises) or None),
            "cbet": r(self.cbets, self.cbet_chances),
            "fold_to_cbet": r(self.folds_to_cbet, self.fold_to_cbet_chances),
            "wtsd": r(self.showdowns, self.saw_flop),
            "wsd": r(self.showdowns_won, self.showdowns),
        }

    def summary(self) -> dict:
        rates = self.rates()

        def pct(v: float | None) -> float | None:
            return None if v is None else round(100 * v, 1)

        return {
            "hands": self.hands,
            "vpip_pct": pct(rates["vpip"]),
            "pfr_pct": pct(rates["pfr"]),
            "three_bet_pct": pct(rates["three_bet"]),
            "aggression": None if rates["aggression"] is None else round(rates["aggression"], 2),
            "cbet_pct": pct(rates["cbet"]),
            "fold_to_cbet_pct": pct(rates["fold_to_cbet"]),
            "wtsd_pct": pct(rates["wtsd"]),
            "wsd_pct": pct(rates["wsd"]),
            "won_pct": pct(self.won / self.hands if self.hands else None),
            "bb_per_100": round(100 * self.net_bb / self.hands, 1) if self.hands else None,
            "net": self.net,
        }


def _bucket(fraction: float) -> float:
    return min(SIZE_BUCKETS, key=lambda b: abs(b - fraction))


def add_hand(stats: dict[str, PlayerStats], hand: HandRecord) -> None:
    """Count one hand into `stats` (name -> PlayerStats)."""
    pre = [a for a in hand.actions if a.street == "preflop"]
    flop = [a for a in hand.actions if a.street == "flop"]
    saw_flop_players = {a.player for a in hand.actions if a.street != "preflop"}
    if len(hand.board) >= 3:  # an all-in runout: everyone not folded saw it
        folded_pre = {a.player for a in pre if a.kind == "fold"}
        saw_flop_players |= {p for p in hand.players if p not in folded_pre}
    raisers = [a.player for a in pre if a.kind in AGGRESSIVE]
    pfr_player = raisers[-1] if raisers else None
    first_flop_bet = next((i for i, a in enumerate(flop) if a.kind in AGGRESSIVE), None)
    cbet = first_flop_bet is not None and flop[first_flop_bet].player == pfr_player

    for name in hand.players:
        s = stats.setdefault(name, PlayerStats())
        net = hand.net.get(name, 0)
        s.net += net
        s.net_bb += net / max(1, hand.big_blind)
        if hand.bomb_pot:  # nobody chose to play it: count the chips only, not the style
            continue
        s.hands += 1
        mine_pre = [a for a in pre if a.player == name]
        s.vpip += any(a.kind in ("call", *AGGRESSIVE) for a in mine_pre)
        s.pfr += any(a.kind in AGGRESSIVE for a in mine_pre)

        # 3-bet: my first preflop decision after exactly one raise, before I raised.
        raises_before = 0
        for a in pre:
            if a.player == name:
                if raises_before == 1:
                    s.three_bet_chances += 1
                    s.three_bets += a.kind in AGGRESSIVE
                break
            raises_before += a.kind in AGGRESSIVE

        if name in saw_flop_players:
            s.saw_flop += 1
            if name == pfr_player and flop:
                # A c-bet chance: nobody bet before my first flop action.
                my_first = next((i for i, a in enumerate(flop) if a.player == name), None)
                if my_first is not None and (first_flop_bet is None or first_flop_bet >= my_first):
                    s.cbet_chances += 1
                    s.cbets += first_flop_bet == my_first
            elif cbet:
                reply = next((a for a in flop[first_flop_bet + 1 :] if a.player == name), None)
                if reply is not None:
                    s.fold_to_cbet_chances += 1
                    s.folds_to_cbet += reply.kind == "fold"

        for a in hand.actions:
            if a.player != name or a.street == "preflop":
                continue
            if a.kind in AGGRESSIVE:
                s.bets_raises += 1
                if a.pot_fraction:
                    s.sizes[_bucket(a.pot_fraction)] += 1
            elif a.kind == "call":
                s.calls += 1

        if name in hand.shown:
            s.showdowns += 1
            s.showdowns_won += hand.won.get(name, 0) > 0
        s.won += hand.won.get(name, 0) > 0


class SessionStats:
    """Stats for one room, keyed by player name (people change seats)."""

    def __init__(self) -> None:
        self.players: dict[str, PlayerStats] = {}

    def record(self, hand: HandRecord) -> None:
        add_hand(self.players, hand)

    def summary(self) -> dict[str, dict]:
        return {name: s.summary() for name, s in self.players.items()}
