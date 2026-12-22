import { Bot, Brain, ScrollText, Sigma } from "lucide-react";
import { motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { describeAction } from "./poker";
import type { BotDecision, BotProfile, HandRecord, Insights, PlayerStats } from "./types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  insights: Insights[];
  history: HandRecord[];
  thinkingOn: boolean;
}

/** "Behind the scenes": bot reasoning (after each hand), measured stats, and the hand log. */
export function InsightsPanel({ open, onOpenChange, insights, history, thinkingOn }: Props) {
  const latest = insights[0];
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="left" className="w-full overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <Brain className="size-5 text-gold" /> Behind the scenes
          </SheetTitle>
          <SheetDescription>
            What the bots were thinking is shown only once a hand is over, never during it. Nobody's folded cards are shown.
          </SheetDescription>
        </SheetHeader>
        <Tabs defaultValue="thinking" className="px-4 pb-6">
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="thinking">
              <Bot /> Bot thinking
            </TabsTrigger>
            <TabsTrigger value="stats">
              <Sigma /> Stats
            </TabsTrigger>
            <TabsTrigger value="log">
              <ScrollText /> Hand log
            </TabsTrigger>
          </TabsList>

          <TabsContent value="thinking" className="space-y-6 pt-2">
            {!thinkingOn && (
              <Empty>The host has bot thinking turned off. Turn on "Show bot thinking" in the table settings.</Empty>
            )}
            {thinkingOn && !insights.some((i) => i.decisions.length) && <Empty>Bot decisions appear here after each hand.</Empty>}
            {insights
              .filter((i) => i.decisions.length)
              .slice(0, 10)
              .map((i) => (
                <section key={i.hand_id} className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Hand #{i.hand_id}</h3>
                  {i.decisions.map((d, k) => (
                    <DecisionCard key={k} d={d} profile={i.bots[d.name]} />
                  ))}
                </section>
              ))}
          </TabsContent>

          <TabsContent value="stats" className="pt-2">
            {latest ? <StatsTable stats={latest.stats} bots={latest.bots} /> : <Empty>Stats start after the first hand.</Empty>}
          </TabsContent>

          <TabsContent value="log" className="space-y-3 pt-2">
            {history.length ? history.map((h) => <HandLog key={h.hand_id} h={h} />) : <Empty>Finished hands appear here.</Empty>}
          </TabsContent>
        </Tabs>
      </SheetContent>
    </Sheet>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">{children}</p>;
}

const KIND_TONE: Record<string, string> = {
  fold: "bg-destructive/20 text-destructive",
  check: "bg-secondary text-secondary-foreground",
  call: "bg-secondary text-secondary-foreground",
  bet: "bg-primary/20 text-primary",
  raise: "bg-primary/20 text-primary",
  all_in: "bg-gold/25 text-gold",
};

function DecisionCard({ d, profile }: { d: BotDecision; profile?: BotProfile }) {
  const amount = d.action.kind === "bet" || d.action.kind === "raise" ? ` ${d.action.amount.toLocaleString()}` : "";
  return (
    <motion.div initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="space-y-2 rounded-lg border bg-card p-3">
      <div className="flex items-center gap-2 text-sm">
        <span className="font-semibold">{d.name}</span>
        {profile && (
          <Badge variant="outline" className="capitalize">
            {profile.style.replace("_", " ")}
          </Badge>
        )}
        <span className="text-xs uppercase text-muted-foreground">{d.street}</span>
        <div className="flex-1" />
        <span className={cn("rounded px-2 py-0.5 text-xs font-semibold capitalize", KIND_TONE[d.action.kind])}>
          {d.action.kind.replace("_", " ")}
          {amount}
        </span>
      </div>
      {d.reason && <p className="text-sm">{d.reason}</p>}
      <div className="flex flex-wrap gap-1.5">
        {d.spot && <Fact label="spot" value={d.spot} />}
        {d.hand_top_pct !== undefined && <Fact label="hand" value={`top ${d.hand_top_pct}%`} />}
        {d.play_top_pct !== undefined && <Fact label="plays" value={`top ${d.play_top_pct}%`} />}
        {d.position_factor !== undefined && <Fact label="position" value={`×${d.position_factor}`} />}
        {d.equity_pct !== undefined && <Meter label="equity" value={d.equity_pct} mark={d.pot_odds_pct} />}
        {d.pot_odds_pct !== undefined && <Fact label="pot odds" value={`${d.pot_odds_pct}%`} />}
        {d.strong_pct !== undefined && <Fact label="strong at" value={`${d.strong_pct}%`} />}
      </div>
      {d.rolls && d.rolls.length > 0 && (
        <p className="text-xs text-muted-foreground">Dice: {d.rolls.join(" · ")}</p>
      )}
      {d.adjusted && <p className="text-xs text-muted-foreground">Adjusted: {d.adjusted}</p>}
    </motion.div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <span className="rounded-md bg-secondary px-2 py-0.5 text-xs">
      <span className="text-muted-foreground">{label}</span> {value}
    </span>
  );
}

/** Equity as a bar, with the pot-odds price marked on it. */
function Meter({ label, value, mark }: { label: string; value: number; mark?: number }) {
  return (
    <span className="flex items-center gap-2 rounded-md bg-secondary px-2 py-0.5 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <span className="relative h-1.5 w-20 overflow-hidden rounded-full bg-black/40">
        <motion.span
          className="absolute inset-y-0 left-0 rounded-full bg-primary"
          initial={{ width: 0 }}
          animate={{ width: `${value}%` }}
        />
        {mark !== undefined && <span className="absolute inset-y-0 w-0.5 bg-gold" style={{ left: `${mark}%` }} />}
      </span>
      {value}%
    </span>
  );
}

function StatsTable({ stats, bots }: { stats: Record<string, PlayerStats>; bots: Record<string, BotProfile> }) {
  const rows = Object.entries(stats).sort((a, b) => b[1].net - a[1].net);
  const pct = (v: number | null) => (v === null ? "–" : `${Math.round(v)}%`);
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm tabular-nums">
          <thead className="bg-secondary/60 text-xs text-muted-foreground">
            <tr>
              {["Player", "Hands", "VPIP", "PFR", "AF", "WTSD", "Net"].map((h) => (
                <th key={h} className={cn("px-2 py-2 font-medium", h === "Player" ? "text-left" : "text-right")}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, s]) => {
              const bot = bots[name];
              return (
                <tr key={name} className="border-t">
                  <td className="px-2 py-2">
                    <div className="font-medium">{name}</div>
                    {bot && <div className="text-xs capitalize text-muted-foreground">{bot.style.replace("_", " ")} bot</div>}
                  </td>
                  <td className="px-2 text-right">{s.hands}</td>
                  <td className="px-2 text-right">
                    {pct(s.vpip_pct)}
                    {bot && <Target v={bot.vpip_pct} />}
                  </td>
                  <td className="px-2 text-right">
                    {pct(s.pfr_pct)}
                    {bot && <Target v={bot.pfr_pct} />}
                  </td>
                  <td className="px-2 text-right">
                    {s.aggression ?? "–"}
                    {bot && <Target v={bot.aggression} raw />}
                  </td>
                  <td className="px-2 text-right">{pct(s.wtsd_pct)}</td>
                  <td className={cn("px-2 text-right font-semibold", s.net > 0 ? "text-primary" : s.net < 0 ? "text-destructive" : "")}>
                    {s.net > 0 ? "+" : ""}
                    {s.net.toLocaleString()}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        VPIP: how often a player puts money in before the flop. PFR: how often they raise before the flop. AF: bets and
        raises per call after the flop. WTSD: how often they go to showdown after seeing a flop. Small numbers under a
        bot's stat are what its personality aims for; they converge over many hands.
      </p>
    </div>
  );
}

function Target({ v, raw }: { v: number; raw?: boolean }) {
  return <div className="text-[10px] text-muted-foreground">aim {raw ? v : `${Math.round(v)}%`}</div>;
}

function HandLog({ h }: { h: HandRecord }) {
  const winners = Object.entries(h.result.won)
    .filter(([, chips]) => chips > 0)
    .map(([seat, chips]) => {
      const hand = h.result.hand_names[seat];
      return `${h.names[Number(seat)] ?? `Seat ${seat}`} won ${chips.toLocaleString()}${hand ? ` with ${hand}` : ""}`;
    });
  return (
    <details className="group rounded-lg border bg-card p-3">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-sm">
        <span className="font-semibold">#{h.hand_id}</span>
        <span className="flex gap-0.5">
          {h.board.map((c) => (
            <Card key={c} card={c} size="sm" />
          ))}
        </span>
        <span className="flex-1 truncate text-muted-foreground">{winners.join("; ")}</span>
      </summary>
      <ol className="mt-2 space-y-0.5 text-xs text-muted-foreground">
        {h.actions.map((a, i) => (
          <li key={i}>
            <span className="mr-1 uppercase text-muted-foreground/60">{a.street}</span>
            {describeAction(a, h.names[a.seat] ?? "?")}
          </li>
        ))}
        {Object.entries(h.result.shown_cards).map(([seat, cards]) => (
          <li key={`s${seat}`}>
            {h.names[Number(seat)]} showed {cards.join(" ")}
            {h.result.hand_names[seat] ? ` (${h.result.hand_names[seat]})` : ""}
          </li>
        ))}
      </ol>
    </details>
  );
}
