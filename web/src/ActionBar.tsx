import { Eye, GraduationCap, Lightbulb, Timer } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { useCountdown } from "./useCountdown";
import { clamp, potSizedRaise, sortCards } from "./poker";
import type { ActionKind, Hint, SeatView } from "./types";
import { useChips } from "./display";
import { typingInField } from "./turn";

const QUICK_SIZES: [string, number][] = [
  ["⅓", 1 / 3],
  ["½", 0.5],
  ["⅔", 2 / 3],
  ["Pot", 1],
];

/** Shown only when it is my turn. Keyed by hand and street so the amount resets. */
export function ActionBar({
  view,
  viewAt,
  onAct,
  hint = null,
  onHint,
}: {
  view: SeatView;
  viewAt: number;
  onAct: (kind: ActionKind, amount?: number) => void;
  /** The latest hint; shown only if it's for this decision. */
  hint?: Hint | null;
  /** Ask for a hint (absent when hints are off at this table). */
  onHint?: () => void;
}) {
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
  const [asked, setAsked] = useState(false);
  const current = hint && hint.hand_id === view.hand_id && hint.actions === view.action_log_this_hand.length ? hint : null;
  const askHint = () => {
    if (!onHint || current) return;
    setAsked(true);
    onHint();
  };

  // Keyboard: F fold, C check/call, R bet/raise the chosen size, 1–4 pick a size, Shift+A all in.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || typingInField(e)) return;
      const key = e.key.toLowerCase();
      const has = (k: ActionKind) => view.legal_actions.includes(k);
      let handled = true;
      if (key === "f" && has("fold")) onAct("fold");
      else if (key === "c" && has("check")) onAct("check");
      else if (key === "c" && has("call")) onAct("call");
      else if ((key === "r" || key === "b") && canSize && (sized < hi || !has("all_in"))) onAct(sizeKind, sized);
      else if (key === "a" && e.shiftKey && has("all_in")) onAct("all_in");
      else if (key === "h" && onHint) askHint();
      else if (canSize && lo < hi && "1234".includes(key) && key !== "") setAmount(potSizedRaise(view, QUICK_SIZES[Number(key) - 1][1]));
      else handled = false;
      if (handled) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <motion.div
      initial={{ y: 24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="w-full space-y-3 rounded-2xl border bg-card/95 p-3 shadow-2xl backdrop-blur"
      role="group"
      aria-label="your action"
    >
      {current ? (
        <HintCard hint={current} canSize={canSize && lo < hi} onSize={(v) => setAmount(clamp(v, lo, hi))} />
      ) : (
        asked && onHint && <p className="text-center text-xs text-muted-foreground">The coach is thinking…</p>
      )}
      {canSize && lo < hi && (
        <div className="flex items-center gap-2">
          {QUICK_SIZES.map(([label, fraction], i) => (
            <Button key={label} size="sm" variant="secondary" onClick={() => setAmount(potSizedRaise(view, fraction))} title={`key ${i + 1}`}>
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
          {canSize && (sized < hi || !legal.has("all_in")) && (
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
      <div className="flex items-center justify-center gap-3">
        <p className="hidden text-center text-[10px] text-muted-foreground sm:block">
          Keys: F fold · C check/call · R {sizeKind} · 1–4 size · Shift+A all in{onHint && " · H hint"}
        </p>
        {onHint && !current && (
          <Button size="sm" variant="ghost" className="h-6 px-2 text-xs" onClick={askHint} disabled={asked}>
            <Lightbulb className="size-3.5" /> Hint
          </Button>
        )}
      </div>
    </motion.div>
  );
}

const HINT_MOVE: Record<string, string> = { fold: "Fold", check: "Check", call: "Call", "bet/raise": "Bet or raise" };

/** The coach's pick for the decision I'm facing, with its reasoning and how sure it is. */
function HintCard({ hint, canSize, onSize }: { hint: Hint; canSize: boolean; onSize: (amount: number) => void }) {
  const chips = useChips();
  const c = hint.coach;
  const share = Math.round((c.mix[c.top] ?? 0) * 100);
  const move =
    c.top === "bet/raise" && c.size ? `${hint.to_call ? "Raise to" : "Bet"} about ${chips(c.size)}` : c.top === "call" ? `Call ${chips(hint.to_call)}` : HINT_MOVE[c.top];
  const others = Object.entries(c.mix).filter(([m]) => m !== c.top);
  return (
    <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} className="space-y-1 rounded-xl border border-gold/40 bg-gold/10 p-2.5 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <GraduationCap className="size-4 text-gold" />
        <span>
          Coach: <span className="font-semibold">{move}</span>
        </span>
        <span className="text-xs text-muted-foreground">
          {share}% of the time{others.length > 0 && `, else ${others.map(([m, s]) => `${m} ${Math.round((s ?? 0) * 100)}%`).join(", ")}`}
        </span>
        {canSize && c.top === "bet/raise" && c.size && (
          <Button size="sm" variant="secondary" className="ml-auto h-6 px-2 text-xs" onClick={() => onSize(c.size!)}>
            Use this size
          </Button>
        )}
      </div>
      {c.reason && <p className="text-xs text-muted-foreground">{c.reason.replace(/\bits\b/g, "a solid")}</p>}
      {(c.equity_pct !== undefined || c.pot_odds_pct !== undefined) && (
        <p className="text-xs text-muted-foreground">
          {c.equity_pct !== undefined && `Win chance about ${c.equity_pct}%`}
          {c.pot_odds_pct !== undefined && ` · you need ${c.pot_odds_pct}% to call`}
        </p>
      )}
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

const VERDICT: Record<string, [string, string]> = {
  won: ["…and it would have won", "text-gold"],
  split: ["…and it would have split the pot", "text-primary"],
  lost: ["…and it would have lost anyway", "text-muted-foreground"],
};

/**
 * My hole cards, large, with the best hand they make right now. After a hand: what a
 * folded hand would have made, and buttons to show my cards (click a card to show just it).
 */
export function MyHand({
  view,
  onShow,
  sevenDeuce = false,
  won = false,
}: {
  view: SeatView;
  onShow: (cards: string[]) => void;
  /** The room plays the 7-2 game. */
  sevenDeuce?: boolean;
  /** I won chips in the hand that just ended. */
  won?: boolean;
}) {
  if (!view.my_hole_cards.length) return null;
  const best = view.my_best_hand;
  const perBoard = (view.boards?.length ?? 1) > 1 ? view.my_best_hands : null;
  const inBest = new Set(best?.cards ?? []);
  const folded = view.players.find((p) => p.seat === view.my_seat)?.status === "folded";
  const over = view.street === "complete";
  const seat = String(view.my_seat);
  const shown = new Set(view.shown_by_choice[seat] ?? []);
  const canShow = over && !view.shown_cards_at_showdown[seat] && shown.size < view.my_hole_cards.length;
  const whatIf = over && folded ? view.my_folded_hand : null;
  const whatIfCards = new Set(whatIf?.cards ?? []);
  const ranks = view.my_hole_cards.map((c) => c[0]).sort().join("");
  const bounty = (view.side_payments ?? []).filter((p) => p.game === "seven_deuce" && p.payee === view.my_seat);
  const claim = over && sevenDeuce && won && ranks === "27" && canShow && !bounty.length;
  const chipsFmt = (n: number) => n.toLocaleString();
  const cards = sortCards(view.my_hole_cards);
  const big = cards.length <= 4; // five or six cards stay a size down so they fit
  return (
    <div className="flex items-end justify-center gap-3">
      <div className={cn("flex -space-x-2", folded && !whatIf && "opacity-50")}>
        {cards.map((c, i) => {
          const card = (
            <Card
              card={c}
              size={big ? "xl" : "lg"}
              delay={i * 0.08}
              dim={folded && !(whatIf && whatIfCards.has(c))}
              glow={(view.board.length >= 3 && inBest.has(c) && !folded) || (whatIf !== null && whatIfCards.has(c)) || shown.has(c)}
            />
          );
          return (
            <div key={`${view.hand_id}-${c}`} className="relative" style={{ rotate: `${(i - (cards.length - 1) / 2) * 5}deg` }}>
              {shown.has(c) && (
                <span className="absolute -top-2 left-1/2 z-10 -translate-x-1/2 rounded-full bg-gold px-1.5 text-[9px] font-bold uppercase text-zinc-900">
                  shown
                </span>
              )}
              {canShow && !shown.has(c) ? (
                <button type="button" onClick={() => onShow([c])} title="Show this card to the table" aria-label={`show ${c}`}>
                  {card}
                </button>
              ) : (
                card
              )}
            </div>
          );
        })}
      </div>
      <div className="mb-1 space-y-1">
        {whatIf ? (
          <motion.div key={`whatif-${view.hand_id}`} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="space-y-1">
            <div className="text-[11px] uppercase tracking-wider text-muted-foreground">You folded. You'd have had</div>
            <div className={cn("rounded-lg px-2.5 py-1 text-sm font-semibold", CATEGORY_TONE[whatIf.category])}>{whatIf.name}</div>
            {view.my_fold_verdict && (
              <div className={cn("text-xs font-medium", VERDICT[view.my_fold_verdict][1])}>{VERDICT[view.my_fold_verdict][0]}</div>
            )}
          </motion.div>
        ) : perBoard ? (
          <div className="space-y-1">
            <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{folded ? "You folded" : "Your hands"}</div>
            {perBoard.map(
              (h, b) =>
                h && (
                  <div key={b} className={cn("rounded-lg px-2.5 py-0.5 text-sm font-semibold", CATEGORY_TONE[h.category], folded && "opacity-60")}>
                    <span className="mr-1.5 text-[10px] uppercase opacity-70">{view.bomb_pot ? "Board" : "Run"} {b + 1}</span>
                    {h.name}
                  </div>
                ),
            )}
          </div>
        ) : (
          best && (
            <motion.div key={best.name} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="space-y-1">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{folded ? "You folded" : "Your hand"}</div>
              <div className={cn("rounded-lg px-2.5 py-1 text-sm font-semibold", CATEGORY_TONE[best.category], folded && "opacity-60")}>
                {best.name}
              </div>
            </motion.div>
          )
        )}
        {bounty.length > 0 && (
          <div className="rounded-lg bg-gold px-2.5 py-1 text-sm font-semibold text-zinc-900">
            7-2 bounty: +{chipsFmt(bounty.reduce((t, p) => t + p.amount, 0))}
          </div>
        )}
        {claim ? (
          <Button size="sm" className="h-7 bg-gold text-zinc-900 hover:bg-gold/90" onClick={() => onShow(view.my_hole_cards)}>
            <Eye /> Show your 7-2 to collect
          </Button>
        ) : (
          canShow && (
            <Button size="sm" variant="secondary" className="h-7" onClick={() => onShow(view.my_hole_cards)}>
              <Eye /> Show {shown.size ? "the rest" : "cards"}
            </Button>
          )
        )}
      </div>
    </div>
  );
}
