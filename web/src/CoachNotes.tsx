import { Check, GraduationCap, X } from "lucide-react";
import { motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { useChips } from "./display";
import type { CoachNote, CoachNotes, MoveGroup } from "./types";

const MOVE: Record<string, string> = { fold: "fold", check: "check", call: "call", bet: "bet", raise: "raise to", all_in: "all in" };

/** The Coach tab: my decisions from each hand beside what a solid player would do. */
export function CoachTab({ coaching, on }: { coaching: CoachNotes[]; on: boolean }) {
  if (!on) {
    return (
      <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
        Turn on <span className="font-medium text-foreground">Coach notes</span> in the Display menu. After each hand you play,
        you'll see what a solid player (the tight-aggressive bot) would have done at each of your decisions, from exactly what
        you could see.
      </p>
    );
  }
  if (!coaching.length) {
    return <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">Notes appear here after each hand you act in.</p>;
  }
  return (
    <div className="space-y-6">
      {coaching.slice(0, 10).map((c) => {
        const differ = c.decisions.filter((d) => !d.agrees).length;
        return (
          <section key={c.hand_id} className="space-y-2">
            <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Hand #{c.hand_id}
              <span className={cn("normal-case tracking-normal", differ ? "text-gold" : "text-primary")}>
                {differ ? `${differ} to review` : "all solid"}
              </span>
            </h3>
            {c.decisions.map((d, i) => (
              <Note key={i} d={d} />
            ))}
          </section>
        );
      })}
    </div>
  );
}

function Note({ d }: { d: CoachNote }) {
  const chips = useChips();
  const you = `${MOVE[d.you.kind] ?? d.you.kind}${d.you.amount && d.you.kind !== "call" ? ` ${chips(d.you.amount)}` : ""}`;
  const mix = Object.entries(d.coach.mix) as [MoveGroup, number][];
  const top = `${d.coach.top}${d.coach.top === "bet/raise" && d.coach.size ? ` ~${chips(d.coach.size)}` : ""}`;
  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      className={cn("space-y-2 rounded-lg border bg-card p-3", !d.agrees && "border-gold/50")}
    >
      <div className="flex items-center gap-2 text-sm">
        <span className="text-xs uppercase text-muted-foreground">{d.street}</span>
        <div className="flex -space-x-1">
          {d.board.map((c) => (
            <Card key={c} card={c} size="sm" />
          ))}
        </div>
        <div className="flex-1" />
        <span className="text-xs tabular-nums text-muted-foreground">
          pot {chips(d.pot)}
          {d.to_call > 0 && ` · ${chips(d.to_call)} to call`}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant="secondary" className="capitalize">
          You: {you}
        </Badge>
        <span className="flex items-center gap-1 capitalize">
          <GraduationCap className="size-4 text-gold" /> Coach: <span className="font-semibold">{top}</span>
        </span>
        <span className={cn("ml-auto flex items-center gap-1 text-xs font-medium", d.agrees ? "text-primary" : "text-gold")}>
          {d.agrees ? <Check className="size-3.5" /> : <X className="size-3.5" />}
          {d.agrees ? "Solid" : "Worth a look"}
        </span>
      </div>
      {d.coach.reason && <p className="text-sm text-muted-foreground">{d.coach.reason.replace(/\bits\b/g, "a solid")}</p>}
      <div className="flex flex-wrap gap-1.5 text-xs">
        {mix.length > 1 &&
          mix.map(([move, share]) => (
            <span key={move} className="rounded-md bg-secondary px-2 py-0.5 capitalize">
              {move} {Math.round(share * 100)}%
            </span>
          ))}
        {d.coach.hand_top_pct !== undefined && <Fact label="hand" value={`top ${d.coach.hand_top_pct}%`} />}
        {d.coach.equity_pct !== undefined && <Fact label="win chance" value={`${d.coach.equity_pct}%`} />}
        {d.coach.pot_odds_pct !== undefined && <Fact label="needed" value={`${d.coach.pot_odds_pct}%`} />}
      </div>
    </motion.div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <span className="rounded-md bg-secondary px-2 py-0.5">
      <span className="text-muted-foreground">{label}</span> {value}
    </span>
  );
}
