import { Clock, Coins, LayoutGrid, Spade } from "lucide-react";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { maxSeats, settingsErrors } from "./settings";
import type { RoomSettings, Variant } from "./types";

// Stakes presets: a 100 big blind starting stack, buy-ins from 40 to 200 big blinds.
const STAKES: [string, number, number][] = [
  ["1 / 2", 1, 2],
  ["5 / 10", 5, 10],
  ["10 / 20", 10, 20],
  ["25 / 50", 25, 50],
  ["100 / 200", 100, 200],
];

const VARIANTS: { id: Variant; name: string; blurb: string }[] = [
  { id: "NLHE", name: "No-Limit Hold'em", blurb: "Two hole cards. Bet any amount up to your stack." },
  { id: "PLO", name: "Pot-Limit Omaha", blurb: "Four hole cards, use exactly two. Raises capped at the pot." },
  { id: "PLO5", name: "5-Card PLO", blurb: "Five hole cards, still use exactly two. Up to 8 players." },
  { id: "PLO6", name: "6-Card PLO", blurb: "Six hole cards, still use exactly two. Up to 7 players." },
];

interface Props {
  value: RoomSettings;
  onChange: (next: RoomSettings) => void;
  /** Seats taken, so max seats can't drop below them (in-game editing). */
  minSeats?: number;
}

export function SettingsForm({ value: s, onChange, minSeats = 2 }: Props) {
  const errors = settingsErrors(s);
  const set = <K extends keyof RoomSettings>(key: K, v: RoomSettings[K]) => onChange({ ...s, [key]: v });
  const bb = s.big_blind || 1;

  return (
    <Tabs defaultValue="game" className="gap-4">
      <TabsList className="grid w-full grid-cols-4">
        <TabsTrigger value="game">
          <Spade /> Game
        </TabsTrigger>
        <TabsTrigger value="stakes">
          <Coins /> Stakes
        </TabsTrigger>
        <TabsTrigger value="table">
          <LayoutGrid /> Table
        </TabsTrigger>
        <TabsTrigger value="clock">
          <Clock /> Clock
        </TabsTrigger>
      </TabsList>

      <TabsContent value="game" className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-2">
          {VARIANTS.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => onChange({ ...s, variant: v.id, max_seats: Math.min(s.max_seats, maxSeats(v.id)) })}
              aria-pressed={s.variant === v.id}
              className={cn(
                "relative rounded-lg border p-4 text-left transition-colors hover:bg-accent/40",
                s.variant === v.id && "border-primary bg-primary/10",
              )}
            >
              {s.variant === v.id && (
                <motion.span
                  layoutId="variant-ring"
                  className="absolute inset-0 rounded-lg ring-2 ring-primary"
                  transition={{ type: "spring", stiffness: 500, damping: 35 }}
                />
              )}
              <div className="font-semibold">{v.name}</div>
              <div className="mt-1 text-sm text-muted-foreground">{v.blurb}</div>
            </button>
          ))}
        </div>
        <Toggle
          label="Rabbit hunting"
          hint="When a hand ends early, show the cards that would have come."
          checked={s.rabbit_hunting}
          onChange={(v) => set("rabbit_hunting", v)}
        />
      </TabsContent>

      <TabsContent value="stakes" className="space-y-5">
        <div className="flex flex-wrap gap-2">
          {STAKES.map(([label, sb, big]) => {
            const active = s.small_blind === sb && s.big_blind === big;
            return (
              <button
                key={label}
                type="button"
                onClick={() =>
                  onChange({
                    ...s,
                    small_blind: sb,
                    big_blind: big,
                    starting_stack: big * 100,
                    min_buy_in: big * 40,
                    max_buy_in: big * 200,
                    ante: 0,
                  })
                }
                className={cn(
                  "rounded-full border px-3 py-1 text-sm tabular-nums transition-colors hover:bg-accent",
                  active && "border-primary bg-primary/15 text-primary",
                )}
              >
                {label}
              </button>
            );
          })}
        </div>
        <div className="grid grid-cols-3 gap-3">
          <NumberField label="Small blind" value={s.small_blind} error={errors.small_blind} onChange={(v) => set("small_blind", v)} />
          <NumberField label="Big blind" value={s.big_blind} error={errors.big_blind} onChange={(v) => set("big_blind", v)} />
          <NumberField label="Ante" value={s.ante} error={errors.ante} onChange={(v) => set("ante", v)} />
        </div>
        <div className="grid grid-cols-3 gap-3">
          <NumberField
            label="Starting stack"
            value={s.starting_stack}
            hint={`${Math.round(s.starting_stack / bb)} BB`}
            error={errors.starting_stack}
            onChange={(v) => set("starting_stack", v)}
          />
          <NumberField
            label="Min buy-in"
            value={s.min_buy_in}
            hint={`${Math.round(s.min_buy_in / bb)} BB`}
            error={errors.min_buy_in}
            onChange={(v) => set("min_buy_in", v)}
          />
          <NumberField
            label="Max buy-in"
            value={s.max_buy_in}
            hint={`${Math.round(s.max_buy_in / bb)} BB`}
            error={errors.max_buy_in}
            onChange={(v) => set("max_buy_in", v)}
          />
        </div>
        <Toggle
          label="Rebuys and top-ups"
          hint="Between hands, players can add chips up to the max buy-in."
          checked={s.allow_rebuy}
          onChange={(v) => set("allow_rebuy", v)}
        />
      </TabsContent>

      <TabsContent value="table" className="space-y-5">
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <Label>Seats at the table</Label>
            <span className="text-sm tabular-nums text-muted-foreground">{s.max_seats}</span>
          </div>
          <Slider
            min={2}
            max={maxSeats(s.variant)}
            step={1}
            value={[s.max_seats]}
            onValueChange={([v]) => set("max_seats", Math.max(v, minSeats))}
            aria-label="seats at the table"
          />
        </div>
        <Toggle
          label="Approve new players"
          hint="Players ask to sit and the host lets them in."
          checked={s.seat_approval}
          onChange={(v) => set("seat_approval", v)}
        />
        <Toggle
          label="Show bot thinking"
          hint="After each hand, everyone can see why the bots acted. This also tells you who the bots are."
          checked={s.show_bot_thinking}
          onChange={(v) => set("show_bot_thinking", v)}
        />
        <Toggle
          label="Reveal bots"
          hint="Mark which seats are bots. Off: spot them yourself."
          checked={s.reveal_bots}
          onChange={(v) => set("reveal_bots", v)}
        />
      </TabsContent>

      <TabsContent value="clock" className="space-y-5">
        <div className="grid grid-cols-2 gap-3">
          <NumberField
            label="Time to act (s)"
            value={s.action_time_s}
            error={errors.action_time_s}
            onChange={(v) => set("action_time_s", v)}
          />
          <NumberField label="Time bank (s)" value={s.time_bank_s} onChange={(v) => set("time_bank_s", v)} />
        </div>
        <p className="text-sm text-muted-foreground">
          The time bank is used once the action clock runs out, and lasts the whole session.
        </p>
      </TabsContent>
    </Tabs>
  );
}

function NumberField(props: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  hint?: string;
  error?: string;
}) {
  const id = `f-${props.label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {props.label}
      </Label>
      <Input
        id={id}
        type="number"
        min={0}
        inputMode="numeric"
        value={Number.isFinite(props.value) ? props.value : ""}
        aria-invalid={props.error ? true : undefined}
        onChange={(e) => props.onChange(e.target.value === "" ? 0 : Math.floor(Number(e.target.value)))}
        className="tabular-nums"
      />
      <p className={cn("h-4 text-xs", props.error ? "text-destructive" : "text-muted-foreground")}>
        {props.error ?? props.hint}
      </p>
    </div>
  );
}

function Toggle(props: { label: string; hint: ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  const id = `t-${props.label.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border p-3">
      <div className="space-y-0.5">
        <Label htmlFor={id}>{props.label}</Label>
        <p className="text-sm text-muted-foreground">{props.hint}</p>
      </div>
      <Switch id={id} checked={props.checked} onCheckedChange={props.onChange} />
    </div>
  );
}
