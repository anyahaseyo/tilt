import { Timer } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import type { SeatView } from "./types";

/**
 * Everyone left in an all-in hand is asked whether to run it twice. It runs twice only if
 * all say yes; no answer counts as no. Others see who the table is waiting on.
 */
export function RunTwicePrompt({ view, viewAt, onVote }: { view: SeatView; viewAt: number; onVote: (yes: boolean) => void }) {
  const vote = view.run_twice_vote;
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!vote) return;
    const id = setInterval(() => setNow(performance.now()), 250);
    return () => clearInterval(id);
  }, [vote]);
  if (!vote) return null;
  const left = Math.max(0, Math.ceil(vote.left_s - (now - viewAt) / 1000));
  const me = view.my_seat;
  const askMe = me !== null && vote.asked.includes(me) && !vote.answered.includes(me);
  const waiting = vote.asked.filter((s) => !vote.answered.includes(s)).map((s) => view.players.find((p) => p.seat === s)?.name ?? `Seat ${s + 1}`);
  return (
    <motion.div
      initial={{ y: 12, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="flex w-full flex-wrap items-center justify-center gap-3 rounded-2xl border border-gold/50 bg-card/95 p-3 shadow-2xl"
      role="group"
      aria-label="run it twice"
    >
      <span className="flex items-center gap-1 text-sm tabular-nums text-gold">
        <Timer className="size-4" /> {left}s
      </span>
      {askMe ? (
        <>
          <span className="text-sm font-semibold">Run it twice?</span>
          <span className="text-xs text-muted-foreground">Only if everyone says yes.</span>
          <Button onClick={() => onVote(true)}>Yes, twice</Button>
          <Button variant="secondary" onClick={() => onVote(false)}>
            No, once
          </Button>
        </>
      ) : (
        <span className="text-sm text-muted-foreground">Run it twice? Waiting on {waiting.join(", ") || "the table"}…</span>
      )}
    </motion.div>
  );
}
