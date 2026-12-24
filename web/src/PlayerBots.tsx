import { Armchair, Trash2, UserRoundPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ImportLog } from "./ImportLog";
import { MIN_HANDS, type ProfilesApi } from "./profiles";

/** Host panel section: turn anyone with enough recorded hands into a bot that plays like them. */
export function PlayerBots({
  api,
  open,
  onSeat,
}: {
  api: ProfilesApi;
  open: boolean;
  /** Put a saved bot in the first empty seat (absent when the table is full). */
  onSeat?: (profileId: number) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const { refresh } = api;
  useEffect(() => {
    if (open) void refresh(); // hand counts grow while the game runs
  }, [open, refresh]);

  const build = async (name: string) => {
    setBusy(name);
    try {
      const p = await api.build(name);
      toast.success(`Made "${p.name}"`, { description: "Add it from any empty seat's Bot menu." });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not build the bot");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-3">
      <div>
        <h3 className="text-sm font-medium">Bots from real players</h3>
        <p className="text-xs text-muted-foreground">
          Every hand played here is saved. A bot built from a player copies their measured style (how many hands they
          play, raise and bet). Under 300 hands it leans toward the nearest standard style, since small samples are
          noisy. Needs at least {MIN_HANDS} hands. Import your PokerNow games to add your friends' hands.
        </p>
      </div>
      <ImportLog api={api} />
      {api.players.length === 0 && <p className="text-sm text-muted-foreground">No hands recorded yet.</p>}
      <div className="space-y-1">
        {api.players.slice(0, 12).map((p) => (
          <div key={p.name} className="flex items-center gap-2 rounded-md border px-3 py-1.5 text-sm">
            <span className="flex-1 truncate font-medium">{p.name}</span>
            <span className="text-xs tabular-nums text-muted-foreground">{p.hands} hands</span>
            <Button
              size="sm"
              variant="secondary"
              disabled={p.hands < MIN_HANDS || busy !== null}
              onClick={() => build(p.name)}
              aria-label={`make a bot like ${p.name}`}
            >
              <UserRoundPlus /> {busy === p.name ? "Building…" : "Make bot"}
            </Button>
          </div>
        ))}
      </div>
      {api.profiles.length > 0 && (
        <div className="space-y-1">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Saved bots</h4>
          {api.profiles.map((p) => (
            <div key={p.id} className="flex items-center gap-2 rounded-md bg-secondary/50 px-3 py-1.5 text-sm">
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium">{p.name}</div>
                <div className="text-xs tabular-nums text-muted-foreground">
                  VPIP {Math.round(p.style.vpip_pct)} · PFR {Math.round(p.style.pfr_pct)} · AF {p.style.aggression} · from{" "}
                  {p.hands} hands{p.style.closest_archetype ? ` · ${p.style.closest_archetype.replace("_", " ")}-like` : ""}
                </div>
              </div>
              {onSeat && (
                <Button size="sm" variant="secondary" onClick={() => {
                    onSeat(p.id);
                    toast.success(`Seated a bot like ${p.based_on}`);
                  }}
                  aria-label={`seat ${p.name}`}>
                  <Armchair /> Seat
                </Button>
              )}
              <Button size="icon-sm" variant="ghost" onClick={() => void api.remove(p.id)} aria-label={`delete ${p.name}`}>
                <Trash2 />
              </Button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
