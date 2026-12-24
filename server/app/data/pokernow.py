"""Import PokerNow hand logs (the CSV from "Download full log").

The export has columns entry, at, order, newest row first. Every hand runs from
"-- starting hand #N ... --" to "-- ending hand #N --". Players appear as "Name @ id";
we key them by the name. A record keeps only what the whole table saw: actions, the
board, cards shown and chips won. The exporter's own "Your hand is ..." lines are
skipped, like any mucked hand.

The format isn't documented, so the parser is tolerant: lines it doesn't understand
inside a hand are reported back (a few examples) rather than failing the import, and a
hand whose chips don't add up is reported and left out.
"""

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field

from .hands import HandRecord, RecordedAction

SUITS = {"♠": "s", "♥": "h", "♦": "d", "♣": "c", "s": "s", "h": "h", "d": "d", "c": "c"}
_CARD = re.compile(r"(10|[2-9TJQKA])([♠♥♦♣shdc])")
_START = re.compile(r"^-- starting hand #(\d+)(?:\s*\(id: ([^)\s]+)\))?\s*(?:\(([^)]*)\))?.*--$")
_END = re.compile(r"^-- ending hand #(\d+) --$")
_ACTOR = re.compile(r'^"(.+?)" (.+)$')
_STACK = re.compile(r'#\d+ "(.+?)" \((\d+(?:\.\d+)?)\)')
_STREET = re.compile(r"^(Flop|Turn|River)\s*(?:\((first|1st|second|2nd) run\))?:")
# Any amount with cents ("0.20", "(10.50)"): then the whole log is counted in cents.
_CENTS = re.compile(r"(?:of|calls|bets|to|collected) \d+\.\d|\(\d+\.\d+\)")
_UNCALLED = re.compile(r'^Uncalled bet of (\d+(?:\.\d+)?) returned to "(.+?)"')
_NUM = r"(\d+(?:\.\d+)?)"
_BLIND = r"(small blind|big blind|straddle|missing big blind|missed big blind)"
# Lines inside a hand that carry nothing a profile needs.
_IGNORED = (
    "Your hand is", "Remaining players", "All players in hand", "Some players", "The player",
    "The admin", "WARNING", "Dead Small Blind", "Undealt cards", "Player stacks",
)


@dataclass
class ImportResult:
    hands: list[HandRecord] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # a few examples, for the person importing
    unknown_lines: int = 0
    skipped_hands: int = 0

    def players(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for h in self.hands:
            for p in h.players:
                counts[p] = counts.get(p, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def parse(text: str) -> ImportResult:
    """Every complete hand in a PokerNow log export."""
    result = ImportResult()
    entries = _entries(text)
    scale = 100 if any(_CENTS.search(e) for e in entries) else 1
    block: list[str] | None = None
    for entry in entries:
        if _START.match(entry):
            if block is not None:
                result.skipped_hands += 1  # no ending line: the export started or stopped mid-hand
            block = [entry]
        elif block is not None:
            block.append(entry)
            if _END.match(entry):
                _add_hand(block, result, scale)
                block = None
    if block is not None:
        result.skipped_hands += 1
    return result


def rename(hands: list[HandRecord], names: dict[str, str]) -> list[HandRecord]:
    """Apply renames (old -> new), e.g. to merge two spellings of one friend."""
    if not names:
        return hands

    def n(name: str) -> str:
        return names.get(name, name).strip() or name

    def merge(d: dict) -> dict:
        out: dict = {}
        for k, v in d.items():
            out[n(k)] = out.get(n(k), 0) + v if isinstance(v, int) else v
        return out

    renamed = []
    for h in hands:
        players = list(dict.fromkeys(n(p) for p in h.players))
        if len(players) != len(h.players):
            continue  # two people in one hand renamed to the same name: leave the hand out
        renamed.append(HandRecord(
            source=h.source, hand_id=h.hand_id, variant=h.variant, big_blind=h.big_blind,
            players=players,
            actions=[RecordedAction(a.street, n(a.player), a.kind, a.amount, a.pot_fraction) for a in h.actions],
            board=h.board, shown={n(k): v for k, v in h.shown.items()}, won=merge(h.won), net=merge(h.net),
            bomb_pot=h.bomb_pot, boards=h.boards,
        ))
    return renamed


# ---- internals ----


def _entries(text: str) -> list[str]:
    """The log's entries, oldest first."""
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    if not rows:
        return []
    header = [c.strip().lower() for c in rows[0]]
    if "entry" in header:
        e, rows = header.index("entry"), rows[1:]
        if "order" in header:
            o = header.index("order")
            rows.sort(key=lambda r: _number(r[o]) if len(r) > o else 0)
            return [r[e].strip() for r in rows if len(r) > e]
        entries = [r[e].strip() for r in rows if len(r) > e]
    else:
        entries = [r[0].strip() for r in rows if r]
    # No order column: newest first if an ending line comes before its starting line.
    first = next((x for x in entries if _START.match(x) or _END.match(x)), "")
    return entries[::-1] if _END.match(first) else entries


def _number(s: str) -> float:
    try:
        return float(s)
    except ValueError:
        return 0.0


def _chips(s: str, scale: int = 1) -> int:
    """Chips as a whole number; with scale 100, a log played in cents counts cents."""
    return round(float(s) * scale)


def _name(raw: str) -> str:
    return raw.rsplit(" @ ", 1)[0].strip()


def _cards(s: str) -> list[str]:
    return [("T" if r == "10" else r) + SUITS[u] for r, u in _CARD.findall(s)]


def _add_hand(lines: list[str], result: ImportResult, scale: int = 1) -> None:
    start = _START.match(lines[0])
    assert start is not None
    number, hand_key, game = start.group(1), start.group(2), (start.group(3) or "")
    hand_id = "pokernow-" + (hand_key or hashlib.sha1("\n".join(lines).encode()).hexdigest()[:16])

    players: list[str] = []
    big_blind = 0
    antes: dict[str, int] = {}  # dead money: antes, bomb pot posts, dead small blinds
    events: list[tuple[str, str, str, int]] = []  # street, player, kind, number as written
    street = "preflop"
    boards: list[list[str]] = [[]]
    shown: dict[str, list[str]] = {}
    won: dict[str, int] = {}
    returned: dict[str, int] = {}
    posted_blind = False
    bomb = "bomb pot" in " ".join(lines).lower()

    for line in lines[1:-1]:
        if line.startswith("Player stacks"):
            players = [_name(n) for n, _ in _STACK.findall(line)]
            continue
        if m := _STREET.match(line):
            new = _cards(line[line.rfind("[") :]) if "[" in line else _cards(line)
            if m.group(2) in ("second", "2nd"):  # the second run of a run-it-twice
                while len(boards) < 2:
                    boards.append([])
                if not boards[1]:
                    keep = {"Flop": 0, "Turn": 3, "River": 4}[m.group(1)]
                    boards[1] = boards[0][:keep]
                boards[1] += new
            else:
                boards[0] += new
                street = m.group(1).lower()
            continue
        if m := _UNCALLED.match(line):
            p = _name(m.group(2))
            returned[p] = returned.get(p, 0) + _chips(m.group(1), scale)
            continue
        if line.startswith(_IGNORED):
            continue
        if not (m := _ACTOR.match(line)):
            _unknown(result, line)
            continue
        p, rest = _name(m.group(1)), m.group(2)
        if mm := re.match(rf"posts an? {_BLIND} of {_NUM}", rest):
            if mm.group(1) == "big blind":
                big_blind = _chips(mm.group(2), scale)
            posted_blind = True  # live blinds are replayed from _blinds()
        elif mm := re.match(rf"posts an? (?:missing|missed|dead) small blind of {_NUM}", rest):
            antes[p] = antes.get(p, 0) + _chips(mm.group(1), scale)  # dead: not part of the bet to call
        elif mm := re.match(rf"posts an? (?:ante|bomb pot bet|bomb pot) of {_NUM}", rest):
            antes[p] = antes.get(p, 0) + _chips(mm.group(1), scale)
        elif rest.startswith("folds"):
            events.append((street, p, "fold", 0))
        elif rest.startswith("checks"):
            events.append((street, p, "check", 0))
        elif mm := re.match(rf"(calls|bets|raises to) {_NUM}( and go all in)?", rest):
            kind = {"calls": "call", "bets": "bet", "raises to": "raise"}[mm.group(1)]
            if mm.group(3) and kind != "call":
                kind = "all_in"
            events.append((street, p, kind, _chips(mm.group(2), scale)))
        elif rest.startswith("shows"):
            shown[p] = _cards(rest)
        elif mm := re.match(rf"collected {_NUM}", rest):
            won[p] = won.get(p, 0) + _chips(mm.group(1), scale)
        elif rest.startswith(("wins", "mucks", "stand up", "sit back", "quits", "joined")):
            continue
        else:
            _unknown(result, line)

    if not players:
        result.skipped_hands += 1
        _problem(result, f"hand #{number}: no player list")
        return
    # Replay the actions both ways a call can be written ("calls 60" as the total or as
    # chips added) and keep the reading whose pot matches what was collected.
    for calls_are_totals in (True, False):
        built = _replay(events, players, antes, _blinds(lines, scale), calls_are_totals)
        if built is None:
            continue
        actions, spent = built
        net = {p: won.get(p, 0) + returned.get(p, 0) - spent.get(p, 0) for p in players}
        if sum(net.values()) == 0:
            break
    else:
        result.skipped_hands += 1
        _problem(result, f"hand #{number}: the chips don't add up")
        return

    variant = "NLHE" if "hold" in game.lower() else "PLO" if "omaha" in game.lower() else "NLHE"
    if variant == "PLO":
        sizes = {len(c) for c in shown.values()}
        variant = {5: "PLO5", 6: "PLO6"}.get(max(sizes, default=4), "PLO")
    if not big_blind:
        big_blind = result.hands[-1].big_blind if result.hands else 0
    result.hands.append(HandRecord(
        source="pokernow",
        hand_id=hand_id,
        variant=variant,
        big_blind=big_blind or 1,
        players=players,
        actions=actions,
        board=boards[0],
        shown=shown,
        won={p: c for p, c in won.items() if c},
        net=net,
        bomb_pot=bomb or (not posted_blind and not any(e[0] == "preflop" for e in events) and bool(boards[0])),
        boards=boards if len(boards) > 1 else [],
    ))


def _blinds(lines: list[str], scale: int = 1) -> dict[str, int]:
    """Live blinds and straddles: what each player has in before the first action."""
    posted: dict[str, int] = {}
    for line in lines:
        m = _ACTOR.match(line)
        if m and (mm := re.match(rf"posts an? {_BLIND} of {_NUM}", m.group(2))):
            p = _name(m.group(1))
            posted[p] = posted.get(p, 0) + _chips(mm.group(2), scale)
        if _STREET.match(line):
            break
    return posted


def _replay(events, players, antes, blinds, calls_are_totals):
    """Our RecordedActions and each player's total chips in, or None if they don't fit."""
    spent = dict(antes)
    pot = sum(antes.values())
    actions: list[RecordedAction] = []
    street, bets = "preflop", dict(blinds)
    for p, v in blinds.items():
        spent[p] = spent.get(p, 0) + v
        pot += v
    for st, p, kind, n in events:
        if p not in players:
            return None
        if st != street:
            street, bets = st, {}
        mine, facing = bets.get(p, 0), max(bets.values(), default=0)
        fraction = None
        if kind == "call":
            to = n if calls_are_totals else mine + n
            amount = to - mine
            if amount < 0:
                return None
        elif kind in ("bet", "raise", "all_in"):
            to = n
            if to < mine:
                return None
            amount = to - mine
            if to > facing:
                fraction = round((to - facing) / max(1, pot + facing - mine), 2)
        else:
            to, amount = mine, 0
        bets[p] = to
        spent[p] = spent.get(p, 0) + amount
        pot += amount
        recorded = amount if kind == "call" else to if kind in ("bet", "raise", "all_in") else 0
        actions.append(RecordedAction(st, p, kind, recorded, fraction))
    return actions, spent


def _unknown(result: ImportResult, line: str) -> None:
    result.unknown_lines += 1
    _problem(result, f"didn't understand: {line[:120]}")


def _problem(result: ImportResult, text: str) -> None:
    if len(result.problems) < 12:
        result.problems.append(text)
