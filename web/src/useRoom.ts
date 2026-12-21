import { useCallback, useEffect, useRef, useState } from "react";
import type { ActionKind, HandResult, RoomInfo, SeatView, ServerMessage } from "./types";

export type Connection = "connecting" | "open" | "closed";

function socketUrl(roomId: string): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/api/rooms/${encodeURIComponent(roomId)}/ws`;
}

/** One WebSocket to a room: joins on open and keeps the latest state the server pushed. */
export function useRoom(roomId: string, name: string) {
  const [view, setView] = useState<SeatView | null>(null);
  const [room, setRoom] = useState<RoomInfo | null>(null);
  const [result, setResult] = useState<HandResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  const socket = useRef<WebSocket | null>(null);

  useEffect(() => {
    const ws = new WebSocket(socketUrl(roomId));
    socket.current = ws;
    ws.onopen = () => {
      setConnection("open");
      ws.send(JSON.stringify({ type: "join", name }));
    };
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data) as ServerMessage;
      switch (msg.type) {
        case "state":
          setView(msg);
          break;
        case "hand_result":
          setResult(msg);
          break;
        case "room":
          setRoom(msg);
          break;
        case "error":
          setError(msg.message);
          break;
      }
    };
    ws.onclose = () => setConnection("closed");
    return () => ws.close();
  }, [roomId, name]);

  useEffect(() => {
    if (!error) return;
    const timer = setTimeout(() => setError(null), 4000);
    return () => clearTimeout(timer);
  }, [error]);

  const send = useCallback((message: object) => {
    socket.current?.send(JSON.stringify(message));
  }, []);

  const act = useCallback(
    (kind: ActionKind, amount = 0) => send({ type: "action", kind, amount }),
    [send],
  );
  const rebuy = useCallback((amount: number) => send({ type: "rebuy", amount }), [send]);

  // Only show a result for the hand still on the table.
  const shownResult = result && view && result.hand_id === view.hand_id ? result : null;

  return { view, room, result: shownResult, error, connection, act, rebuy };
}
