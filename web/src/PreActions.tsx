import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { myActionCount, type PreAction, type PreChoice, preChoiceActive } from "./turn";
import type { SeatView } from "./types";

const OPTIONS: [PreAction, string, string][] = [
  ["check_fold", "Check / Fold", "Check if nobody bets, otherwise fold"],
  ["check", "Check", "Check if nobody bets; if someone does, you decide"],
  ["call_any", "Call any", "Call whatever is bet (or check)"],
];

/** While waiting for my turn: tick what to do when it comes. Cleared once I act. */
export function PreActions({ view, choice, onChoose }: { view: SeatView; choice: PreChoice | null; onChoose: (c: PreChoice | null) => void }) {
  const active = preChoiceActive(choice, view);
  return (
    <motion.div
      initial={{ y: 12, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="flex w-full max-w-md items-center gap-2 rounded-xl border bg-card/80 p-2 backdrop-blur"
      role="group"
      aria-label="pre-action"
    >
      <span className="hidden pl-1 text-[11px] uppercase tracking-wider text-muted-foreground sm:inline">When it's your turn</span>
      {OPTIONS.map(([kind, label, hint]) => (
        <button
          key={kind}
          type="button"
          title={hint}
          aria-pressed={active === kind}
          onClick={() => onChoose(active === kind ? null : { kind, hand_id: view.hand_id, myActions: myActionCount(view) })}
          className={cn(
            "flex-1 rounded-lg border px-2 py-1.5 text-xs font-medium transition-colors hover:bg-accent",
            active === kind && "border-primary bg-primary/15 text-primary",
          )}
        >
          {label}
        </button>
      ))}
    </motion.div>
  );
}
