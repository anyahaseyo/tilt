# Tilt — poker with human-like bots

Self-hosted, PokerNow-style poker web app. Friends join a room by link; empty seats are filled by bots that play with distinct personalities (built from real hand data or archetypes) and simulated emotion (tilt, fear, confidence). Play chips only.

Full spec: `docs/SPEC.md`. Read only the section you need for the current task.

## Stack
- Server: Python 3.12, FastAPI, WebSockets, `pokerkit` (game state), `treys` (fast hand eval for equity sims), pytest. Package manager: `uv`.
- Web: React + Vite + TypeScript.
- Storage: in-memory rooms; SQLite for hand histories and bot profiles (Phase 4+).

## Layout
```
server/app/engine/   game wrapper, RoomSettings, per-seat views
server/app/rooms/    room manager, seats, timers, host controls
server/app/bots/     Personality, Mood, decide(), equity
server/app/data/     hand-history import, stat computation, profile builder
server/app/api/      HTTP + WebSocket endpoints
server/tests/
web/src/
```

## Non-negotiable rules
1. Server is authoritative. Clients send intents; the server validates every action.
2. Never send a player another player's hole cards or the deck. Every outbound state goes through `view_for_seat(seat)`.
3. Bots use the same `Seat` interface as humans: they receive a `SeatView`, return an `Action`. No bot reads hidden state.
4. Every room rule lives in `RoomSettings`. No hard-coded blinds, stacks, timers or variants.
5. All randomness goes through injectable, seedable RNGs so tests are reproducible.
6. Engine changes need tests, especially side pots, split pots and all-in runouts.

## pokerkit notes (learned in Phase 0)
- Automate `RUNOUT_COUNT_SELECTION` unless the room has run-it-twice on; otherwise an all-in hand stalls waiting for that choice.
- In tests, deal hole and board cards by hand and burn with `burn_card("??")` so the deck stays deterministic. See `server/tests/test_pokerkit_spike.py`.
- Use `Mode.CASH_GAME`.
- pokerkit's own hole/board dealing uses an unseeded shuffle, so `Game` deals every card from our seeded `Deck` (or a `RiggedDeck` in tests).
- `state.can_fold()` is True even when checking is free (it only warns). `Game` doesn't offer fold then.
- Once everyone else is all in, pokerkit won't let a player raise, so `all_in` isn't legal there; only call or fold.
- PLO with 5 or 6 cards is `PotLimitOmahaHoldem` with `hole_dealing_count` overridden. One deck deals at most (52 − 5 board − 3 burns) // hole cards players, so `max_seats` is capped per variant.

## Working style
- Work one phase at a time (phases are in `docs/SPEC.md` §9). Stop at the phase's acceptance criteria.
- Prefer small diffs. Don't refactor outside the task.
- Run `uv run pytest` before saying a task is done.
