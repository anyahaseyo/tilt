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

Open http://localhost:5173, enter your name, pick the bots and the table settings (Hold'em, or PLO with 4, 5 or 6 cards, blinds, buy-ins, rabbit hunting, clock), and create the table. Then:

1. Click **Invite** to copy the room link and send it to your friends.
2. Pick a seat and a buy-in. As host you also get the **Host** panel (start, pause, seat requests, settings) and a menu on each seat (set stack, remove), plus **+ Bot** on empty seats.
3. Click **Deal the first hand**.

**Behind the scenes** opens a panel with three tabs. *Bot thinking* shows each bot decision from the last hand: its hand strength or chance to win, the pot odds, its personality's ranges, the dice it rolled, and the reason. It appears only after the hand ends, never during it, and the host can turn it off (it also gives away who the bots are). *Stats* shows each player's measured VPIP, PFR, 3-bet, aggression, c-bet and showdown rates, with each bot's personality targets beside its own, and each bot's mood: tilt, confidence, what set it off (a bad beat, a big loss, folding the best hand to a bluff) and its tells. *Hand log* lists every hand with its actions and the cards shown at showdown.

**Display** holds your own preferences, kept in your browser: a four-colour deck, amounts in big blinds instead of chips, a HUD that shows each player's VPIP / PFR / aggression and hand count under their seat, turn sounds, and coach notes.

While you wait for your turn you can tick **Check / Fold**, **Check** or **Call any**, and it's sent the moment your turn comes. On your turn, the keyboard works too: **F** fold, **C** check/call, **R** bet/raise the chosen size, **1–4** pick a size, **Shift+A** all in. With turn sounds on you get a chime (and a buzz on phones) when it's your turn and again when your clock is nearly out; if the tab is in the background, its title flashes.

After a hand you folded, you see what your cards would have made with the rest of the board (using the rabbit cards if the hand ended early and rabbit hunting is on), and whether that would have beaten the winning hand when someone showed it. Between hands you can **Show cards** to the table, or click a single card to show just that one.

**Coach notes** (Display menu): after each hand you play, the Coach tab in Behind the scenes shows what a solid tight-aggressive player would have done at each of your decisions, from exactly what you could see, with its reasoning. Decisions where you differ are flagged. Only you get your notes.

### Bots that play like your friends

Every finished hand is saved to `server/data/tilt.db` (SQLite; set `TILT_DB` to move it). In the **Host** panel, *Bots from real players* lists everyone with saved hands; **Make bot** builds a bot from a player's measured stats once they have 20 hands. Under 300 hands it leans toward the closest standard style, since small samples are noisy. The bot then shows up in every empty seat's **+ Bot** menu, and "Surprise me" can pick it too.

### Moods

Bots tilt after a bad beat, a big lost pot or being bluffed off the best hand, and calm down a little every hand. Tilted bots play looser and wilder; confident ones a bit looser, shaken ones tighter. Each bot also corrects itself so that, when calm, it plays its profile's hand ranges. To check that over 2,000 hands:

```bash
cd server && uv run python -m app.bots.calibrate --hands 2000
```

Refreshing the page, or losing the connection, puts you back in the same seat. While you're away you aren't dealt in, and on your turn you get the action clock only (not your time bank).

## Play with friends on your network

Start the web app with `--host` so other devices can reach it (the server can stay on localhost; Vite proxies to it):

```bash
cd web && npm run dev -- --host
```

Vite prints a network address such as `http://192.168.1.20:5173`. Create the table from that address, so the Invite link works on your friends' phones and laptops. Friends outside your network need a tunnel (Tailscale, cloudflared) until Phase 6 adds a real deployment.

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
- [x] Phase 3: multiplayer + host controls (plus PLO, rabbit hunting, buy-in ranges and best-hand display, pulled forward)
- [x] Phase 4: emotion + real profiles (PokerNow import waits for a sample export; plus 5/6-card PLO and display options)
- [ ] Phase 5: customisation breadth
- [ ] Phase 6: deploy
