import { useState } from "react";
import { ActionBar } from "./ActionBar";
import { Lobby } from "./Lobby";
import { Table } from "./Table";
import { useRoom } from "./useRoom";

export default function App() {
  const [seat, setSeat] = useState<{ roomId: string; name: string } | null>(null);
  if (!seat) return <Lobby onStart={(roomId, name) => setSeat({ roomId, name })} />;
  return <Game roomId={seat.roomId} name={seat.name} onLeave={() => setSeat(null)} />;
}

function Game({ roomId, name, onLeave }: { roomId: string; name: string; onLeave: () => void }) {
  const { view, room, result, error, connection, act, rebuy } = useRoom(roomId, name);
  const myTurn = view !== null && view.to_act !== null && view.to_act === view.my_seat;
  const between = view !== null && (view.street === "complete" || view.street === "waiting");
  const stack = room?.settings.starting_stack ?? 0;
  const canRebuy = between && room?.settings.allow_rebuy && view.my_stack < stack / 2;

  return (
    <main className="game">
      <header className="game-header">
        <span className="brand">Tilt</span>
        {view && (
          <span className="blinds">
            Blinds {view.small_blind}/{view.big_blind} · Hand #{view.hand_id}
          </span>
        )}
        <span className={`status status-${connection === "open" ? "ok" : "offline"}`}>{connection}</span>
        <button className="btn btn-small" onClick={onLeave}>
          Leave
        </button>
      </header>

      {connection === "closed" && !view && <p className="notice">Couldn't connect to the table.</p>}
      {view ? <Table view={view} result={result} /> : connection !== "closed" && <p className="notice">Sitting down…</p>}

      <footer className="game-footer">
        {myTurn && view && (
          <ActionBar key={`${view.hand_id}-${view.street}-${view.action_log_this_hand.length}`} view={view} onAct={act} />
        )}
        {!myTurn && view && view.my_stack === 0 && between && (
          <p className="notice">You're out of chips.</p>
        )}
        {canRebuy && view && (
          <button className="btn btn-raise" onClick={() => rebuy(stack - view.my_stack)}>
            {view.my_stack === 0 ? "Rebuy" : "Top up"} to {stack}
          </button>
        )}
        {connection === "closed" && view && <p className="notice">Disconnected. Leave and sit down again.</p>}
      </footer>
      {error && <div className="toast" role="alert">{error}</div>}
    </main>
  );
}
