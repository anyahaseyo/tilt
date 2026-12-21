// Mirrors server/app/engine/types.py and the messages in server/app/rooms/room.py.

export type ActionKind = "fold" | "check" | "call" | "bet" | "raise" | "all_in";
export type Street = "waiting" | "preflop" | "flop" | "turn" | "river" | "complete";
export type PlayerStatus = "active" | "folded" | "all_in" | "out";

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

export interface SeatView {
  hand_id: number;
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
}

export interface PotResult {
  amount: number;
  winners: Record<string, number>;
}

export interface HandResult {
  hand_id: number;
  board: string[];
  pots: PotResult[];
  won: Record<string, number>;
  returned: Record<string, number>;
  net: Record<string, number>;
  shown_cards: Record<string, string[]>;
}

export interface RoomSettings {
  small_blind: number;
  big_blind: number;
  starting_stack: number;
  allow_rebuy: boolean;
  max_seats: number;
}

export interface RoomInfo {
  room_id: string;
  settings: RoomSettings;
  seats: { seat: number; name: string; is_bot: boolean | null }[];
  host_id: string | null;
}

export type ServerMessage =
  | ({ type: "state" } & SeatView)
  | ({ type: "hand_result" } & HandResult)
  | ({ type: "room" } & RoomInfo)
  | { type: "error"; code: string; message: string };
