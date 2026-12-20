import { useEffect, useState } from "react";

type Health = "checking" | "ok" | "offline";

export default function App() {
  const [server, setServer] = useState<Health>("checking");

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? setServer("ok") : setServer("offline")))
      .catch(() => setServer("offline"));
  }, []);

  return (
    <main className="lobby">
      <h1>Tilt</h1>
      <p className="tagline">Poker against bots with feelings.</p>
      <p className={`status status-${server}`}>Server: {server}</p>
    </main>
  );
}
