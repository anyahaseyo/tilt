"""Players with stored hands, and the bot profiles built from them."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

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
