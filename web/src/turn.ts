import { useEffect, useRef } from "react";
import type { ActionKind, SeatView } from "./types";

// ---- pre-actions: decide before my turn, sent the moment it comes ----

export type PreAction = "check_fold" | "check" | "call_any";

/** A pre-action holds until I act: it is tied to the hand and to how many times I had acted. */
export interface PreChoice {
  kind: PreAction;
  hand_id: number;
  myActions: number;
}

export function myActionCount(view: SeatView): number {
  return view.action_log_this_hand.filter((a) => a.seat === view.my_seat).length;
}

export function preChoiceActive(choice: PreChoice | null, view: SeatView): PreAction | null {
  return choice && choice.hand_id === view.hand_id && choice.myActions === myActionCount(view) ? choice.kind : null;
}

/** The move a pre-action makes now, or null to leave the decision to me (a bet came in). */
export function preActionMove(kind: PreAction, legal: readonly ActionKind[]): ActionKind | null {
  const can = (k: ActionKind) => legal.includes(k);
  switch (kind) {
    case "check_fold":
      return can("check") ? "check" : "fold";
    case "check":
      return can("check") ? "check" : null;
    case "call_any":
      return can("call") ? "call" : can("check") ? "check" : null;
  }
}

/** Sends the pre-action once when my turn arrives. */
export function usePreAction(view: SeatView | null, choice: PreChoice | null, act: (kind: ActionKind) => void) {
  const fired = useRef("");
  useEffect(() => {
    if (!view || view.to_act === null || view.to_act !== view.my_seat) return;
    const kind = preChoiceActive(choice, view);
    if (!kind) return;
    const key = `${view.hand_id}-${view.action_log_this_hand.length}`;
    if (fired.current === key) return; // a repeat state for the same turn
    const move = preActionMove(kind, view.legal_actions);
    if (move) {
      fired.current = key;
      act(move);
    }
  }, [view, choice, act]);
}

// ---- turn alerts: a chime, a buzz, and the tab title ----

let audio: AudioContext | null = null;

function chime(notes: number[]): void {
  try {
    audio ??= new AudioContext();
    const t0 = audio.currentTime;
    notes.forEach((freq, i) => {
      const osc = audio!.createOscillator();
      const gain = audio!.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      const t = t0 + i * 0.12;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.18, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.25);
      osc.connect(gain).connect(audio!.destination);
      osc.start(t);
      osc.stop(t + 0.3);
    });
  } catch {
    // no audio available: the title and buzz still work
  }
}

const LOW_CLOCK_S = 5;

/** Alerts when my turn starts, and again when the action clock gets low. */
export function useTurnAlerts(view: SeatView | null, viewAt: number, enabled: boolean) {
  const myTurn = view !== null && view.to_act !== null && view.to_act === view.my_seat;
  const turnKey = myTurn && view ? `${view.hand_id}-${view.action_log_this_hand.length}` : "";
  const clock = myTurn ? view?.clock : null;

  useEffect(() => {
    if (!turnKey) return;
    if (enabled) {
      chime([660, 880]);
      navigator.vibrate?.(150);
    }
    if (!document.hidden) return;
    const original = document.title;
    let on = false;
    const flash = setInterval(() => {
      on = !on;
      document.title = on ? "● Your turn" : original;
    }, 800);
    const stop = () => {
      clearInterval(flash);
      document.title = original;
    };
    document.addEventListener("visibilitychange", stop, { once: true });
    return () => {
      document.removeEventListener("visibilitychange", stop);
      stop();
    };
  }, [turnKey, enabled]);

  useEffect(() => {
    if (!enabled || !clock || clock.action_left_s <= LOW_CLOCK_S) return;
    const wait = (clock.action_left_s - LOW_CLOCK_S) * 1000 - (performance.now() - viewAt);
    const timer = setTimeout(() => {
      chime([440, 440, 440]);
      navigator.vibrate?.([80, 60, 80]);
    }, Math.max(0, wait));
    return () => clearTimeout(timer);
  }, [clock, viewAt, enabled]);
}

/** True when a key press is typing into a field, not a shortcut. */
export function typingInField(e: KeyboardEvent): boolean {
  const el = e.target as HTMLElement | null;
  return !!el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable);
}
