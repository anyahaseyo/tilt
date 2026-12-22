"""Static bot personalities (spec §7.1) and the archetype presets."""

import random
from dataclasses import dataclass, field, fields, replace

DEFAULT_SIZING = {0.33: 1.0, 0.5: 2.0, 0.75: 2.0, 1.0: 1.0}


@dataclass(frozen=True)
class Personality:
    name: str
    vpip: float  # share of hands voluntarily played
    pfr: float  # share of hands raised preflop, <= vpip
    three_bet: float  # share of hands 3-bet when facing a raise
    aggression: float  # (bets + raises) / calls postflop
    cbet: float  # continuation-bet frequency
    fold_to_cbet: float
    bluff_rate: float  # chance to bet/raise with low equity
    wtsd: float  # went to showdown, used as a stickiness cap
    sizing: dict[float, float] = field(default_factory=lambda: dict(DEFAULT_SIZING))
    tilt_sensitivity: float = 0.5  # used from Phase 4
    tells: dict[str, float] = field(default_factory=lambda: {"time": 0.0, "sizing": 0.0})


# Stats that are probabilities and must stay within 0..1.
_RATES = ("vpip", "pfr", "three_bet", "cbet", "fold_to_cbet", "bluff_rate", "wtsd", "tilt_sensitivity")

ARCHETYPES: dict[str, Personality] = {
    p.name: p
    for p in (
        Personality("nit", 0.12, 0.09, 0.03, 1.5, 0.55, 0.65, 0.03, 0.22,
                    sizing={0.5: 1.0, 0.75: 2.0}, tilt_sensitivity=0.2,
                    tells={"time": 0.4, "sizing": 0.2}),
        Personality("rock", 0.16, 0.06, 0.02, 1.0, 0.45, 0.55, 0.02, 0.28,
                    sizing={0.33: 1.0, 0.5: 2.0}, tilt_sensitivity=0.1,
                    tells={"time": 0.3, "sizing": 0.5}),
        Personality("tag", 0.22, 0.18, 0.07, 3.0, 0.70, 0.50, 0.10, 0.27,
                    tilt_sensitivity=0.4, tells={"time": 0.1, "sizing": 0.1}),
        Personality("lag", 0.32, 0.26, 0.11, 3.5, 0.75, 0.40, 0.18, 0.30,
                    sizing={0.5: 1.0, 0.75: 2.0, 1.0: 1.5}, tilt_sensitivity=0.5,
                    tells={"time": 0.2, "sizing": 0.1}),
        Personality("calling_station", 0.45, 0.06, 0.02, 0.7, 0.35, 0.20, 0.03, 0.45,
                    sizing={0.33: 2.0, 0.5: 1.0}, tilt_sensitivity=0.3,
                    tells={"time": 0.5, "sizing": 0.3}),
        Personality("maniac", 0.60, 0.45, 0.20, 5.0, 0.90, 0.25, 0.35, 0.38,
                    sizing={0.75: 1.0, 1.0: 2.0, 1.5: 1.0}, tilt_sensitivity=0.8,
                    tells={"time": 0.2, "sizing": 0.4}),
        Personality("fish", 0.40, 0.10, 0.03, 1.2, 0.45, 0.35, 0.08, 0.38,
                    sizing={0.33: 1.0, 0.5: 1.0, 1.0: 1.0}, tilt_sensitivity=0.7,
                    tells={"time": 0.6, "sizing": 0.7}),
    )
}


def random_personality(rng: random.Random, jitter: float = 0.15) -> Personality:
    """Pick an archetype and scale each stat by a random factor in 1 ± jitter."""
    base = ARCHETYPES[rng.choice(sorted(ARCHETYPES))]
    changes = {}
    for f in fields(Personality):
        value = getattr(base, f.name)
        if isinstance(value, float):
            value *= rng.uniform(1 - jitter, 1 + jitter)
            if f.name in _RATES:
                value = min(1.0, max(0.0, value))
            changes[f.name] = value
    tells = {k: min(1.0, v * rng.uniform(1 - jitter, 1 + jitter)) for k, v in base.tells.items()}
    p = replace(base, **changes, tells=tells)
    pfr = min(p.pfr, p.vpip)
    return replace(p, pfr=pfr, three_bet=min(p.three_bet, pfr))
