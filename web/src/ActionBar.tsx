import { Timer } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { useCountdown } from "./useCountdown";
import { clamp, potSizedRaise } from "./poker";
import type { ActionKind, SeatView } from "./types";
import { useChips } from "./display";

const QUICK_SIZES: [string, number][] = [
  ["⅓", 1 / 3],
  ["½", 0.5],
  ["⅔", 2 / 3],
  ["Pot", 1],
];

/** Shown only when it is my turn. Keyed by hand and street so the amount resets. */
export function ActionBar({ view, viewAt, onAct }: { view: SeatView; viewAt: number; onAct: (kind: ActionKind, amount?: number) => void }) {
  const chips = useChips();
  const legal = new Set(view.legal_actions);
  const lo = view.min_raise ?? 0;
  const hi = view.max_raise ?? 0;
  const canSize = view.min_raise !== null && view.max_raise !== null;
  const [amount, setAmount] = useState(lo);
  const sizeKind: ActionKind = legal.has("raise") ? "raise" : "bet";
  const sized = clamp(amount, lo, hi);
  const step = Math.max(1, Math.round(view.big_blind / 2));
  const left = useCountdown(view.clock, viewAt);

  return (
    <motion.div
      initial={{ y: 24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="w-full space-y-3 rounded-2xl border bg-card/95 p-3 shadow-2xl backdrop-blur"
      role="group"
      aria-label="your action"
    >
      {canSize && lo < hi && (
        <div className="flex items-center gap-2">
          {QUICK_SIZES.map(([label, fraction]) => (
            <Button key={label} size="sm" variant="secondary" onClick={() => setAmount(potSizedRaise(view, fraction))}>
              {label}
            </Button>
          ))}
          <Slider
            className="mx-2 flex-1"
            min={lo}
            max={hi}
            step={step}
            value={[sized]}
            onValueChange={([v]) => setAmount(v)}
            aria-label="bet size"
          />
          <Input
            type="number"
            className="w-24 tabular-nums"
            min={lo}
            max={hi}
            value={amount}
            onChange={(e) => setAmount(Number(e.target.value))}
            onBlur={() => setAmount(sized)}
            aria-label="bet amount"
          />
        </div>
      )}
      <div className="flex items-center gap-2">
        {left && (
          <span
            className={cn(
              "flex w-16 items-center gap-1 text-sm tabular-nums",
              left.inBank ? "text-gold" : left.action < 5 ? "text-destructive" : "text-muted-foreground",
            )}
            title={left.inBank ? "time bank" : "time to act"}
          >
            <Timer className="size-4" />
            {Math.ceil(left.inBank ? left.bank : left.action)}s
          </span>
        )}
        <div className="grid flex-1 auto-cols-fr grid-flow-col gap-2">
          {legal.has("fold") && (
            <Button variant="destructive" size="lg" onClick={() => onAct("fold")}>
              Fold
            </Button>
          )}
          {legal.has("check") && (
            <Button variant="secondary" size="lg" onClick={() => onAct("check")}>
              Check
            </Button>
          )}
          {legal.has("call") && (
            <Button variant="secondary" size="lg" onClick={() => onAct("call")}>
              Call {chips(view.to_call)}
            </Button>
          )}
          {canSize && sized < hi && (
            <Button size="lg" onClick={() => onAct(sizeKind, sized)}>
              {sizeKind === "raise" ? "Raise to" : "Bet"} {chips(sized)}
            </Button>
          )}
          {legal.has("all_in") && (
            <Button size="lg" className="bg-gold text-zinc-900 hover:bg-gold/90" onClick={() => onAct("all_in")}>
              All in {chips(view.max_raise ?? view.my_stack)}
            </Button>
          )}
        </div>
      </div>
    </motion.div>
  );
}

const CATEGORY_TONE: Record<string, string> = {
  high_card: "bg-secondary text-secondary-foreground",
  pair: "bg-secondary text-secondary-foreground",
  two_pair: "bg-primary/20 text-primary",
  three_of_a_kind: "bg-primary/25 text-primary",
  straight: "bg-gold/25 text-gold",
  flush: "bg-gold/25 text-gold",
  full_house: "bg-gold/35 text-gold",
  four_of_a_kind: "bg-gold text-zinc-900",
  straight_flush: "bg-gold text-zinc-900",
  royal_flush: "bg-gold text-zinc-900",
};

/** My hole cards, large, with the best hand they make right now. */
export function MyHand({ view }: { view: SeatView }) {
  if (!view.my_hole_cards.length) return null;
  const best = view.my_best_hand;
  const inBest = new Set(best?.cards ?? []);
  const folded = view.players.find((p) => p.seat === view.my_seat)?.status === "folded";
  return (
    <div className={cn("flex items-end gap-3", folded && "opacity-50")}>
      <div className="flex -space-x-2">
        {view.my_hole_cards.map((c, i) => (
          <div key={`${view.hand_id}-${c}`} style={{ rotate: `${(i - (view.my_hole_cards.length - 1) / 2) * 5}deg` }}>
            <Card card={c} size="lg" delay={i * 0.08} glow={view.board.length >= 3 && inBest.has(c)} />
          </div>
        ))}
      </div>
      {best && (
        <motion.div
          key={best.name}
          initial={{ opacity: 0, x: -8 }}
          animate={{ opacity: 1, x: 0 }}
          className="mb-1 space-y-1"
        >
          <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{folded ? "You folded" : "Your hand"}</div>
          <div className={cn("rounded-lg px-2.5 py-1 text-sm font-semibold", CATEGORY_TONE[best.category])}>{best.name}</div>
        </motion.div>
      )}
    </div>
  );
}
