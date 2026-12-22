import { useCallback, useEffect, useState } from "react";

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

/** A player needs this many stored hands before a bot can be built from them (server: MIN_HANDS). */
export const MIN_HANDS = 20;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.detail?.message ?? `request failed (${res.status})`);
  return body as T;
}

export function useProfiles() {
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
    remove: async (id: number) => {
      await call(`/profiles/${id}`, { method: "DELETE" });
      await refresh();
    },
  };
}

export type ProfilesApi = ReturnType<typeof useProfiles>;
