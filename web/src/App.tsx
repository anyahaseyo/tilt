import { Armchair, Brain, Eye, Link2, LogOut, Settings2 } from "lucide-react";
import { AnimatePresence } from "motion/react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Toaster } from "@/components/ui/sonner";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { savedName } from "@/lib/storage";
import { cn } from "@/lib/utils";
import { ActionBar, MyHand } from "./ActionBar";
import { RunTwicePrompt } from "./RunTwicePrompt";
import { AmountDialog, type AmountRequest } from "./AmountDialog";
import { DisplayContext, type DisplayPrefs, loadPrefs, savePrefs } from "./display";
import { HostPanel } from "./HostPanel";
import { InsightsPanel } from "./InsightsPanel";
import { JoinScreen, Lobby } from "./Lobby";
import { PreActions } from "./PreActions";
import { type PreChoice, usePreAction, useTurnAlerts } from "./turn";
import { useProfiles } from "./profiles";
import { Table } from "./Table";
import { buyInRange, type SeatView } from "./types";
import { useRoom } from "./useRoom";

function roomFromUrl(): string | null {
  return new URLSearchParams(location.search).get("room");
}

export default function App() {
  const [roomId, setRoomId] = useState(roomFromUrl);
  // A shared link asks for a name first; the creator already gave one.
  const [name, setName] = useState<string | null>(() => (roomFromUrl() && savedName() ? savedName() : null));

  const enter = (id: string, who: string) => {
    history.pushState(null, "", `?room=${encodeURIComponent(id)}`);
    setRoomId(id);
    setName(who);
  };
  const leave = () => {
    history.pushState(null, "", location.pathname);
    setRoomId(null);
    setName(null);
  };

  return (
    <TooltipProvider>
      {!roomId ? (
        <Lobby onCreated={enter} />
      ) : !name ? (
        <JoinScreen roomId={roomId} onJoin={setName} />
      ) : (
        <Game key={roomId} roomId={roomId} name={name} onLeave={leave} />
      )}
      <Toaster position="top-center" richColors />
    </TooltipProvider>
  );
}

function Game({ roomId, name, onLeave }: { roomId: string; name: string; onLeave: () => void }) {
  const [prefs, setPrefs] = useState(loadPrefs);
  const api = useRoom(roomId, name, prefs.coach);
  const { view, room, result, connection } = api;
  const [hostOpen, setHostOpen] = useState(false);
  const [insightsOpen, setInsightsOpen] = useState(false);
  const [insightsTab, setInsightsTab] = useState("thinking");
  const [amount, setAmount] = useState<AmountRequest | null>(null);
  const profiles = useProfiles(roomId);
  const [preChoice, setPreChoice] = useState<PreChoice | null>(null);
  usePreAction(api.view, preChoice, api.act);
  useTurnAlerts(api.view, api.viewAt, prefs.sounds);
  const latestCoach = api.coaching[0];
  useEffect(() => {
    if (!latestCoach) return;
    const differ = latestCoach.decisions.filter((d) => !d.agrees).length;
    if (!differ) return;
    toast(`Coach: ${differ} decision${differ > 1 ? "s" : ""} worth a look in hand #${latestCoach.hand_id}`, {
      action: {
        label: "Review",
        onClick: () => {
          setInsightsTab("coach");
          setInsightsOpen(true);
        },
      },
    });
  }, [latestCoach]);
  // Side games: say who paid whom, once per hand and payment.
  const payNote = view?.side_payments?.length ? `${view.hand_id}|${describePayments(view)}` : null;
  useEffect(() => {
    if (payNote) toast(payNote.slice(payNote.indexOf("|") + 1), { duration: 6000 });
  }, [payNote]);
  const setPref = (key: keyof DisplayPrefs, on: boolean) => {
    const next = { ...prefs, [key]: on };
    setPrefs(next);
    savePrefs(next);
  };

  if (api.ended) {
    return (
      <main className="grid min-h-full place-items-center p-4 text-center">
        <div className="space-y-4">
          <p className="text-lg">{api.ended}</p>
          <Button onClick={onLeave}>Back to the lobby</Button>
        </div>
      </main>
    );
  }

  const myTurn = view !== null && view.to_act !== null && view.to_act === view.my_seat;
  const seated = view?.my_seat !== null && view?.my_seat !== undefined;
  const inHand = view !== null && view.street !== "complete" && view.street !== "waiting" && view.players.some((p) => p.seat === view.my_seat && p.status === "active");
  const between = view !== null && (view.street === "complete" || view.street === "waiting" || !view.players.find((p) => p.seat === view.my_seat && p.status !== "out"));
  const [lo, hi] = room ? buyInRange(room.settings) : [0, 0];
  const canTopUp = seated && between && room?.settings.allow_rebuy && view!.my_stack < hi;

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      toast.success("Link copied. Send it to your friends.");
    } catch {
      toast.message(location.href);
    }
  };

  const sit = (seat: number) => {
    if (!room) return;
    setAmount({
      title: `Sit in seat ${seat + 1}`,
      description:
        room.settings.seat_approval && !api.isHost
          ? "The host will be asked to let you in."
          : view?.left_with
            ? `You stood up with ${view.left_with.toLocaleString()}. Sit back with that, or bring a fresh buy-in.`
            : "How many chips do you bring?",
      min: lo,
      max: hi,
      initial: room.settings.starting_stack,
      confirm: room.settings.seat_approval && !api.isHost ? "Ask to sit" : "Sit down",
      onConfirm: (buyIn) => api.sit(seat, buyIn),
      // Back after standing up: keep the chips you had, or pick a fresh buy-in above.
      alternative: view?.left_with
        ? { label: `Sit back with ${view.left_with.toLocaleString()}`, amount: view.left_with }
        : undefined,
    });
  };

  return (
    <DisplayContext.Provider value={{ prefs, bigBlind: view?.big_blind ?? room?.settings.big_blind ?? 0 }}>
      <main className="mx-auto flex min-h-full max-w-6xl flex-col gap-2 p-2 sm:p-4">
        <header className="flex flex-wrap items-center gap-2">
          <span className="mr-1 text-xl font-black tracking-tight">
            T<span className="inline-block -rotate-12 text-gold">i</span>lt
          </span>
          {view && (
            <Badge variant="secondary" className="tabular-nums">
              {view.variant} · {view.small_blind}/{view.big_blind}
            </Badge>
          )}
          {view && view.hand_id > 0 && <span className="text-xs text-muted-foreground">Hand #{view.hand_id}</span>}
          {room?.status === "paused" && <Badge variant="outline">Paused</Badge>}
          {room?.bomb_next && <Badge className="bg-orange-500 text-white">Bomb pot next hand</Badge>}
          <span
            className={cn("size-2 rounded-full", connection === "open" ? "bg-primary" : "animate-pulse bg-destructive")}
            title={connection}
          />
          <div className="flex-1" />
          <Tooltip>
            <TooltipTrigger asChild>
              <Button size="sm" variant="secondary" onClick={() => setInsightsOpen(true)} aria-label="Behind the scenes">
                <Brain /> <span className="hidden sm:inline">Behind the scenes</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Bot reasoning, stats and the hand log</TooltipContent>
          </Tooltip>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button size="sm" variant="secondary" aria-label="Display">
                <Eye /> <span className="hidden sm:inline">Display</span>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuLabel>Just for you</DropdownMenuLabel>
              <DropdownMenuCheckboxItem checked={prefs.fourColor} onCheckedChange={(on) => setPref("fourColor", on === true)}>
                Four-colour deck
              </DropdownMenuCheckboxItem>
              <DropdownMenuCheckboxItem checked={prefs.bigBlinds} onCheckedChange={(on) => setPref("bigBlinds", on === true)}>
                Amounts in big blinds
              </DropdownMenuCheckboxItem>
              <DropdownMenuCheckboxItem checked={prefs.hud} onCheckedChange={(on) => setPref("hud", on === true)}>
                Player stats (HUD)
              </DropdownMenuCheckboxItem>
              <DropdownMenuCheckboxItem checked={prefs.sounds} onCheckedChange={(on) => setPref("sounds", on === true)}>
                Turn sounds
              </DropdownMenuCheckboxItem>
              <DropdownMenuCheckboxItem checked={prefs.coach} onCheckedChange={(on) => setPref("coach", on === true)}>
                Coach notes after each hand
              </DropdownMenuCheckboxItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button size="sm" variant="secondary" onClick={copyLink} aria-label="Invite">
                <Link2 /> <span className="hidden sm:inline">Invite</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent>Copy the room link</TooltipContent>
          </Tooltip>
          {api.isHost && (
            <Button size="sm" variant="secondary" onClick={() => setHostOpen(true)} className="relative" aria-label="Host">
              <Settings2 /> <span className="hidden sm:inline">Host</span>
              {room && room.pending.length > 0 && (
                <span className="absolute -right-1 -top-1 grid size-4 place-items-center rounded-full bg-gold text-[10px] font-bold text-zinc-900">
                  {room.pending.length}
                </span>
              )}
            </Button>
          )}
          {seated && (
            <Button size="sm" variant="ghost" onClick={api.stand} aria-label="Stand up">
              <Armchair /> <span className="hidden sm:inline">Stand up</span>
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={onLeave} aria-label="leave the room">
            <LogOut />
          </Button>
        </header>

        {connection === "closed" && (
          <p className="text-center text-sm text-destructive">Connection lost. Reconnecting…</p>
        )}

        <div className="flex flex-1 items-center">
          {view && room ? (
            <Table
              view={view}
              viewAt={api.viewAt}
              room={room}
              result={result}
              isHost={api.isHost}
              onSit={sit}
              onAddBot={api.addBot}
              stats={api.insights[0]?.stats}
              profiles={profiles.profiles}
              onKick={api.kick}
              onStart={api.start}
              onSetStack={(seat, who, stack) =>
                setAmount({
                  title: `Set ${who}'s stack`,
                  description: "Takes effect between hands.",
                  min: 0,
                  max: 1_000_000_000,
                  initial: stack,
                  confirm: "Set stack",
                  onConfirm: (n) => api.setStack(seat, n),
                })
              }
            />
          ) : (
            <p className="w-full text-center text-muted-foreground">Finding your table…</p>
          )}
        </div>

        <footer className="sticky bottom-0 flex flex-col items-center gap-3 pb-2">
          {view && (
            <MyHand
              view={view}
              onShow={api.show}
              sevenDeuce={room?.settings.seven_deuce ?? false}
              won={view.my_seat !== null && (result?.won[String(view.my_seat)] ?? 0) > 0}
            />
          )}
          <div className="flex w-full max-w-3xl flex-col items-center gap-2">
            {view?.run_twice_vote && <RunTwicePrompt view={view} viewAt={api.viewAt} onVote={api.voteRunTwice} />}
            <AnimatePresence>
              {!myTurn && inHand && view && !view.run_twice_vote && (
                <PreActions key="pre" view={view} choice={preChoice} onChoose={setPreChoice} />
              )}
              {myTurn && view && (
                <ActionBar
                  key={`${view.hand_id}-${view.street}-${view.action_log_this_hand.length}`}
                  view={view}
                  viewAt={api.viewAt}
                  onAct={api.act}
                  hint={api.hint}
                  onHint={view.hints ? api.requestHint : undefined}
                />
              )}
            </AnimatePresence>
            {canTopUp && view && (
              <Button
                variant={view.my_stack === 0 ? "default" : "secondary"}
                onClick={() =>
                  setAmount({
                    title: view.my_stack === 0 ? "Rebuy" : "Top up",
                    description: `You have ${view.my_stack.toLocaleString()}. You can hold up to ${hi.toLocaleString()}.`,
                    min: 1,
                    max: hi - view.my_stack,
                    initial: Math.max(1, Math.min(hi, room!.settings.starting_stack) - view.my_stack),
                    confirm: "Add chips",
                    onConfirm: api.rebuy,
                  })
                }
              >
                {view.my_stack === 0 ? "Rebuy" : "Top up"}
              </Button>
            )}
            {!seated && view && <p className="text-sm text-muted-foreground">You're watching. Pick an open seat to play.</p>}
          </div>
        </footer>

        <HostPanel api={api} profiles={profiles} open={hostOpen} onOpenChange={setHostOpen} />
        <InsightsPanel
          open={insightsOpen}
          onOpenChange={setInsightsOpen}
          insights={api.insights}
          history={api.history}
          thinkingOn={room?.settings.show_bot_thinking ?? false}
          coaching={api.coaching}
          coachOn={prefs.coach}
          ledger={api.ledger}
          roomId={roomId}
          tab={insightsTab}
          onTabChange={setInsightsTab}
        />
        <AmountDialog request={amount} onClose={() => setAmount(null)} />
      </main>
    </DisplayContext.Provider>
  );
}

/** "Ben collects the 7-2 bounty: 80 from 2 players" and the like. */
function describePayments(view: SeatView): string {
  const name = (seat: number) => view.players.find((p) => p.seat === seat)?.name ?? `Seat ${seat + 1}`;
  const lines: string[] = [];
  const seven = view.side_payments.filter((p) => p.game === "seven_deuce");
  for (const payee of new Set(seven.map((p) => p.payee))) {
    const mine = seven.filter((p) => p.payee === payee);
    const total = mine.reduce((t, p) => t + p.amount, 0);
    lines.push(`${name(payee)} collects the 7-2 bounty: ${total.toLocaleString()} from ${mine.length} player${mine.length > 1 ? "s" : ""}`);
  }
  const truck = view.side_payments.filter((p) => p.game === "firetruck");
  for (const payee of new Set(truck.map((p) => p.payee))) {
    const total = truck.filter((p) => p.payee === payee).reduce((t, p) => t + p.amount, 0);
    lines.push(`Firetruck! ${name(payee)} won three in a row and collects ${total.toLocaleString()}`);
  }
  const nit = view.side_payments.filter((p) => p.game === "nit");
  if (nit.length) {
    const who = nit.map((p) => name(p.payee)).join(", ");
    lines.push(`${name(nit[0].payer)} was the last nit and pays ${nit[0].amount.toLocaleString()} to ${who}`);
  }
  return lines.join(". ");
}
