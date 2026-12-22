import { Bot, Loader2, Users } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { saveHostToken, saveName, savedName } from "@/lib/storage";
import { DEFAULT_SETTINGS, settingsErrors } from "./settings";
import { SettingsForm } from "./SettingsForm";

function Brand() {
  return (
    <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} className="mb-6 text-center">
      <h1 className="text-5xl font-black tracking-tight">
        T<span className="inline-block -rotate-12 text-gold">i</span>lt
      </h1>
      <p className="mt-2 text-muted-foreground">Poker with friends, and bots that play like people.</p>
    </motion.div>
  );
}

/** Create a room: your name, how many bots, and the table settings. */
export function Lobby({ onCreated }: { onCreated: (roomId: string, name: string) => void }) {
  const [name, setName] = useState(savedName);
  const [bots, setBots] = useState(2);
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const invalid = Object.keys(settingsErrors(settings)).length > 0;
  const maxBots = settings.max_seats - 1;

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/rooms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bots: Math.min(bots, maxBots), settings }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body?.detail?.message ?? "Couldn't create the room.");
      saveHostToken(body.room_id, body.host_token);
      saveName(name.trim());
      onCreated(body.room_id, name.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't reach the server.");
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-full max-w-2xl flex-col justify-center p-4 py-10">
      <Brand />
      <motion.form
        onSubmit={create}
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.05 }}
      >
        <Card>
          <CardHeader>
            <CardTitle>New table</CardTitle>
            <CardDescription>You'll get a link to share. Bots fill the seats you ask for.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="grid gap-5 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="name">Your name</Label>
                <Input id="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={20} autoFocus />
              </div>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <Label className="flex items-center gap-1.5">
                    <Bot className="size-4" /> Bots
                  </Label>
                  <span className="text-sm tabular-nums text-muted-foreground">{Math.min(bots, maxBots)}</span>
                </div>
                <Slider min={0} max={maxBots} step={1} value={[Math.min(bots, maxBots)]} onValueChange={([v]) => setBots(v)} aria-label="bots" />
              </div>
            </div>
            <SettingsForm value={settings} onChange={setSettings} />
            {error && <p className="text-sm text-destructive">{error}</p>}
          </CardContent>
          <CardFooter>
            <Button type="submit" size="lg" className="w-full" disabled={!name.trim() || invalid || busy}>
              {busy && <Loader2 className="animate-spin" />} Create table
            </Button>
          </CardFooter>
        </Card>
      </motion.form>
    </main>
  );
}

interface RoomPreview {
  status: string;
  seats_taken: number;
  max_seats: number;
}

/** Someone opened a shared link: ask their name, then join (spectating until they sit). */
export function JoinScreen({ roomId, onJoin }: { roomId: string; onJoin: (name: string) => void }) {
  const [name, setName] = useState(savedName);
  const [preview, setPreview] = useState<RoomPreview | null | "missing">(null);

  useEffect(() => {
    fetch(`/api/rooms/${encodeURIComponent(roomId)}`)
      .then((res) => (res.ok ? res.json() : "missing"))
      .then(setPreview)
      .catch(() => setPreview("missing"));
  }, [roomId]);

  if (preview === "missing") {
    return (
      <main className="mx-auto flex min-h-full max-w-md flex-col justify-center p-4">
        <Brand />
        <Card>
          <CardHeader>
            <CardTitle>Room not found</CardTitle>
            <CardDescription>The link may be old, or the server restarted.</CardDescription>
          </CardHeader>
          <CardFooter>
            <Button className="w-full" onClick={() => (location.href = location.pathname)}>
              Start a new table
            </Button>
          </CardFooter>
        </Card>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-full max-w-md flex-col justify-center p-4">
      <Brand />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveName(name.trim());
          onJoin(name.trim());
        }}
      >
        <Card>
          <CardHeader>
            <CardTitle>Join the table</CardTitle>
            <CardDescription className="flex items-center gap-1.5">
              <Users className="size-4" />
              {preview ? `${preview.seats_taken} of ${preview.max_seats} seats taken` : "Loading…"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Label htmlFor="join-name">Your name</Label>
            <Input id="join-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={20} autoFocus />
          </CardContent>
          <CardFooter>
            <Button type="submit" size="lg" className="w-full" disabled={!name.trim()}>
              Take me to the table
            </Button>
          </CardFooter>
        </Card>
      </form>
    </main>
  );
}
