import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { hostToken, reconnectToken, saveReconnectToken } from "@/lib/storage";
import type { ActionKind, CoachNotes, HandRecord, HandResult, Hint, Insights, Ledger, RoomInfo, RoomSettings, SeatView, ServerMessage, Welcome } from "./types";

export type Connection = "connecting" | "open" | "closed" | "ended";

function socketUrl(roomId: string): string {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  return `${scheme}://${location.host}/api/rooms/${encodeURIComponent(roomId)}/ws`;
}

// Errors that end this tab's session instead of being shown as a toast.
const FATAL: Record<string, string> = {
  replaced: "You opened this table in another tab.",
  no_room: "This room doesn't exist (or the server restarted).",
};

/**
 * One WebSocket to a room. Joins with the saved reconnect token (so a refresh gets the
 * same player and seat back), reconnects after drops, and keeps the latest pushed state.
 */
export function useRoom(roomId: string, name: string, coach = false, runTwice = true) {
  const [view, setView] = useState<SeatView | null>(null);
  const [viewAt, setViewAt] = useState(0);
  const [room, setRoom] = useState<RoomInfo | null>(null);
  const [result, setResult] = useState<HandResult | null>(null);
  const [me, setMe] = useState<Welcome | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  const [ended, setEnded] = useState<string | null>(null);
  const [insights, setInsights] = useState<Insights[]>([]);
  const [history, setHistory] = useState<HandRecord[]>([]);
  const [coaching, setCoaching] = useState<CoachNotes[]>([]);
  const [ledger, setLedger] = useState<Ledger | null>(null);
  const [hint, setHint] = useState<Hint | null>(null);
  // The server forgets coach mode with the connection's player only on restart, so say it on every join.
  const coachRef = useRef(coach);
  const runTwiceRef = useRef(runTwice);
  const socket = useRef<WebSocket | null>(null);
  const latestView = useRef<SeatView | null>(null);

  useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;

    const connect = () => {
      const ws = new WebSocket(socketUrl(roomId));
      socket.current = ws;
      ws.onopen = () => {
        attempt = 0;
        setConnection("open");
        ws.send(
          JSON.stringify({
            type: "join",
            name,
            reconnect_token: reconnectToken(roomId) ?? undefined,
            host_token: hostToken(roomId) ?? undefined,
          }),
        );
      };
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data) as ServerMessage;
        switch (msg.type) {
          case "welcome":
            saveReconnectToken(roomId, msg.reconnect_token);
            setMe(msg);
            if (coachRef.current) ws.send(JSON.stringify({ type: "coach", on: true }));
            if (!runTwiceRef.current) ws.send(JSON.stringify({ type: "run_twice", on: false }));
            break;
          case "ledger":
            setLedger(msg);
            break;
          case "hint":
            setHint(msg);
            break;
          case "coach":
            setCoaching((list) => [msg, ...list.filter((c) => c.hand_id !== msg.hand_id)].slice(0, 30));
            break;
          case "state":
            latestView.current = msg;
            setView(msg);
            setViewAt(performance.now());
            break;
          case "hand_result": {
            setResult(msg);
            const v = latestView.current;
            if (v && v.hand_id === msg.hand_id) {
              const record: HandRecord = {
                hand_id: msg.hand_id,
                board: msg.board,
                actions: v.action_log_this_hand,
                names: Object.fromEntries(v.players.map((p) => [p.seat, p.name])),
                result: msg,
              };
              setHistory((h) => [record, ...h.filter((r) => r.hand_id !== record.hand_id)].slice(0, 50));
            }
            break;
          }
          case "insights":
            setInsights((list) => [msg, ...list.filter((i) => i.hand_id !== msg.hand_id)].slice(0, 50));
            break;
          case "room":
            setRoom(msg);
            break;
          case "error":
            if (msg.code === "kicked") {
              toast.warning(msg.message);
            } else if (msg.code in FATAL) {
              stopped = true;
              setEnded(FATAL[msg.code]);
              setConnection("ended");
              ws.close();
            } else {
              toast.error(msg.message);
            }
            break;
        }
      };
      ws.onclose = () => {
        if (stopped) return;
        setConnection("closed");
        attempt += 1;
        retry = setTimeout(connect, Math.min(8000, 500 * 2 ** attempt));
      };
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      socket.current?.close();
    };
  }, [roomId, name]);

  const send = useCallback((message: object) => {
    const ws = socket.current;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(message));
    else toast.error("Not connected. Reconnecting…");
  }, []);

  useEffect(() => {
    coachRef.current = coach;
    const ws = socket.current;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "coach", on: coach }));
  }, [coach]);

  useEffect(() => {
    runTwiceRef.current = runTwice;
    const ws = socket.current;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "run_twice", on: runTwice }));
  }, [runTwice]);

  const commands = {
    act: (kind: ActionKind, amount = 0) => send({ type: "action", kind, amount }),
    sit: (seat: number, buy_in?: number) => send({ type: "sit", seat, buy_in }),
    stand: () => send({ type: "stand" }),
    rebuy: (amount: number) => send({ type: "rebuy", amount }),
    start: () => send({ type: "start" }),
    pause: () => send({ type: "pause" }),
    resume: () => send({ type: "resume" }),
    updateSettings: (settings: Partial<RoomSettings>) => send({ type: "update_settings", settings }),
    addBot: (seat: number, profile_id: string) => send({ type: "add_bot", seat, profile_id }),
    kick: (seat: number) => send({ type: "kick", seat }),
    setStack: (seat: number, amount: number) => send({ type: "set_stack", seat, amount }),
    approve: (player_id: string) => send({ type: "approve", player_id }),
    deny: (player_id: string) => send({ type: "deny", player_id }),
    show: (cards: string[]) => send({ type: "show", cards }),
    bombPot: () => send({ type: "bomb_pot" }),
    requestHint: () => send({ type: "hint" }),
  };

  // Only show a result for the hand still on the table.
  const shownResult = result && view && result.hand_id === view.hand_id ? result : null;
  const isHost = me !== null && room !== null && room.host_id === me.player_id;

  return { view, viewAt, room, result: shownResult, me, isHost, connection, ended, insights, history, coaching, ledger, hint, ...commands };
}

export type RoomApi = ReturnType<typeof useRoom>;
