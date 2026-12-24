import { Bomb, Check, Pause, Play, X } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { PlayerBots } from "./PlayerBots";
import type { ProfilesApi } from "./profiles";
import { settingsErrors } from "./settings";
import { SettingsForm } from "./SettingsForm";
import type { RoomSettings } from "./types";
import type { RoomApi } from "./useRoom";

/** The host's side panel: game controls, seat requests and the room settings. */
export function HostPanel({
  api,
  profiles,
  open,
  onOpenChange,
}: {
  api: RoomApi;
  profiles: ProfilesApi;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const room = api.room;
  if (!room) return null;
  const taken = new Set([...room.seats.map((s) => s.seat), ...room.pending.map((r) => r.seat)]);
  const firstEmpty = Array.from({ length: room.settings.max_seats }, (_, i) => i).find((i) => !taken.has(i));
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>Host controls</SheetTitle>
          <SheetDescription>Changes to blinds and the game apply from the next hand.</SheetDescription>
        </SheetHeader>

        <div className="space-y-6 px-4">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className="capitalize">
              {room.status}
            </Badge>
            <div className="flex-1" />
            {room.status === "waiting" && (
              <Button onClick={api.start}>
                <Play /> Start game
              </Button>
            )}
            {room.status === "running" && (
              <Button variant="secondary" onClick={api.pause}>
                <Pause /> Pause after this hand
              </Button>
            )}
            {room.status === "paused" && (
              <Button onClick={api.resume}>
                <Play /> Resume
              </Button>
            )}
          </div>
          <Button variant="secondary" className="w-full" disabled={room.bomb_next} onClick={api.bombPot}>
            <Bomb /> {room.bomb_next ? "Bomb pot called for the next hand" : `Bomb pot next hand (${room.settings.bomb_pot_bb} BB each)`}
          </Button>

          {room.pending.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-medium">Waiting to sit</h3>
              {room.pending.map((r) => (
                <div key={r.player_id} className="flex items-center gap-2 rounded-lg border p-2 pl-3">
                  <div className="flex-1 text-sm">
                    <span className="font-medium">{r.name}</span>
                    <span className="text-muted-foreground">
                      {" "}
                      · seat {r.seat + 1} · {r.buy_in.toLocaleString()} chips
                    </span>
                  </div>
                  <Button size="icon-sm" variant="secondary" onClick={() => api.deny(r.player_id)} aria-label={`deny ${r.name}`}>
                    <X />
                  </Button>
                  <Button size="icon-sm" onClick={() => api.approve(r.player_id)} aria-label={`approve ${r.name}`}>
                    <Check />
                  </Button>
                </div>
              ))}
            </div>
          )}

          <Separator />
          {/* Keyed on the server's settings so an outside change resets the draft. */}
          <SettingsEditor key={JSON.stringify(room.settings)} api={api} current={room.settings} seatsTaken={room.seats.length} />
          <Separator />
          <PlayerBots api={profiles} open={open} onSeat={firstEmpty === undefined ? undefined : (id) => api.addBot(firstEmpty, `profile:${id}`)} />
        </div>
      </SheetContent>
    </Sheet>
  );
}

function SettingsEditor({ api, current, seatsTaken }: { api: RoomApi; current: RoomSettings; seatsTaken: number }) {
  const [draft, setDraft] = useState(current);
  const changed = (Object.keys(draft) as (keyof RoomSettings)[]).filter((k) => draft[k] !== current[k]);
  const invalid = Object.keys(settingsErrors(draft)).length > 0;
  return (
    <div className="space-y-4">
      <SettingsForm value={draft} onChange={setDraft} minSeats={Math.max(2, seatsTaken)} />
      <SheetFooter className="flex-row justify-end p-0">
        <Button variant="ghost" disabled={!changed.length} onClick={() => setDraft(current)}>
          Reset
        </Button>
        <Button
          disabled={!changed.length || invalid}
          onClick={() => api.updateSettings(Object.fromEntries(changed.map((k) => [k, draft[k]])))}
        >
          Save {changed.length > 0 && `(${changed.length})`}
        </Button>
      </SheetFooter>
    </div>
  );
}
