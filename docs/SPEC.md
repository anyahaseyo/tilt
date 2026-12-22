# Tilt — product spec

Working name; rename freely. Status: v0.1, pre-build.

## 1. Goal
A web poker room I host for friends, where any empty seat can hold a bot that plays like a real person: its own style, readable tells, and emotional swings. The fun is in reading opponents, so the bots have to be readable and beatable, not unbeatable.

## 2. Users
- **Host**: creates a room, sets rules, manages seats and stacks, adds or removes bots.
- **Player**: joins by link, picks a name, sits, plays. No account needed in v1.
- **Bot**: fills a seat, driven by a personality profile.

## 3. Scope
**v1 (MVP):** No-limit Hold'em, 2–9 seats, rooms by link, bots with archetype personalities and mood, host controls, hand history log.
**Later:** PLO, bomb pots, run it twice, straddles, profiles built from imported hand histories, ledger, spectators, chat.
**Non-goals:** real money, accounts or auth beyond room links, mobile apps, solver-strength (GTO) bots, connecting bots to third-party poker sites.

## 4. Architecture
- One FastAPI process holds rooms in memory. Each room owns one game (a `pokerkit` state wrapped by our `Game` class), its `RoomSettings`, and its seats.
- Clients connect over a WebSocket per room. The server pushes a fresh `SeatView` to each seat after every state change.
- A `Seat` is either `HumanSeat` (waits for a WebSocket action) or `BotSeat` (calls `bot.decide(view)` after a simulated think delay). The room loop doesn't care which.
- Action clock: when time runs out, the seat checks if it can and folds otherwise. The time bank is used first if enabled.
- Disconnect: the seat stays reserved, the player auto-folds when their clock runs out, and can rejoin with a reconnect token stored in localStorage.

## 5. Data model (sketch)
```python
class RoomSettings:            # all host-editable between hands
    variant: "NLHE"            # later: "PLO", "PLO5"
    small_blind: int = 10
    big_blind: int = 20
    ante: int = 0
    straddle: bool = False
    starting_stack: int = 2000
    max_seats: int = 9
    action_time_s: int = 30
    time_bank_s: int = 60
    allow_rebuy: bool = True
    run_it_twice: bool = False      # later
    bomb_pot_every_n: int = 0       # later, 0 = off
    seat_approval: bool = False     # host must approve new players
    bot_fill: bool = False          # auto-fill empty seats with bots

class SeatView:                # the ONLY thing a seat ever receives
    hand_id, street, board, pot, side_pots
    my_seat, my_hole_cards, my_stack
    players: [ {seat, name, stack, bet_this_street, status, is_bot?: hidden} ]
    to_act, legal_actions, min_raise, max_raise
    action_log_this_hand
    shown_cards_at_showdown

class Action: kind ("fold"|"check"|"call"|"bet"|"raise"|"all_in"), amount
```
Whether a seat is a bot is a room setting (`reveal_bots`, default False), so you can play "spot the bot".

## 6. WebSocket protocol
Client → server: `join {name, reconnect_token?}`, `sit {seat}`, `stand`, `action {kind, amount}`, `rebuy {amount}`, `chat {text}` (later).
Host only: `update_settings {...}`, `add_bot {seat, profile_id | "random"}`, `remove_bot {seat}`, `kick {seat}`, `set_stack {seat, amount}`, `approve {player_id}`, `pause`, `resume`, `start`.
Server → client: `state {SeatView}`, `hand_result {winners, pots, shown_cards}`, `error {code, message}`, `room {settings, seats, host_id}`.
All messages are JSON with a `type` field. Validate everything server-side.

## 7. Bots

### 7.1 Personality (static per bot)
```python
class Personality:
    name: str
    vpip: float        # % of hands voluntarily played, e.g. 0.24
    pfr: float         # % of hands raised preflop, <= vpip
    three_bet: float
    aggression: float  # (bets+raises)/calls postflop, e.g. 2.5
    cbet: float        # continuation-bet frequency
    fold_to_cbet: float
    bluff_rate: float  # chance to bet/raise with low equity
    wtsd: float        # went to showdown, used as a stickiness cap
    sizing: dict       # preferred bet sizes as pot fractions, with weights
    tilt_sensitivity: float  # 0..1
    tells: dict        # think-time and sizing tell strengths, 0..1
```
Archetype presets: `nit`, `tag`, `lag`, `calling_station`, `maniac`, `fish`, `rock`. "Random" picks a preset and adds ±15% jitter to each stat.

### 7.2 Mood (dynamic per bot, the "emotion")
- `tilt` 0..1: goes up after a bad beat (losing with ≥70% equity at all-in), losing a big pot (>40 BB), or getting bluffed off a hand at showdown. Decays each hand (×0.9).
- `confidence` −1..1: goes up with recent wins, down with losses.
- Effects: tilt raises vpip, aggression and bluff_rate and lowers fold_to_cbet, scaled by tilt_sensitivity. Low confidence tightens play.

### 7.3 Decision function
`decide(view, personality, mood, rng) -> Action`
1. **Preflop:** rank the hand by a 169-hand preflop chart into a percentile. Play it if it falls inside the effective vpip for this position (looser on the button, tighter up front), raise if it falls inside the effective pfr, and 3-bet using three_bet.
2. **Postflop:** estimate equity with a Monte Carlo sim against the number of live opponents (random hands in v1, ranges later). Cap sims at about 50 ms.
3. Compare equity to pot odds. Strong hands bet or raise with probability tied to aggression. Marginal hands call or check. Weak hands fold unless a bluff roll succeeds (bluff_rate, higher in position and on scary boards).
4. **Sizing:** sample from the personality's sizing weights. If the sizing tell is on, size up slightly with strong hands (or the reverse, per profile).
5. **Think time:** base 1–4 s plus jitter. If the time tell is on, act fast with monsters or air and slow with marginal hands.
6. Apply mood modifiers to every stat before steps 1–5. Clamp to legal actions.

Target: bots should be beatable by a thoughtful player who watches their stats and tells.

### 7.4 Profiles from real data (Phase 4)
- Import PokerNow hand-log exports (CSV). Confirm the exact format from a sample file before writing the parser.
- Compute per player: VPIP, PFR, 3-bet, AF, c-bet, fold-to-c-bet, WTSD, W$SD, average sizing.
- Shrinkage: with fewer than ~300 hands, blend the player's stats toward the closest archetype, weighted by sample size.
- Store profiles in SQLite with the source and hand count. Bots can be "inspired by" a player.

## 8. Web UI
- **Lobby:** create a room → get a shareable link and host token.
- **Table:** oval table, seats with name, stack, bet, cards, action timer ring, dealer, SB and BB markers. Board and pot(s) in the centre. Action bar with fold/check/call, bet slider and quick sizes (½ pot, ⅔, pot, all-in).
- **Host panel:** settings form bound to RoomSettings, seat list with add bot / kick / set stack, pause/resume.
- **Hand history drawer:** the last N hands, action by action.
- **Optional bot stats overlay:** the HUD stats observed so far for each opponent.

## 9. Phases and acceptance criteria
Do one phase per Claude Code session where possible.

**Phase 0: Scaffold**
- uv project, FastAPI app, pytest, React + Vite app, a basic CI workflow.
- A spike test that proves `pokerkit` handles a 3-way all-in with two side pots correctly. If it can't, flag it before going further.
- ✅ `uv run pytest` passes; `npm run dev` serves a blank page.

**Phase 1: Engine + terminal play**
- `Game` wrapper, `RoomSettings`, `view_for_seat`, a `Seat` protocol, archetype bots (7.1, 7.3 with no mood).
- CLI: you plus up to 5 bots, played in the terminal.
- Tests for side pots, split pots, min-raise rules, heads-up blind order and hole-card privacy (a view never contains other players' cards before showdown).
- ✅ 1,000 bot-only hands run with no exceptions, and chips are conserved every hand.

**Phase 2: Local web table**
- WebSocket endpoint, room loop, table UI, action bar, bot think delays.
- ✅ In the browser on one machine, I can play a full session against 3 bots.

**Phase 3: Multiplayer + host controls**
- Room links, join/sit/stand, reconnect tokens, action clock and time bank, host panel (settings, add/remove bot, kick, set stack, pause), seat approval.
- ✅ Three browsers on different devices play together with 2 bots; a refresh mid-hand reconnects to the same seat.

**Phase 4: Emotion + real profiles**
- Mood system (7.2), tells, PokerNow log import, stat computation, profile builder, "random" bot selection, optional HUD overlay.
- ✅ Over 2,000 simulated hands, each bot's measured VPIP/PFR lands within ±3 points of its profile when untilted. Tilted bots measurably loosen up.

**Phase 5: Customisation breadth**
- Antes, straddles, bomb pots, run it twice, PLO, rebuys and ledger, hand-history export.
- Side games the host can switch on (details to confirm before building):
  - Nit game (stand-up game): everyone holds a nit button until they win a pot; the last player still holding one pays each player who won a pot that round (10 BB by default), then a new round starts.
  - 7-2 game: winning a pot with 7-2, and showing it, collects a bounty (2 BB by default) from every other player dealt in.
  - Firetruck: win three pots in a row (hands dealt in) and every other player dealt in pays a bounty (2 BB by default).
  - Bomb pot: everyone posts an agreed amount (up to 5 BB) and the hand starts on the flop.
  - Double-board bomb pot in PLO (4 or 5 cards), depending on how many players: two boards, each pot split between them. The host picks the game; 5-card drops to 4-card when the deck can't deal everyone.
- ✅ Each option has tests and works from the host panel.

**Phase 6: Deploy**
- Dockerfile, deploy to a VPS behind HTTPS (Caddy), static web build.
- ✅ Friends can join from outside my network.

## 10. Open questions
- Is a bot revealed as a bot by default, or hidden for "spot the bot"? (default: hidden)
- Is there a bot difficulty slider separate from personality?
- Do rooms persist across server restarts? (v1: no)
