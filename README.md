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

Open http://localhost:5173. It should say "Server: ok".

## Tests

```bash
cd server && uv run pytest
cd web && npm run lint && npm run build
```

## Status

- [x] Phase 0: scaffold, CI, pokerkit side-pot spike
- [ ] Phase 1: engine + terminal play vs bots
- [ ] Phase 2: local web table
- [ ] Phase 3: multiplayer + host controls
- [ ] Phase 4: emotion + real profiles
- [ ] Phase 5: customisation breadth
- [ ] Phase 6: deploy
