import type { RoomSettings, Variant } from "./types";

export const DEFAULT_SETTINGS: RoomSettings = {
  variant: "NLHE",
  small_blind: 10,
  big_blind: 20,
  ante: 0,
  starting_stack: 2000,
  min_buy_in: 800,
  max_buy_in: 4000,
  max_seats: 9,
  action_time_s: 30,
  time_bank_s: 60,
  allow_rebuy: true,
  rabbit_hunting: false,
  seat_approval: false,
  reveal_bots: false,
  show_bot_thinking: true,
};

/** What is wrong with these settings, by field, mirroring the server's checks. */
/** Hole cards per variant, and how many players one deck can deal in (server: max_players). */
export const HOLE_CARDS: Record<Variant, number> = { NLHE: 2, PLO: 4, PLO5: 5, PLO6: 6 };
export const maxSeats = (v: Variant) => Math.min(9, Math.floor((52 - 8) / HOLE_CARDS[v]));

export function settingsErrors(s: RoomSettings): Partial<Record<keyof RoomSettings, string>> {
  const errors: Partial<Record<keyof RoomSettings, string>> = {};
  if (!(s.small_blind > 0)) errors.small_blind = "Must be at least 1";
  if (!(s.big_blind >= s.small_blind)) errors.big_blind = "Can't be less than the small blind";
  if (s.ante < 0) errors.ante = "Can't be negative";
  if (!(s.starting_stack > 0)) errors.starting_stack = "Must be positive";
  if (s.min_buy_in > s.starting_stack) errors.min_buy_in = "Above the starting stack";
  if (s.max_buy_in && s.max_buy_in < s.starting_stack) errors.max_buy_in = "Below the starting stack";
  if (s.action_time_s < 5) errors.action_time_s = "At least 5 seconds";
  return errors;
}
