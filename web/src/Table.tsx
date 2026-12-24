import { Bot, Flame, MoreVertical, Plus, UserMinus, Wallet, WifiOff } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { Card } from "./Card";
import { ClockRing } from "./Clock";
import { blindSeats, describeAction, sortCards } from "./poker";
import { ARCHETYPES, type HandResult, type PlayerStats, type PlayerView, type RoomInfo, type RoomSeat, type SeatView } from "./types";
import { useChips, useDisplay } from "./display";
import type { SavedProfile } from "./profiles";
import { HOLE_CARDS } from "./settings";

export interface TableActions {
  onSit: (seat: number) => void;
  onAddBot: (seat: number, profile: string) => void;
  onKick: (seat: number) => void;
  onSetStack: (seat: number, name: string, stack: number) => void;
  onStart: () => void;
}

interface Props extends TableActions {
  view: SeatView;
  viewAt: number;
  room: RoomInfo;
  result: HandResult | null;
  isHost: boolean;
  /** Stats so far, by player name (for the HUD). */
  stats?: Record<string, PlayerStats>;
  /** Bots built from real players, offered in the add-bot menu. */
  profiles?: SavedProfile[];
}

/** Where slot `k` (0 = bottom, clockwise) sits on the oval, in % of the table box. */
function spot(k: number, n: number, rx: number, ry: number) {
  const angle = Math.PI / 2 + (k * 2 * Math.PI) / n;
  return { left: `${50 + rx * Math.cos(angle)}%`, top: `${50 + ry * Math.sin(angle)}%` };
}

export function Table(props: Props) {
  const chips = useChips();
  const { view, room, result } = props;
  const n = room.settings.max_seats;
  const players = new Map(view.players.map((p) => [p.seat, p]));
  const roomSeats = new Map(room.seats.map((s) => [s.seat, s]));
  const anchor = view.my_seat ?? 0; // my seat at the bottom; spectators see seat 0 there
  const { sb, bb } = blindSeats(view);
  const inHand = view.street !== "waiting";
  const names = new Map(view.players.map((p) => [p.seat, p.name]));
  const boards = view.boards?.length ? view.boards : [view.board];
  // Two boards are a double-board bomb pot, or a hand run twice.
  const boardLabel = view.bomb_pot > 0 ? "Board" : "Run";

  return (
    <div className="relative mx-auto aspect-[4/5] w-full max-w-5xl sm:aspect-[16/9] sm:max-w-[min(64rem,max(30rem,calc((100dvh-23rem)*16/9)))]">
      <div className="felt absolute inset-[9%_7%] rounded-[50%] sm:inset-[10%_8%] sm:rounded-[999px]" />

      {/* Center: board, rabbit cards, pot, result. */}
      <div className="absolute inset-x-0 top-1/2 flex -translate-y-1/2 flex-col items-center gap-3">
        {view.bomb_pot > 0 && view.street !== "waiting" && (
          <div className="rounded-full bg-orange-500/90 px-3 py-0.5 text-[11px] font-bold uppercase tracking-wider text-white">
            Bomb pot · {chips(view.bomb_pot)} each
          </div>
        )}
        {boards.map((board, b) => {
          const best = new Set(view.my_best_hands?.[b]?.cards ?? (b === 0 ? view.my_best_hand?.cards : []) ?? []);
          return (
            <div key={b} className={cn("flex items-center gap-1.5", boards.length > 1 ? "min-h-12" : "min-h-16")}>
              {boards.length > 1 && (
                <span className="w-12 text-right text-[10px] font-semibold uppercase tracking-wider text-white/60">
                  {boardLabel} {b + 1}
                </span>
              )}
              {board.map((c, i) => (
                <Card key={`${b}-${c}`} card={c} size={boards.length > 1 ? "sm" : "md"} glow={best.has(c)} delay={i < 3 ? i * 0.08 : 0} />
              ))}
              {b === 0 && view.rabbit_cards.map((c, i) => (
                <div key={c} className="relative">
                  <Card card={c} size="md" dim delay={0.3 + i * 0.12} />
                  {i === 0 && (
                    <span className="absolute -top-5 left-0 text-[10px] font-semibold uppercase tracking-wider text-white/60">
                      rabbit
                    </span>
                  )}
                </div>
              ))}
            </div>
          );
        })}
        <AnimatePresence mode="wait">
          {result ? (
            <ResultBanner key={`r${result.hand_id}`} result={result} names={names} />
          ) : view.pot > 0 ? (
            <motion.div
              key="pot"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              className="rounded-full bg-black/35 px-4 py-1 text-sm font-semibold tabular-nums text-white"
            >
              Pot {chips(view.pot)}
              {view.side_pots.length > 0 && (
                <span className="font-normal text-white/70"> · side {view.side_pots.map((p) => chips(p)).join(", ")}</span>
              )}
            </motion.div>
          ) : null}
        </AnimatePresence>
        {view.street === "waiting" && (
          <WaitingMessage room={room} isHost={props.isHost} onStart={props.onStart} />
        )}
      </div>

      {Array.from({ length: n }, (_, seat) => {
        const k = (seat - anchor + n) % n;
        const player = players.get(seat);
        const roomSeat = roomSeats.get(seat);
        const bet = player?.bet_this_street ?? 0;
        return (
          <div key={seat}>
            <div className="absolute -translate-x-1/2 -translate-y-1/2" style={spot(k, n, 46, 44)}>
              {roomSeat || player ? (
                <SeatPod
                  {...props}
                  seat={seat}
                  player={player}
                  roomSeat={roomSeat}
                  isMe={seat === view.my_seat}
                  marker={
                    seat === view.button
                      ? "D"
                      : !inHand || view.bomb_pot > 0
                        ? null
                        : seat === sb
                          ? "SB"
                          : seat === bb
                            ? "BB"
                            : null
                  }
                  straddler={inHand && view.bomb_pot === 0 && seat === view.straddle_seat}
                />
              ) : (
                <EmptySeat {...props} seat={seat} />
              )}
            </div>
            <AnimatePresence>
              {bet > 0 && (
                <motion.div
                  key={`${view.hand_id}-${view.street}-${seat}`}
                  className="absolute z-10 -translate-x-1/2 -translate-y-1/2"
                  style={spot(k, n, 30, 27)}
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.6, transition: { duration: 0.2 } }}
                >
                  <Chips amount={bet} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        );
      })}

      <ActionLog view={view} names={names} />
    </div>
  );
}

function WaitingMessage({ room, isHost, onStart }: { room: RoomInfo; isHost: boolean; onStart: () => void }) {
  if (room.status === "waiting" && isHost) {
    return (
      <Button size="lg" onClick={onStart} className="shadow-lg">
        Deal the first hand
      </Button>
    );
  }
  const text =
    room.status === "waiting" ? "Waiting for the host to start…" : room.status === "paused" ? "Paused" : "Waiting for players…";
  return <div className="rounded-full bg-black/35 px-4 py-1 text-sm text-white/80">{text}</div>;
}

function Chips({ amount }: { amount: number }) {
  const chips = useChips();
  return (
    <div className="flex items-center gap-1.5 rounded-full bg-black/45 py-0.5 pl-0.5 pr-2.5 text-xs font-semibold tabular-nums text-white shadow">
      <span className="size-4 rounded-full border-2 border-dashed border-white/80 bg-gold" />
      {chips(amount)}
    </div>
  );
}

interface SeatPodProps extends Props {
  seat: number;
  player?: PlayerView;
  roomSeat?: RoomSeat;
  isMe: boolean;
  marker: "D" | "SB" | "BB" | null;
  /** Posted the straddle this hand (three-handed, that's the button). */
  straddler: boolean;
}

function SeatPod({ view, viewAt, room, result, isHost, seat, player, roomSeat, isMe, marker, straddler, ...actions }: SeatPodProps) {
  const chips = useChips();
  const { hud } = useDisplay();
  const name = player?.name ?? roomSeat?.name ?? "";
  const seen = hud ? actions.stats?.[name] : undefined;
  const status = player?.status ?? "out";
  const inHand = view.street !== "waiting";
  const acting = view.to_act === seat;
  const folded = status === "folded" || (status === "out" && inHand);
  const shown = view.shown_cards_at_showdown[String(seat)] ?? view.shown_by_choice[String(seat)];
  const net = result?.net[String(seat)];
  const handName = result?.hand_names[String(seat)];
  const dealt = inHand && status !== "out" && status !== "folded" && view.street !== "complete";
  const isBot = roomSeat?.is_bot === true;

  return (
    <div className={cn("relative flex w-24 flex-col items-center sm:w-32", folded && "opacity-50")}>
      {/* Cards: mine are shown large below the table, so only others' here. */}
      {!isMe && (
        <div className="-mb-3 flex h-11 items-end -space-x-3">
          {shown
            ? sortCards(shown).map((c) => <Card key={c} card={c} size="sm" />)
            : dealt && Array.from({ length: HOLE_CARDS[view.variant] }, (_, i) => <Card key={i} size="sm" delay={i * 0.05} />)}
        </div>
      )}

      <motion.div
        layout
        animate={net !== undefined && net > 0 ? { scale: [1, 1.08, 1] } : { scale: 1 }}
        className={cn(
          "relative z-10 flex w-full items-center gap-2 rounded-full border bg-card/95 p-1 pr-3 shadow-lg backdrop-blur",
          isMe && "border-primary/70",
          acting && "border-gold",
          net !== undefined && net > 0 && "border-gold bg-gold/20",
        )}
      >
        <div className="relative grid size-9 shrink-0 place-items-center rounded-full bg-secondary text-sm font-bold uppercase sm:size-10">
          {isBot ? <Bot className="size-4" /> : name.slice(0, 1)}
          {acting && view.clock?.seat === seat && <ClockRing clock={view.clock} at={viewAt} total={room.settings.action_time_s} />}
        </div>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-xs font-medium sm:text-sm">{name}</div>
          <div className="text-xs font-semibold tabular-nums text-gold">
            {status === "all_in" ? "ALL IN" : chips(player?.stack ?? 0)}
          </div>
        </div>

        {isHost && !isMe && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button className="absolute -right-1 -top-1 grid size-6 place-items-center rounded-full border bg-card text-muted-foreground hover:text-foreground" aria-label={`manage ${name}`}>
                <MoreVertical className="size-3.5" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuLabel>{name}</DropdownMenuLabel>
              <DropdownMenuItem onSelect={() => actions.onSetStack(seat, name, player?.stack ?? 0)}>
                <Wallet /> Set stack
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => actions.onKick(seat)}>
                <UserMinus /> Remove from table
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
        {isHost && isMe && (
          <button
            className="absolute -right-1 -top-1 grid size-6 place-items-center rounded-full border bg-card text-muted-foreground hover:text-foreground"
            aria-label="set my stack"
            onClick={() => actions.onSetStack(seat, name, player?.stack ?? 0)}
          >
            <Wallet className="size-3.5" />
          </button>
        )}
      </motion.div>

      <div className="mt-1 flex h-5 items-center gap-1">
        {seen && (
          <span
            className="whitespace-nowrap rounded bg-black/70 px-1.5 text-[10px] leading-5 tabular-nums text-white/85"
            title={`VPIP / PFR / aggression over ${seen.hands} hands`}
          >
            {pct(seen.vpip_pct)}/{pct(seen.pfr_pct)}/{seen.aggression ?? "–"} · {seen.hands}h
          </span>
        )}
        {marker && (
          <span
            className={cn(
              "grid h-5 min-w-5 place-items-center rounded-full px-1 text-[10px] font-bold",
              marker === "D" ? "bg-white text-zinc-900" : "bg-secondary text-secondary-foreground",
            )}
          >
            {marker}
          </span>
        )}
        {straddler && (
          <span className="grid h-5 place-items-center rounded-full bg-secondary px-1.5 text-[10px] font-bold text-secondary-foreground" title="Straddled">
            STR
          </span>
        )}
        {room.settings.nit_game && view.nit_holders?.includes(seat) && (
          <span
            className="rounded-full bg-amber-400 px-1.5 text-[10px] font-bold uppercase leading-5 text-zinc-900"
            title="Hasn't won a pot this nit round"
          >
            nit
          </span>
        )}
        {room.settings.firetruck && (view.win_streaks?.[String(seat)] ?? 0) > 0 && (
          <span
            className="flex items-center gap-0.5 rounded-full bg-red-600 px-1.5 text-[10px] font-bold leading-5 text-white"
            title="Pots won in a row (three pays the firetruck bounty)"
          >
            <Flame className="size-3" /> {view.win_streaks[String(seat)]}/3
          </span>
        )}
        {roomSeat?.away && (
          <Badge variant="outline" className="h-5 gap-1 px-1.5 text-[10px]">
            <WifiOff className="size-3" /> away
          </Badge>
        )}
        {isBot && (
          <Badge variant="secondary" className="h-5 px-1.5 text-[10px]">
            bot
          </Badge>
        )}
      </div>

      <AnimatePresence>
        {net !== undefined && net !== 0 && (
          <motion.div
            key={`net-${result?.hand_id}`}
            initial={{ opacity: 0, y: 0 }}
            animate={{ opacity: 1, y: -18 }}
            exit={{ opacity: 0 }}
            className={cn(
              "pointer-events-none absolute -top-4 z-20 whitespace-nowrap rounded-full px-2 text-xs font-bold tabular-nums",
              net > 0 ? "bg-gold text-zinc-900" : "bg-black/60 text-white/80",
            )}
          >
            {net > 0 ? "+" : ""}
            {chips(net)}
            {handName && net > 0 && <span className="font-medium"> · {handName}</span>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function EmptySeat({ view, room, isHost, seat, onSit, onAddBot, profiles }: Props & { seat: number }) {
  const canSit = view.my_seat === null;
  const requested = room.pending.some((r) => r.seat === seat);
  if (!canSit && !isHost) {
    return <div className="size-12 rounded-full border border-dashed border-white/15" />;
  }
  return (
    <div className="flex flex-col items-center gap-1">
      {canSit && (
        <Button
          size="sm"
          variant="secondary"
          className="rounded-full shadow-lg"
          disabled={requested}
          onClick={() => onSit(seat)}
        >
          {requested ? "Requested" : room.settings.seat_approval && !isHost ? "Ask to sit" : "Sit here"}
        </Button>
      )}
      {isHost && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button size="sm" variant="ghost" className="h-7 rounded-full bg-black/25 text-xs text-white/80">
              <Plus className="size-3" /> Bot
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuLabel>Add a bot</DropdownMenuLabel>
            <DropdownMenuItem onSelect={() => onAddBot(seat, "random")}>Surprise me</DropdownMenuItem>
            <DropdownMenuSeparator />
            {ARCHETYPES.map((a) => (
              <DropdownMenuItem key={a} onSelect={() => onAddBot(seat, a)} className="capitalize">
                {a.replace("_", " ")}
              </DropdownMenuItem>
            ))}
            {profiles && profiles.length > 0 && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuLabel className="text-xs text-muted-foreground">Inspired by real players</DropdownMenuLabel>
                {profiles.map((p) => (
                  <DropdownMenuItem key={p.id} onSelect={() => onAddBot(seat, `profile:${p.id}`)}>
                    {p.name} <span className="ml-auto text-xs text-muted-foreground">{p.hands}h</span>
                  </DropdownMenuItem>
                ))}
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  );
}

function ResultBanner({ result, names }: { result: HandResult; names: Map<number, string> }) {
  const chips = useChips();
  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0 }}
      className="max-w-[80%] space-y-0.5 rounded-xl bg-black/50 px-4 py-2 text-center text-sm text-white shadow-lg backdrop-blur"
    >
      {result.pots.map((pot, i) => {
        const seats = Object.keys(pot.winners);
        const who = seats.map((s) => names.get(Number(s)) ?? `Seat ${s}`).join(" and ");
        const onBoard = pot.board !== null && pot.board !== undefined && (result.boards?.length ?? 1) > 1;
        const potsOnBoard = result.pots.filter((p) => p.board === pot.board);
        const k = potsOnBoard.indexOf(pot);
        const which = potsOnBoard.length > 1 ? (k === 0 ? "the main pot" : `side pot ${k}`) : "the pot";
        const label = onBoard ? `${which} on ${result.bomb_pot ? "board" : "run"} ${pot.board! + 1}` : result.pots.length > 1 ? (i === 0 ? "the main pot" : `side pot ${i}`) : "the pot";
        const names_ = onBoard ? result.hand_names_by_board?.[pot.board!] : result.hand_names;
        const hand = seats.length === 1 ? names_?.[seats[0]] : undefined;
        return (
          <div key={i}>
            <span className="font-semibold text-gold">{who}</span> {seats.length > 1 ? "split" : "wins"} {label} (
            {chips(pot.amount)}){hand && <span className="text-white/75"> with {hand}</span>}
          </div>
        );
      })}
    </motion.div>
  );
}

function ActionLog({ view, names }: { view: SeatView; names: Map<number, string> }) {
  const entries = view.action_log_this_hand.slice(-6);
  if (!entries.length) return null;
  return (
    <ol className="absolute bottom-0 left-0 hidden w-52 space-y-0.5 rounded-lg bg-black/30 p-2 text-xs text-white/80 lg:block" aria-label="this hand">
      <AnimatePresence initial={false}>
        {entries.map((a) => (
          <motion.li key={`${view.hand_id}-${view.action_log_this_hand.indexOf(a)}`} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }}>
            <span className="mr-1 text-[10px] uppercase text-white/45">{a.street}</span>
            {describeAction(a, names.get(a.seat) ?? "?")}
          </motion.li>
        ))}
      </AnimatePresence>
    </ol>
  );
}

function pct(v: number | null): string {
  return v === null ? "–" : String(Math.round(v));
}
