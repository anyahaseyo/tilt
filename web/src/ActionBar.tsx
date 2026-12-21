import { useState } from "react";
import { clamp, potSizedRaise } from "./poker";
import type { ActionKind, SeatView } from "./types";

interface Props {
  view: SeatView;
  onAct: (kind: ActionKind, amount?: number) => void;
}

const QUICK_SIZES: [string, number][] = [
  ["½ pot", 0.5],
  ["⅔ pot", 2 / 3],
  ["Pot", 1],
];

/** Shown only when it is my turn. Keyed by hand and street so the amount resets. */
export function ActionBar({ view, onAct }: Props) {
  const legal = new Set(view.legal_actions);
  const canSize = view.min_raise !== null && view.max_raise !== null;
  const lo = view.min_raise ?? 0;
  const hi = view.max_raise ?? 0;
  const [amount, setAmount] = useState(lo);
  const sizeKind: ActionKind = legal.has("raise") ? "raise" : "bet";
  const sized = clamp(amount, lo, hi);

  return (
    <div className="action-bar" role="group" aria-label="your action">
      <div className="action-buttons">
        {legal.has("fold") && (
          <button className="btn btn-fold" onClick={() => onAct("fold")}>
            Fold
          </button>
        )}
        {legal.has("check") && (
          <button className="btn" onClick={() => onAct("check")}>
            Check
          </button>
        )}
        {legal.has("call") && (
          <button className="btn" onClick={() => onAct("call")}>
            Call {view.to_call}
          </button>
        )}
        {canSize && sized < hi && (
          <button className="btn btn-raise" onClick={() => onAct(sizeKind, sized)}>
            {sizeKind === "raise" ? "Raise to" : "Bet"} {sized}
          </button>
        )}
        {legal.has("all_in") && (
          <button className="btn btn-allin" onClick={() => onAct("all_in")}>
            All in {view.max_raise ?? view.my_stack}
          </button>
        )}
      </div>
      {canSize && lo < hi && (
        <div className="sizing">
          {QUICK_SIZES.map(([label, fraction]) => (
            <button key={label} className="btn btn-small" onClick={() => setAmount(potSizedRaise(view, fraction))}>
              {label}
            </button>
          ))}
          <input
            type="range"
            min={lo}
            max={hi}
            step={view.big_blind >= 10 ? Math.round(view.big_blind / 2) : 1}
            value={sized}
            onChange={(e) => setAmount(Number(e.target.value))}
            aria-label="bet size"
          />
          <input
            type="number"
            className="amount"
            min={lo}
            max={hi}
            value={amount}
            onChange={(e) => setAmount(Number(e.target.value))}
            onBlur={() => setAmount(sized)}
            aria-label="bet amount"
          />
        </div>
      )}
    </div>
  );
}
