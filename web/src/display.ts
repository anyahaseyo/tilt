import { createContext, useContext } from "react";

// How this browser shows the table. Personal: never sent to the server or other players.
export interface DisplayPrefs {
  /** Four-colour deck: spades black, hearts red, diamonds blue, clubs green. */
  fourColor: boolean;
  /** Show amounts in big blinds instead of chips. */
  bigBlinds: boolean;
  /** HUD: each player's stats so far under their seat. */
  hud: boolean;
  /** A sound (and a buzz on phones) when it's my turn and when my clock runs low. */
  sounds: boolean;
  /** After each hand, what a solid player would have done at my decisions. */
  coach: boolean;
  /** Agree to run it twice when all in (if the room allows it). */
  runTwice: boolean;
}

const KEY = "tilt.display";
export const DEFAULT_PREFS: DisplayPrefs = { fourColor: false, bigBlinds: false, hud: false, sounds: true, coach: false, runTwice: true };

export function loadPrefs(): DisplayPrefs {
  try {
    return { ...DEFAULT_PREFS, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return DEFAULT_PREFS;
  }
}

export function savePrefs(prefs: DisplayPrefs): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(prefs));
  } catch {
    // private mode: the choice lasts until the tab closes
  }
}

/** An amount as chips ("1,250") or in big blinds ("62.5 BB"). */
export function formatAmount(chips: number, prefs: DisplayPrefs, bigBlind: number): string {
  if (!prefs.bigBlinds || bigBlind <= 0) return chips.toLocaleString();
  const bb = chips / bigBlind;
  return `${Number.isInteger(bb) ? bb.toLocaleString() : bb.toLocaleString(undefined, { maximumFractionDigits: 1 })} BB`;
}

export const DisplayContext = createContext<{ prefs: DisplayPrefs; bigBlind: number }>({ prefs: DEFAULT_PREFS, bigBlind: 0 });

export function useDisplay(): DisplayPrefs {
  return useContext(DisplayContext).prefs;
}

/** Formats chip amounts the way this player chose to see them. */
export function useChips(): (chips: number) => string {
  const { prefs, bigBlind } = useContext(DisplayContext);
  return (chips) => formatAmount(chips, prefs, bigBlind);
}

const FOUR_COLOR: Record<string, string> = { s: "text-zinc-900", h: "text-red-600", d: "text-blue-600", c: "text-green-700" };

/** Text colour class for a card's rank and suit. */
export function suitColor(card: string, fourColor: boolean): string {
  if (fourColor) return FOUR_COLOR[card[1]];
  return card[1] === "h" || card[1] === "d" ? "text-red-600" : "text-zinc-900";
}
