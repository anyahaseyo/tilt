// Mirrors server/app/engine/types.py and the messages in server/app/rooms/room.py.

export type ActionKind = "fold" | "check" | "call" | "bet" | "raise" | "all_in";
export type Street = "waiting" | "preflop" | "flop" | "turn" | "river" | "complete";
export type PlayerStatus = "active" | "folded" | "all_in" | "out";
export type Variant = "NLHE" | "PLO" | "PLO5" | "PLO6";

export interface PlayerView {
  seat: number;
  name: string;
  stack: number;
  bet_this_street: number;
  status: PlayerStatus;
  is_bot: boolean | null;
}

export interface LoggedAction {
  street: Street;
  seat: number;
  kind: ActionKind;
  amount: number;
}

export interface BestHand {
  name: string;
  category: string;
  cards: string[];
}

export interface Clock {
  seat: number;
  action_left_s: number;
  bank_left_s: number;
}

export interface SeatView {
  hand_id: number;
  variant: Variant;
  street: Street;
  board: string[];
  pot: number;
  side_pots: number[];
  button: number | null;
  small_blind: number;
  big_blind: number;
  my_seat: number | null;
  my_hole_cards: string[];
  my_stack: number;
  players: PlayerView[];
  to_act: number | null;
  legal_actions: ActionKind[];
  to_call: number;
  min_raise: number | null;
  max_raise: number | null;
  action_log_this_hand: LoggedAction[];
  shown_cards_at_showdown: Record<string, string[]>;
  rabbit_cards: string[];
  my_best_hand: BestHand | null;
  /** After a hand I folded: what my cards made with the whole run-out, and whether that beat the winner. */
  my_folded_hand: BestHand | null;
  my_fold_verdict: "won" | "split" | "lost" | null;
  /** Cards players chose to show after the hand, by seat. */
  shown_by_choice: Record<string, string[]>;
  /** Every board: two with a double-board bomb pot or when it was run twice. `board` is the first. */
  boards: string[][];
  my_best_hands: (BestHand | null)[];
  /** What each player posted, when this hand is a bomb pot (0: not one). */
  bomb_pot: number;
  straddle: number;
  straddle_seat: number | null;
  run_twice: boolean;
  /** Side-game payments after this hand (7-2 bounties, the nit game). */
  side_payments: SidePayment[];
  /** Nit game: seats that haven't won a pot this round. */
  nit_holders: number[];
  /** Live coach hints are available to me (practice, or the host allows them). */
  hints?: boolean;
  /** The table is asking the players in an all-in hand whether to run it twice. */
  run_twice_vote?: { asked: number[]; answered: number[]; left_s: number } | null;
  /** Chips I stood up with: I may sit back down with them instead of a fresh buy-in. */
  left_with?: number | null;
  /** Firetruck: pots won in a row, by seat. */
  win_streaks: Record<string, number>;
  clock: Clock | null;
}

export interface SidePayment {
  game: "seven_deuce" | "nit" | "firetruck";
  payer: number;
  payee: number;
  amount: number;
}

export interface PotResult {
  amount: number;
  winners: Record<string, number>;
  /** Which board (or run) this share was won on, when there were two. */
  board: number | null;
}

export interface HandResult {
  hand_id: number;
  board: string[];
  pots: PotResult[];
  won: Record<string, number>;
  returned: Record<string, number>;
  net: Record<string, number>;
  shown_cards: Record<string, string[]>;
  rabbit_cards: string[];
  hand_names: Record<string, string>;
  boards: string[][];
  hand_names_by_board: Record<string, string>[];
  bomb_pot: number;
}

export interface RoomSettings {
  variant: Variant;
  small_blind: number;
  big_blind: number;
  ante: number;
  starting_stack: number;
  min_buy_in: number;
  max_buy_in: number;
  max_seats: number;
  action_time_s: number;
  showdown_pause_s: number;
  hand_pause_s: number;
  street_pause_s: number;
  time_bank_s: number;
  allow_rebuy: boolean;
  rabbit_hunting: boolean;
  seat_approval: boolean;
  reveal_bots: boolean;
  show_bot_thinking: boolean;
  allow_hints: boolean;
  straddle: boolean;
  run_it_twice: boolean;
  run_twice_vote_s: number;
  bomb_pot_every_n: number;
  bomb_pot_bb: number;
  bomb_pot_double_board: boolean;
  bomb_pot_variant: Variant | "";
  seven_deuce: boolean;
  seven_deuce_bb: number;
  nit_game: boolean;
  nit_game_bb: number;
  firetruck: boolean;
  firetruck_bb: number;
}

export type RoomStatus = "waiting" | "running" | "paused";

export interface RoomSeat {
  seat: number;
  name: string;
  is_bot: boolean | null;
  away: boolean;
}

export interface SeatRequest {
  player_id: string;
  name: string;
  seat: number;
  buy_in: number;
}

export interface RoomInfo {
  room_id: string;
  settings: RoomSettings;
  status: RoomStatus;
  host_id: string | null;
  seats: RoomSeat[];
  pending: SeatRequest[];
  /** The host called a bomb pot for the next hand. */
  bomb_next: boolean;
}

/** Chips in and out of the table, per person, and who pays whom to settle up. */
export interface Ledger {
  players: { name: string; bought_in: number; cashed_out: number; stack: number; seated: boolean; net: number }[];
  transfers: { from: string; to: string; amount: number }[];
}

export interface Welcome {
  player_id: string;
  reconnect_token: string;
  is_host: boolean;
}

/** Why a bot acted, released after the hand. Numbers present depend on the street. */
export interface BotDecision {
  seat: number;
  name: string;
  street: Street;
  action: { kind: ActionKind; amount: number };
  pot: number;
  spot?: string;
  reason?: string;
  adjusted?: string;
  rolls?: string[];
  hand_top_pct?: number;
  play_top_pct?: number;
  raise_top_pct?: number;
  position_factor?: number;
  equity_pct?: number;
  pot_odds_pct?: number;
  strong_pct?: number;
  opponents?: number;
  /** The bot's mood when it acted, and any tell it showed. */
  tilt?: number;
  confidence?: number;
  tell?: string;
}

export interface PlayerStats {
  hands: number;
  vpip_pct: number | null;
  pfr_pct: number | null;
  aggression: number | null;
  wtsd_pct: number | null;
  won_pct: number | null;
  three_bet_pct: number | null;
  cbet_pct: number | null;
  fold_to_cbet_pct: number | null;
  wsd_pct: number | null;
  bb_per_100: number | null;
  net: number;
}

export interface BotProfile {
  style: string;
  vpip_pct: number;
  pfr_pct: number;
  aggression: number;
  bluff_pct: number;
  cbet_pct: number;
  tilt_sensitivity: number;
  tells: Record<string, number>;
  mood: { tilt: number; confidence: number; events: string[] };
  calibration: { vpip_offset: number; pfr_offset: number; hands: number };
}

export interface Insights {
  hand_id: number;
  decisions: BotDecision[];
  bots: Record<string, BotProfile>;
  stats: Record<string, PlayerStats>;
}

/** A finished hand as the client saw it, for the hand log. */
export interface HandRecord {
  hand_id: number;
  board: string[];
  actions: LoggedAction[];
  names: Record<number, string>;
  result: HandResult;
}

export type ServerMessage =
  | ({ type: "state" } & SeatView)
  | ({ type: "hand_result" } & HandResult)
  | ({ type: "room" } & RoomInfo)
  | ({ type: "welcome" } & Welcome)
  | ({ type: "insights" } & Insights)
  | ({ type: "coach" } & CoachNotes)
  | ({ type: "ledger" } & Ledger)
  | ({ type: "hint" } & Hint)
  | { type: "runouts"; twice: boolean; declined: string[] }
  | { type: "error"; code: string; message: string };

export type MoveGroup = "fold" | "check" | "call" | "bet/raise";

/** What a solid player (the TAG bot) would have done at one of my decisions. */
export interface CoachNote {
  street: Street;
  board: string[];
  pot: number;
  to_call: number;
  you: { kind: ActionKind; amount: number };
  coach: {
    top: MoveGroup;
    mix: Partial<Record<MoveGroup, number>>;
    size: number | null;
    reason?: string;
    spot?: string;
    hand_top_pct?: number;
    equity_pct?: number;
    pot_odds_pct?: number;
  };
  agrees: boolean;
  /** My share of the pot against the hands opponents showed down, from this point on. */
  hindsight_pct?: number;
}

/** A live hint: what the coach would do at the decision I'm facing now. */
export interface Hint {
  hand_id: number;
  /** Actions in the hand when it was asked: the hint is for this decision only. */
  actions: number;
  street: Street;
  to_call: number;
  coach: CoachNote["coach"];
}

export interface CoachNotes {
  hand_id: number;
  decisions: CoachNote[];
}

export const ARCHETYPES = ["nit", "rock", "tag", "lag", "calling_station", "maniac", "fish"] as const;

/** The buy-in range, where 0 means "the starting stack". */
export function buyInRange(s: RoomSettings): [number, number] {
  return [s.min_buy_in || s.starting_stack, s.max_buy_in || s.starting_stack];
}
