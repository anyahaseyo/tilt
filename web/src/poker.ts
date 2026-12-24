import type { LoggedAction, SeatView } from "./types";

const SUITS: Record<string, string> = { c: "♣", d: "♦", h: "♥", s: "♠" };

export function suitSymbol(card: string): string {
  return SUITS[card[1]];
}

export function rankLabel(card: string): string {
  return card[0] === "T" ? "10" : card[0];
}

export function isRed(card: string): boolean {
  return card[1] === "h" || card[1] === "d";
}

/** Seats dealt into the hand, clockwise from the button's left (small blind first). */
export function handOrder(view: SeatView): number[] {
  const dealt = view.players.filter((p) => p.status !== "out").map((p) => p.seat).sort((a, b) => a - b);
  const button = view.button ?? -1;
  const i = dealt.findIndex((s) => s > button);
  return i < 0 ? dealt : [...dealt.slice(i), ...dealt.slice(0, i)];
}

/** Small and big blind seats. Heads-up, the button posts the small blind. */
export function blindSeats(view: SeatView): { sb: number | null; bb: number | null } {
  const order = handOrder(view);
  if (order.length < 2) return { sb: null, bb: null };
  if (order.length === 2) return { sb: view.button, bb: order[0] };
  return { sb: order[0], bb: order[1] };
}

/** Raise-to amount for a pot fraction, clamped to what is legal. */
export function potSizedRaise(view: SeatView, fraction: number): number {
  const currentBet = Math.max(0, ...view.players.map((p) => p.bet_this_street));
  const target = Math.round(currentBet + fraction * (view.pot + view.to_call));
  return clamp(target, view.min_raise ?? 0, view.max_raise ?? 0);
}

const RANK_ORDER = "AKQJT98765432";
const SUIT_ORDER = "shdc";

/** Hole cards from highest to lowest (ace high); same ranks by suit, so the order is stable. */
export function sortCards(cards: readonly string[]): string[] {
  return [...cards].sort((a, b) => RANK_ORDER.indexOf(a[0]) - RANK_ORDER.indexOf(b[0]) || SUIT_ORDER.indexOf(a[1]) - SUIT_ORDER.indexOf(b[1]));
}

export function clamp(x: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, x));
}

export function describeAction(a: LoggedAction, name: string): string {
  switch (a.kind) {
    case "fold":
      return `${name} folds`;
    case "check":
      return `${name} checks`;
    case "call":
      return `${name} calls ${a.amount}`;
    case "bet":
      return `${name} bets ${a.amount}`;
    case "raise":
      return `${name} raises to ${a.amount}`;
    case "all_in":
      return `${name} is all in for ${a.amount}`;
  }
}
