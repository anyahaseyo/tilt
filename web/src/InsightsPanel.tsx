import { Bot, Brain, Download, GraduationCap, ScrollText, Sigma, Wallet } from "lucide-react";
import { motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { CoachTab } from "./CoachNotes";
import { describeAction } from "./poker";
import type { BotDecision, BotProfile, CoachNotes, HandRecord, Insights, Ledger, PlayerStats } from "./types";
import { useChips } from "./display";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  insights: Insights[];
  history: HandRecord[];
  thinkingOn: boolean;
  coaching: CoachNotes[];
  coachOn: boolean;
  ledger: Ledger | null;
  roomId: string;
  tab: string;
  onTabChange: (tab: string) => void;
}

/** "Behind the scenes": bot reasoning (after each hand), measured stats, and the hand log. */
export function InsightsPanel({ open, onOpenChange, insights, history, thinkingOn, coaching, coachOn, ledger, roomId, tab, onTabChange }: Props) {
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
        <Tabs value={tab} onValueChange={onTabChange} className="px-4 pb-6">
          <TabsList className="grid w-full grid-cols-5">
            <TabsTrigger value="thinking">
              <Bot /> Bots
            </TabsTrigger>
            <TabsTrigger value="stats">
              <Sigma /> Stats
            </TabsTrigger>
            <TabsTrigger value="log">
              <ScrollText /> Hands
            </TabsTrigger>
            <TabsTrigger value="coach">
              <GraduationCap /> Coach
            </TabsTrigger>
            <TabsTrigger value="ledger">
              <Wallet /> Ledger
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

          <TabsContent value="coach" className="pt-2">
            <CoachTab coaching={coaching} on={coachOn} />
          </TabsContent>

          <TabsContent value="ledger" className="pt-2">
            <LedgerTab ledger={ledger} roomId={roomId} />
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
  const chips = useChips();
  const amount = d.action.kind === "bet" || d.action.kind === "raise" ? ` ${chips(d.action.amount)}` : "";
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
      {d.tilt !== undefined && d.tilt >= 0.1 && (
        <p className="text-xs text-destructive">Playing on tilt ({Math.round(d.tilt * 100)}%): looser and wilder than its profile.</p>
      )}
      {d.tell && <p className="text-xs text-gold">Tell: {d.tell}</p>}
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
  const chips = useChips();
  const rows = Object.entries(stats).sort((a, b) => b[1].net - a[1].net);
  const pct = (v: number | null) => (v === null ? "–" : `${Math.round(v)}%`);
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm tabular-nums">
          <thead className="bg-secondary/60 text-xs text-muted-foreground">
            <tr>
              {["Player", "Hands", "VPIP", "PFR", "3-bet", "AF", "C-bet", "WTSD", "W$SD", "Net"].map((h) => (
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
                  <td className="px-2 text-right">{pct(s.three_bet_pct)}</td>
                  <td className="px-2 text-right">
                    {s.aggression ?? "–"}
                    {bot && <Target v={bot.aggression} raw />}
                  </td>
                  <td className="px-2 text-right">
                    {pct(s.cbet_pct)}
                    {bot && <Target v={bot.cbet_pct} />}
                  </td>
                  <td className="px-2 text-right">{pct(s.wtsd_pct)}</td>
                  <td className="px-2 text-right">{pct(s.wsd_pct)}</td>
                  <td className={cn("px-2 text-right font-semibold", s.net > 0 ? "text-primary" : s.net < 0 ? "text-destructive" : "")}>
                    {s.net > 0 ? "+" : ""}
                    {chips(s.net)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">
        VPIP: how often a player puts money in before the flop. PFR: how often they raise before the flop. 3-bet: how
        often they re-raise a single raise. AF: bets and raises per call after the flop. C-bet: how often the preflop
        raiser bets the flop. WTSD: how often they go to showdown after seeing a flop; W$SD: how often they win there.
        Small numbers under a bot's stat are what its personality aims for; they converge over many hands.
      </p>
      {Object.keys(bots).length > 0 && <Moods bots={bots} />}
    </div>
  );
}

/** Each bot's mood after the last hand: what moved it, and how it is steering itself. */
function Moods({ bots }: { bots: Record<string, BotProfile> }) {
  return (
    <section className="space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Bot moods</h3>
      {Object.entries(bots).map(([name, b]) => (
        <div key={name} className="space-y-1.5 rounded-lg border bg-card p-3 text-sm">
          <div className="flex items-center gap-2">
            <span className="font-semibold">{name}</span>
            <Badge variant="outline" className="capitalize">
              {b.style.replace("_", " ")}
            </Badge>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Bar label="tilt" value={b.mood.tilt} tone="bg-destructive" />
            <Bar label="confidence" value={b.mood.confidence} signed tone="bg-primary" />
            <Fact label="tilts" value={b.tilt_sensitivity >= 0.6 ? "easily" : b.tilt_sensitivity >= 0.3 ? "sometimes" : "rarely"} />
            {Object.entries(b.tells)
              .filter(([, v]) => v >= 0.3)
              .map(([k]) => (
                <Fact key={k} label="tell" value={k === "time" ? "think time" : "bet size"} />
              ))}
          </div>
          {b.mood.events.length > 0 && <p className="text-xs text-destructive">{b.mood.events.join(" · ")}</p>}
          <p className="text-xs text-muted-foreground">
            Self-correcting after {b.calibration.hands} hands: plays {signed(b.calibration.vpip_offset)} hands,{" "}
            raises {signed(b.calibration.pfr_offset)} to stay on its profile.
          </p>
        </div>
      ))}
    </section>
  );
}

function signed(offset: number): string {
  const pts = Math.round(offset * 100);
  return pts === 0 ? "as charted" : `${pts > 0 ? "+" : ""}${pts} pts`;
}

/** A 0..1 (or −1..1 when signed) value as a small bar. */
function Bar({ label, value, tone, signed: isSigned }: { label: string; value: number; tone: string; signed?: boolean }) {
  const left = isSigned ? Math.min(50, 50 + value * 50) : 0;
  const width = isSigned ? Math.abs(value) * 50 : value * 100;
  return (
    <span className="flex items-center gap-2 rounded-md bg-secondary px-2 py-0.5 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <span className="relative h-1.5 w-16 overflow-hidden rounded-full bg-black/40">
        {isSigned && <span className="absolute inset-y-0 left-1/2 w-px bg-white/30" />}
        <motion.span className={cn("absolute inset-y-0 rounded-full", tone)} initial={{ width: 0 }} animate={{ width: `${width}%`, left: `${left}%` }} />
      </span>
      {value.toFixed(2)}
    </span>
  );
}

function Target({ v, raw }: { v: number; raw?: boolean }) {
  return <div className="text-[10px] text-muted-foreground">aim {raw ? v : `${Math.round(v)}%`}</div>;
}

function HandLog({ h }: { h: HandRecord }) {
  const chips = useChips();
  const winners = Object.entries(h.result.won)
    .filter(([, won]) => won > 0)
    .map(([seat, won]) => {
      const hand = h.result.hand_names[seat];
      return `${h.names[Number(seat)] ?? `Seat ${seat}`} won ${chips(won)}${hand ? ` with ${hand}` : ""}`;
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

/** Buy-ins, cash-outs and net per person, who pays whom, and the hand-history download. */
function LedgerTab({ ledger, roomId }: { ledger: Ledger | null; roomId: string }) {
  const chips = useChips();
  const rows = [...(ledger?.players ?? [])].sort((a, b) => b.net - a.net);
  const base = `/api/rooms/${encodeURIComponent(roomId)}/hands`;
  return (
    <div className="space-y-5">
      {rows.length === 0 ? (
        <Empty>Nobody has bought in yet.</Empty>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr className="text-left">
              <th className="py-1 font-medium">Player</th>
              <th className="py-1 text-right font-medium">Bought in</th>
              <th className="py-1 text-right font-medium">Cashed out</th>
              <th className="py-1 text-right font-medium">On table</th>
              <th className="py-1 text-right font-medium">Net</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((r) => (
              <tr key={r.name} className="border-t">
                <td className="py-1.5">
                  {r.name}
                  {!r.seated && <span className="text-xs text-muted-foreground"> · left</span>}
                </td>
                <td className="py-1.5 text-right">{chips(r.bought_in)}</td>
                <td className="py-1.5 text-right">{r.cashed_out ? chips(r.cashed_out) : "–"}</td>
                <td className="py-1.5 text-right">{r.seated ? chips(r.stack) : "–"}</td>
                <td className={cn("py-1.5 text-right font-semibold", r.net > 0 ? "text-gold" : r.net < 0 ? "text-muted-foreground" : "")}>
                  {r.net > 0 ? "+" : ""}
                  {chips(r.net)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {ledger && ledger.transfers.length > 0 && (
        <section className="space-y-1.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">To settle up</h3>
          {ledger.transfers.map((t, i) => (
            <div key={i} className="rounded-lg border px-3 py-1.5 text-sm">
              <span className="font-medium">{t.from}</span> pays <span className="font-medium">{t.to}</span>{" "}
              <span className="font-semibold tabular-nums text-gold">{chips(t.amount)}</span>
            </div>
          ))}
        </section>
      )}
      <section className="space-y-1.5">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Hand history</h3>
        <p className="text-sm text-muted-foreground">Every hand at this table, with only what the table saw: folded cards are never included.</p>
        <div className="flex gap-2">
          <a className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-sm hover:bg-accent" href={`${base}?format=text`} download>
            <Download className="size-4" /> Text
          </a>
          <a className="inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-sm hover:bg-accent" href={`${base}?format=json`} download>
            <Download className="size-4" /> JSON
          </a>
        </div>
      </section>
    </div>
  );
}
