import { Bomb, Clock, Coins, LayoutGrid, Spade } from "lucide-react";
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

const VARIANT_SHORT: Partial<Record<Variant, string>> = { NLHE: "Hold'em", PLO: "PLO", PLO5: "PLO5", PLO6: "PLO6" };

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
      <TabsList className="grid w-full grid-cols-5">
        <TabsTrigger value="game">
          <Spade /> Game
        </TabsTrigger>
        <TabsTrigger value="stakes">
          <Coins /> Stakes
        </TabsTrigger>
        <TabsTrigger value="table">
          <LayoutGrid /> Table
        </TabsTrigger>
        <TabsTrigger value="extras">
          <Bomb /> Extras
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
        <Toggle
          label="Run it twice"
          hint="When players are all in before the river, everyone left is asked. If all say yes (no answer counts as no), the rest is dealt twice and each run wins half the pot."
          checked={s.run_it_twice}
          onChange={(v) => set("run_it_twice", v)}
        />
        {s.run_it_twice && (
          <NumberField
            label="Time to answer run it twice (s)"
            value={s.run_twice_vote_s}
            error={errors.run_twice_vote_s}
            onChange={(v) => set("run_twice_vote_s", v)}
          />
        )}
        <Toggle
          label="Straddle"
          hint={`The player after the big blind posts ${2 * bb} and acts last before the flop. Needs 3 or more players.`}
          checked={s.straddle}
          onChange={(v) => set("straddle", v)}
        />
      </TabsContent>

      <TabsContent value="extras" className="space-y-5">
        <Section title="Bomb pots" hint="Everyone posts the same amount and play starts on the flop. The host can also call one any time.">
          <div className="grid grid-cols-2 gap-3">
            <NumberField
              label="Everyone posts (BB)"
              value={s.bomb_pot_bb}
              hint={`${s.bomb_pot_bb * bb} chips each`}
              error={errors.bomb_pot_bb}
              onChange={(v) => set("bomb_pot_bb", v)}
            />
            <NumberField
              label="Every nth hand"
              value={s.bomb_pot_every_n}
              hint={s.bomb_pot_every_n ? `every ${s.bomb_pot_every_n} hands` : "off: only when called"}
              error={errors.bomb_pot_every_n}
              onChange={(v) => set("bomb_pot_every_n", v)}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Bomb pots are played as</Label>
            <div className="flex flex-wrap gap-2">
              {(["", ...VARIANTS.map((v) => v.id)] as (Variant | "")[]).map((id) => (
                <button
                  key={id || "same"}
                  type="button"
                  aria-pressed={s.bomb_pot_variant === id}
                  onClick={() => set("bomb_pot_variant", id)}
                  className={cn(
                    "rounded-full border px-3 py-1 text-sm transition-colors hover:bg-accent",
                    s.bomb_pot_variant === id && "border-primary bg-primary/15 text-primary",
                  )}
                >
                  {id ? (VARIANT_SHORT[id] ?? id) : "Same as the table"}
                </button>
              ))}
            </div>
          </div>
          <Toggle
            label="Double board"
            hint="Two boards; each pot is split between the best hand on each. 5- and 6-card PLO drop to fewer cards when there are too many players for the deck."
            checked={s.bomb_pot_double_board}
            onChange={(v) => set("bomb_pot_double_board", v)}
          />
        </Section>
        <Section title="Side games">
          <Toggle
            label="7-2 game"
            hint={`Win a pot with 7-2 and show it: everyone else dealt in pays you ${s.seven_deuce_bb} BB (${s.seven_deuce_bb * bb}).`}
            checked={s.seven_deuce}
            onChange={(v) => set("seven_deuce", v)}
          />
          {s.seven_deuce && (
            <NumberField label="7-2 bounty (BB)" value={s.seven_deuce_bb} error={errors.seven_deuce_bb} onChange={(v) => set("seven_deuce_bb", v)} />
          )}
          <Toggle
            label="Nit game"
            hint={`Everyone holds a nit until they win a pot. The last one still holding it pays ${s.nit_game_bb} BB (${s.nit_game_bb * bb}) to each player who won one, then a new round starts.`}
            checked={s.nit_game}
            onChange={(v) => set("nit_game", v)}
          />
          {s.nit_game && (
            <NumberField label="Nit payment (BB)" value={s.nit_game_bb} error={errors.nit_game_bb} onChange={(v) => set("nit_game_bb", v)} />
          )}
          <Toggle
            label="Firetruck"
            hint={`Win three pots in a row: everyone else dealt in pays you ${s.firetruck_bb} BB (${s.firetruck_bb * bb}). Losing a hand you're dealt into resets the count; sitting out doesn't.`}
            checked={s.firetruck}
            onChange={(v) => set("firetruck", v)}
          />
          {s.firetruck && (
            <NumberField label="Firetruck bounty (BB)" value={s.firetruck_bb} error={errors.firetruck_bb} onChange={(v) => set("firetruck_bb", v)} />
          )}
        </Section>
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
          label="Coach hints for everyone"
          hint="Anyone can ask the coach what to do on their turn. Off: hints only work when you're the only person seated."
          checked={s.allow_hints}
          onChange={(v) => set("allow_hints", v)}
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
        <Section title="Pace" hint="Breathing room so everyone can follow the action.">
          <PaceSlider
            label="After a showdown"
            hint="Time to see who had what before the next hand."
            value={s.showdown_pause_s}
            max={15}
            onChange={(v) => set("showdown_pause_s", v)}
          />
          <PaceSlider
            label="Between other hands"
            value={s.hand_pause_s}
            max={10}
            onChange={(v) => set("hand_pause_s", v)}
          />
          <PaceSlider
            label="Before each street"
            hint="A beat before the flop, turn and river. All-in runouts come a street at a time."
            value={s.street_pause_s}
            max={5}
            onChange={(v) => set("street_pause_s", v)}
          />
        </Section>
      </TabsContent>
    </Tabs>
  );
}

function PaceSlider(props: { label: string; hint?: string; value: number; max: number; onChange: (v: number) => void }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-sm">
        <span>{props.label}</span>
        <span className="tabular-nums text-muted-foreground">{props.value}s</span>
      </div>
      <Slider min={0} max={props.max} step={0.5} value={[props.value]} onValueChange={([v]) => props.onChange(v)} aria-label={props.label} />
      {props.hint && <p className="text-xs text-muted-foreground">{props.hint}</p>}
    </div>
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

function Section(props: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <div>
        <h3 className="text-sm font-semibold">{props.title}</h3>
        {props.hint && <p className="text-sm text-muted-foreground">{props.hint}</p>}
      </div>
      {props.children}
    </section>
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
