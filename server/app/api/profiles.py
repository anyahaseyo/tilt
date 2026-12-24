"""Players with stored hands, and the bot profiles built from them."""

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.data import pokernow
from app.data.profiles import build_personality
from app.data.stats import PlayerStats, add_hand
from app.data.store import Store

router = APIRouter()


def get_store(request: Request) -> Store:
    return request.app.state.store


class BuildProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    player: Annotated[str, Field(min_length=1, max_length=40)]


def _public(profile: dict) -> dict[str, Any]:
    p = profile["personality"]
    return {
        "id": profile["id"],
        "name": profile["name"],
        "based_on": profile["based_on"],
        "source": profile["source"],
        "hands": profile["hands"],
        "style": {
            "vpip_pct": round(p.vpip * 100, 1),
            "pfr_pct": round(p.pfr * 100, 1),
            "aggression": p.aggression,
            "closest_archetype": profile["stats"].get("closest_archetype"),
            "trust": profile["stats"].get("trust"),
        },
    }


class PokerNowImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv: Annotated[str, Field(min_length=1, max_length=50_000_000)]
    # Renames, old -> new, e.g. to merge "ranen" and "Ranen 2" into "Ranen".
    names: dict[Annotated[str, Field(max_length=80)], Annotated[str, Field(min_length=1, max_length=40)]] = {}
    dry_run: bool = False  # preview: what would be imported, saving nothing
    # Only a room's host may add hands: they shape every bot built from those players.
    room_id: Annotated[str, Field(max_length=64)]
    host_token: Annotated[str, Field(max_length=128)]


@router.post("/imports/pokernow")
def import_pokernow(body: PokerNowImport, request: Request) -> dict[str, Any]:
    """Hands from a PokerNow log export, for stats and for bots that play like those players.
    Importing a log again replaces its hands, so a re-import can fix names."""
    room = request.app.state.rooms.rooms.get(body.room_id)
    if room is None or not secrets.compare_digest(room.host_token, body.host_token):
        raise HTTPException(403, {"code": "not_host", "message": "only a table's host can import logs"})
    parsed = pokernow.parse(body.csv)
    hands = pokernow.rename(parsed.hands, body.names)
    saved = 0 if body.dry_run else sum(get_store(request).add_hand(h, replace=True) for h in hands)
    counts: dict[str, int] = {}
    for h in hands:
        for p in h.players:
            counts[p] = counts.get(p, 0) + 1
    return {
        "hands": len(hands),
        "saved": saved,
        "already_had": 0 if body.dry_run else len(hands) - saved,
        "players": [{"name": n, "hands": c} for n, c in sorted(counts.items(), key=lambda kv: -kv[1])],
        "skipped_hands": parsed.skipped_hands + len(parsed.hands) - len(hands),
        "unknown_lines": parsed.unknown_lines,
        "problems": parsed.problems,
    }


@router.get("/players")
def players(request: Request) -> list[dict[str, Any]]:
    """Everyone with stored hands: the people a bot can be built from."""
    return get_store(request).players()


@router.get("/profiles")
def profiles(request: Request) -> list[dict[str, Any]]:
    return [_public(p) for p in get_store(request).profiles()]


@router.post("/profiles")
def build_profile(body: BuildProfile, request: Request) -> dict[str, Any]:
    store = get_store(request)
    hands = store.hands_for(body.player)
    stats: dict[str, PlayerStats] = {}
    for hand in hands:
        add_hand(stats, hand)
    try:
        personality, notes = build_personality(body.player, stats.get(body.player, PlayerStats()))
    except ValueError as e:
        raise HTTPException(400, detail={"code": "too_few_hands", "message": str(e)}) from e
    sources = sorted({h.source for h in hands})
    profile_id = store.save_profile(personality.name, body.player, ",".join(sources), len(hands), personality, notes)
    profile = store.profile(profile_id)
    assert profile is not None
    return _public(profile)


@router.delete("/profiles/{profile_id}")
def delete_profile(profile_id: int, request: Request) -> dict[str, bool]:
    if not get_store(request).delete_profile(profile_id):
        raise HTTPException(404, detail={"code": "no_profile", "message": "no such profile"})
    return {"deleted": True}
