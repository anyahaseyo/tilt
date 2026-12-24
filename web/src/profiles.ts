import { useCallback, useEffect, useState } from "react";
import { hostToken } from "@/lib/storage";

// Bots built from real players' hands (spec §7.4). The server keeps every finished hand.

export interface KnownPlayer {
  name: string;
  hands: number;
  sources: string[];
}

export interface SavedProfile {
  id: number;
  name: string;
  based_on: string;
  source: string;
  hands: number;
  style: { vpip_pct: number; pfr_pct: number; aggression: number; closest_archetype?: string; trust?: number };
}

/** What a PokerNow log holds (a preview), or what an import saved. */
export interface ImportSummary {
  hands: number;
  saved: number;
  already_had: number;
  players: { name: string; hands: number }[];
  skipped_hands: number;
  unknown_lines: number;
  problems: string[];
}

/** A player needs this many stored hands before a bot can be built from them (server: MIN_HANDS). */
export const MIN_HANDS = 20;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.detail?.message ?? `request failed (${res.status})`);
  return body as T;
}

/** `roomId`: the table whose host token proves the right to import logs. */
export function useProfiles(roomId: string) {
  const [players, setPlayers] = useState<KnownPlayer[]>([]);
  const [profiles, setProfiles] = useState<SavedProfile[]>([]);

  const refresh = useCallback(
    () =>
      Promise.all([call<KnownPlayer[]>("/players"), call<SavedProfile[]>("/profiles")]).then(
        ([p, s]) => {
          setPlayers(p);
          setProfiles(s);
        },
        () => {}, // the table still works without profiles
      ),
    [],
  );

  useEffect(() => {
    Promise.all([call<KnownPlayer[]>("/players"), call<SavedProfile[]>("/profiles")]).then(
      ([p, s]) => {
        setPlayers(p);
        setProfiles(s);
      },
      () => {},
    );
  }, []);

  return {
    players,
    profiles,
    refresh,
    build: async (player: string) => {
      const made = await call<SavedProfile>("/profiles", { method: "POST", body: JSON.stringify({ player }) });
      await refresh();
      return made;
    },
    importPokerNow: async (csv: string, names: Record<string, string>, dryRun: boolean) => {
      const summary = await call<ImportSummary>("/imports/pokernow", {
        method: "POST",
        body: JSON.stringify({ csv, names, dry_run: dryRun, room_id: roomId, host_token: hostToken(roomId) ?? "" }),
      });
      if (!dryRun) await refresh();
      return summary;
    },
    remove: async (id: number) => {
      await call(`/profiles/${id}`, { method: "DELETE" });
      await refresh();
    },
  };
}

export type ProfilesApi = ReturnType<typeof useProfiles>;
