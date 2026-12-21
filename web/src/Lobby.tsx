import { useEffect, useState } from "react";

type Health = "checking" | "ok" | "offline";

interface Props {
  onStart: (roomId: string, name: string) => void;
}

export function Lobby({ onStart }: Props) {
  const [server, setServer] = useState<Health>("checking");
  const [name, setName] = useState(() => localStorage.getItem("tilt.name") ?? "");
  const [bots, setBots] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => setServer(res.ok ? "ok" : "offline"))
      .catch(() => setServer("offline"));
  }, []);

  async function start(event: React.FormEvent) {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/rooms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bots }),
      });
      if (!res.ok) throw new Error(`server said ${res.status}`);
      const { room_id } = (await res.json()) as { room_id: string };
      localStorage.setItem("tilt.name", trimmed);
      onStart(room_id, trimmed);
    } catch (e) {
      setError(`Couldn't create a table: ${(e as Error).message}`);
      setBusy(false);
    }
  }

  return (
    <main className="lobby">
      <h1>Tilt</h1>
      <p className="tagline">Poker against bots with feelings.</p>
      <form className="lobby-form" onSubmit={start}>
        <label>
          Your name
          <input value={name} maxLength={20} onChange={(e) => setName(e.target.value)} autoFocus required />
        </label>
        <label>
          Bots
          <select value={bots} onChange={(e) => setBots(Number(e.target.value))}>
            {[1, 2, 3, 4, 5].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <button className="btn btn-raise" disabled={busy || server !== "ok" || !name.trim()}>
          Sit down
        </button>
      </form>
      {error && <p className="status status-offline">{error}</p>}
      <p className={`status status-${server}`}>Server: {server}</p>
    </main>
  );
}
