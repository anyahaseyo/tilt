# Tilt

Poker against bots with feelings. A self-hosted, PokerNow-style poker room where friends play together and empty seats fill with bots that have personalities, tells and tilt.

Spec: [`docs/SPEC.md`](docs/SPEC.md). Notes for Claude Code: [`CLAUDE.md`](CLAUDE.md).

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) and Node 22+.

```bash
# terminal 1: server on :8000
cd server
uv sync
uv run uvicorn app.main:app --reload

# terminal 2: web app on :5173 (proxies /api to the server)
cd web
npm install
npm run dev
```

Open http://localhost:5173, enter a name, pick how many bots and sit down. Bots take 1–4 s to act.

## Play in the terminal

```bash
cd server
uv run python -m app.cli --bots 5             # you vs 5 bots; f/k/c/b N/r N/a, q to quit
uv run python -m app.cli --auto --hands 1000  # bots only
```

## Tests

```bash
cd server && uv run pytest
cd web && npm run lint && npm run build
```

## Status

- [x] Phase 0: scaffold, CI, pokerkit side-pot spike
- [x] Phase 1: engine + terminal play vs bots
- [x] Phase 2: local web table
- [ ] Phase 3: multiplayer + host controls
- [ ] Phase 4: emotion + real profiles
- [ ] Phase 5: customisation breadth
- [ ] Phase 6: deploy
