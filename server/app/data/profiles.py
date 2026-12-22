"""Build a bot personality from a player's measured stats (spec §7.4).

With few hands the measurements are noisy, so each stat is blended toward the closest
archetype, weighted by sample size: weight = hands / FULL_TRUST_HANDS, capped at 1.
Stats a hand history can't show (bluff rate, tilt, tells) come from that archetype,
with the bluff rate scaled by how much more or less aggressive the player is.
"""

from dataclasses import replace

from app.bots.personality import ARCHETYPES, Personality

from .stats import SIZE_BUCKETS, PlayerStats

FULL_TRUST_HANDS = 300
MIN_HANDS = 20


def closest_archetype(rates: dict[str, float | None]) -> Personality:
    """The archetype nearest in VPIP, PFR and aggression."""
    vpip = rates["vpip"] or 0.0
    pfr = rates["pfr"] or 0.0
    af = rates["aggression"] if rates["aggression"] is not None else 1.5

    def distance(p: Personality) -> float:
        return (p.vpip - vpip) ** 2 + (p.pfr - pfr) ** 2 + ((p.aggression - af) / 5) ** 2

    return min(ARCHETYPES.values(), key=distance)


def build_personality(player: str, stats: PlayerStats) -> tuple[Personality, dict]:
    """The personality, plus notes on how it was built (shown in the UI)."""
    if stats.hands < MIN_HANDS:
        raise ValueError(f"{player} has {stats.hands} hands; at least {MIN_HANDS} are needed")
    rates = stats.rates()
    base = closest_archetype(rates)
    weight = min(1.0, stats.hands / FULL_TRUST_HANDS)

    def blend(name: str, observed: float | None, cap: float = 1.0) -> float:
        prior = getattr(base, name)
        if observed is None:
            return prior
        return min(cap, weight * observed + (1 - weight) * prior)

    vpip = blend("vpip", rates["vpip"], 0.95)
    pfr = min(vpip, blend("pfr", rates["pfr"], 0.95))
    aggression = blend("aggression", rates["aggression"], 10.0)
    sizing = dict(base.sizing)
    total = sum(stats.sizes.values())
    if total >= 10:  # enough bets to trust their sizes
        observed = {b: stats.sizes.get(b, 0) / total for b in SIZE_BUCKETS if stats.sizes.get(b)}
        prior_total = sum(base.sizing.values())
        sizing = {
            b: round(weight * observed.get(b, 0) + (1 - weight) * base.sizing.get(b, 0) / prior_total, 3)
            for b in set(observed) | set(base.sizing)
        }
        sizing = {b: w for b, w in sizing.items() if w > 0}

    personality = replace(
        base,
        name=f"like {player}",
        vpip=round(vpip, 3),
        pfr=round(pfr, 3),
        three_bet=round(min(pfr, blend("three_bet", rates["three_bet"])), 3),
        aggression=round(aggression, 2),
        cbet=round(blend("cbet", rates["cbet"]), 3),
        fold_to_cbet=round(blend("fold_to_cbet", rates["fold_to_cbet"]), 3),
        wtsd=round(blend("wtsd", rates["wtsd"]), 3),
        bluff_rate=round(min(0.9, base.bluff_rate * aggression / base.aggression), 3),
        sizing=sizing,
    )
    notes = {
        "hands": stats.hands,
        "trust": round(weight, 2),
        "closest_archetype": base.name,
        "measured": stats.summary(),
    }
    return personality, notes
