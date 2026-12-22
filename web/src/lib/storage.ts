// Per-room secrets kept in this browser. The reconnect token gets a refreshed tab back
// into the same seat; the host token (from creating the room) grants the host controls.

const get = (key: string): string | null => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};

const set = (key: string, value: string): void => {
  try {
    localStorage.setItem(key, value);
  } catch {
    // private mode: the session just won't survive a refresh
  }
};

export const reconnectToken = (roomId: string) => get(`tilt.token.${roomId}`);
export const saveReconnectToken = (roomId: string, token: string) => set(`tilt.token.${roomId}`, token);
export const hostToken = (roomId: string) => get(`tilt.host.${roomId}`);
export const saveHostToken = (roomId: string, token: string) => set(`tilt.host.${roomId}`, token);
export const savedName = () => get("tilt.name") ?? "";
export const saveName = (name: string) => set("tilt.name", name);
