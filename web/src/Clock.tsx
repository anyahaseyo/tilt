import type { Clock } from "./types";
import { useCountdown } from "./useCountdown";

/** A ring around the acting player's avatar that drains as their time runs out. */
export function ClockRing({ clock, at, total }: { clock: Clock; at: number; total?: number }) {
  const left = useCountdown(clock, at);
  if (!left) return null;
  const full = total ?? Math.max(clock.action_left_s, 1);
  const fraction = left.inBank ? left.bank / Math.max(clock.bank_left_s, 1) : left.action / full;
  const color = left.inBank ? "var(--gold)" : fraction > 0.5 ? "var(--primary)" : fraction > 0.2 ? "oklch(0.8 0.16 80)" : "var(--destructive)";
  const r = 22;
  const c = 2 * Math.PI * r;
  return (
    <svg className="pointer-events-none absolute -inset-1.5 size-[calc(100%+0.75rem)] -rotate-90" viewBox="0 0 48 48" aria-hidden>
      <circle cx="24" cy="24" r={r} fill="none" stroke="oklch(1 0 0 / 12%)" strokeWidth="3" />
      <circle
        cx="24"
        cy="24"
        r={r}
        fill="none"
        stroke={color}
        strokeWidth="3"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - Math.max(0, Math.min(1, fraction)))}
      />
    </svg>
  );
}
