import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { useChips, useDisplay } from "./display";

export interface AmountRequest {
  title: string;
  description?: string;
  min: number;
  max: number;
  initial: number;
  confirm: string;
  onConfirm: (amount: number) => void;
  /** A second choice that confirms a set amount (e.g. sitting back down with what you had). */
  alternative?: { label: string; amount: number };
}

/** Pick a chip amount: buying in, topping up, or the host setting a stack. */
export function AmountDialog({ request, onClose }: { request: AmountRequest | null; onClose: () => void }) {
  return (
    <Dialog open={request !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-sm">
        {/* Keyed so each request starts from its own initial amount. */}
        {request && <AmountBody key={`${request.title}-${request.initial}`} request={request} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

function AmountBody({ request: r, onClose }: { request: AmountRequest; onClose: () => void }) {
  const chips = useChips();
  const display = useDisplay();
  const [amount, setAmount] = useState(r.initial);
  const valid = Number.isInteger(amount) && amount >= r.min && amount <= r.max;
  const fixed = r.min === r.max;
  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (!valid) return;
        r.onConfirm(amount);
        onClose();
      }}
    >
      <DialogHeader>
        <DialogTitle>{r.title}</DialogTitle>
        {r.description && <DialogDescription>{r.description}</DialogDescription>}
      </DialogHeader>
      {fixed ? (
        <p className="text-center text-3xl font-bold tabular-nums text-gold">{chips(r.min)}</p>
      ) : (
        <div className="space-y-4">
          <Input
            type="number"
            className="text-center text-2xl font-bold tabular-nums"
            min={r.min}
            max={r.max}
            value={amount}
            onChange={(e) => setAmount(Math.floor(Number(e.target.value)))}
            aria-label="amount"
            autoFocus
          />
          <Slider min={r.min} max={r.max} step={1} value={[amount]} onValueChange={([v]) => setAmount(v)} aria-label="amount slider" />
          <div className="flex justify-between text-xs tabular-nums text-muted-foreground">
            <span>{chips(r.min)}</span>
            {display.bigBlinds && <span className="text-foreground">{chips(amount)}</span>}
            <span>{chips(r.max)}</span>
          </div>
        </div>
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        {r.alternative && (
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              r.onConfirm(r.alternative!.amount);
              onClose();
            }}
          >
            {r.alternative.label}
          </Button>
        )}
        <Button type="submit" disabled={!valid}>
          {r.confirm}
        </Button>
      </DialogFooter>
    </form>
  );
}
