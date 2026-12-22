import { useEffect, useState } from "react";
import type { Clock } from "./types";

/** Seconds left on the action clock, then on the time bank, counted down locally. */
export function useCountdown(clock: Clock | null, at: number) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!clock) return;
    const timer = setInterval(() => setNow(performance.now()), 100);
    return () => clearInterval(timer);
  }, [clock]);
  if (!clock) return null;
  const elapsed = Math.max(0, (now - at) / 1000);
  const action = Math.max(0, clock.action_left_s - elapsed);
  const bank =
    action > 0 ? clock.bank_left_s : Math.max(0, clock.bank_left_s - (elapsed - clock.action_left_s));
  return { action, bank, inBank: action === 0 && clock.bank_left_s > 0 };
}
