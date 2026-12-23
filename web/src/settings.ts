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
  showdown_pause_s: 6,
  hand_pause_s: 3,
  street_pause_s: 1,
  time_bank_s: 60,
  allow_rebuy: true,
  rabbit_hunting: false,
  seat_approval: false,
  reveal_bots: false,
  show_bot_thinking: true,
  allow_hints: false,
  straddle: false,
  run_it_twice: false,
  run_twice_vote_s: 10,
  bomb_pot_every_n: 0,
  bomb_pot_bb: 2,
  bomb_pot_double_board: false,
  bomb_pot_variant: "",
  seven_deuce: false,
  seven_deuce_bb: 2,
  nit_game: false,
  nit_game_bb: 10,
  firetruck: false,
  firetruck_bb: 2,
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
  if (!(s.run_twice_vote_s >= 3 && s.run_twice_vote_s <= 60)) errors.run_twice_vote_s = "3 to 60 seconds";
  if (!(s.bomb_pot_bb >= 1 && s.bomb_pot_bb <= 5)) errors.bomb_pot_bb = "1 to 5 big blinds";
  if (s.bomb_pot_every_n < 0) errors.bomb_pot_every_n = "Can't be negative";
  if (!(s.seven_deuce_bb >= 1 && s.seven_deuce_bb <= 100)) errors.seven_deuce_bb = "1 to 100 big blinds";
  if (!(s.nit_game_bb >= 1 && s.nit_game_bb <= 100)) errors.nit_game_bb = "1 to 100 big blinds";
  if (!(s.firetruck_bb >= 1 && s.firetruck_bb <= 100)) errors.firetruck_bb = "1 to 100 big blinds";
  return errors;
}
