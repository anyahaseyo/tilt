import { FileUp, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { ImportSummary, ProfilesApi } from "./profiles";

/**
 * Import a PokerNow log: pick the CSV, see who's in it (rename or merge spellings), then save.
 * The hands then count toward each player's stats, so you can build bots that play like them.
 */
export function ImportLog({ api }: { api: ProfilesApi }) {
  const [open, setOpen] = useState(false);
  const [csv, setCsv] = useState<string | null>(null);
  const [file, setFile] = useState("");
  const [preview, setPreview] = useState<ImportSummary | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setCsv(null);
    setFile("");
    setPreview(null);
    setNames({});
  };

  const pick = async (f: File | undefined) => {
    if (!f) return;
    setBusy(true);
    try {
      const text = await f.text();
      const summary = await api.importPokerNow(text, {}, true);
      setCsv(text);
      setFile(f.name);
      setPreview(summary);
      setNames({});
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Couldn't read that file");
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!csv) return;
    setBusy(true);
    try {
      const renames = Object.fromEntries(Object.entries(names).filter(([from, to]) => to.trim() && to.trim() !== from));
      const done = await api.importPokerNow(csv, renames, false);
      const plural = (n: number) => `${n} hand${n === 1 ? "" : "s"}`;
      // A re-import replaces the hands it already had (e.g. with new names), so count those as updated.
      toast.success(done.saved ? `Imported ${plural(done.saved)}` : `Updated ${plural(done.already_had)}`, {
        description:
          done.saved && done.already_had
            ? `${plural(done.already_had)} already saved were updated.`
            : "Make a bot from anyone with 20 or more hands.",
      });
      setOpen(false);
      reset();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "The import failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
        <FileUp /> Import PokerNow log
      </Button>
      <Dialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) reset();
        }}
      >
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Import a PokerNow log</DialogTitle>
            <DialogDescription>
              In a PokerNow game, open the log and press <span className="font-medium text-foreground">Download full log</span>.
              Only what the table saw is kept: actions, boards, cards shown and chips. Importing the same log twice adds
              nothing.
            </DialogDescription>
          </DialogHeader>

          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed p-4 text-sm hover:bg-accent/40">
            <FileUp className="size-4" />
            {busy && !preview ? "Reading…" : file || "Choose the .csv file"}
            <input
              type="file"
              accept=".csv,text/csv,text/plain"
              className="sr-only"
              aria-label="PokerNow log file"
              onChange={(e) => void pick(e.target.files?.[0])}
            />
          </label>

          {preview && (
            <div className="space-y-3">
              <p className="text-sm">
                <span className="font-semibold">{preview.hands}</span> hands
                {preview.skipped_hands > 0 && <span className="text-muted-foreground"> · {preview.skipped_hands} left out</span>}
              </p>
              {preview.players.length > 0 && (
                <div className="space-y-1.5">
                  <p className="text-xs text-muted-foreground">
                    Rename anyone to match their name here, or give two spellings the same name to merge them.
                  </p>
                  {preview.players.map((p) => (
                    <div key={p.name} className="flex items-center gap-2">
                      <Input
                        value={names[p.name] ?? p.name}
                        onChange={(e) => setNames({ ...names, [p.name]: e.target.value })}
                        aria-label={`name for ${p.name}`}
                        className="h-8"
                      />
                      <span className="w-20 shrink-0 text-right text-xs tabular-nums text-muted-foreground">{p.hands} hands</span>
                    </div>
                  ))}
                </div>
              )}
              {preview.problems.length > 0 && (
                <details className="rounded-lg border border-gold/40 p-2 text-xs">
                  <summary className="flex cursor-pointer items-center gap-1.5 text-gold">
                    <TriangleAlert className="size-3.5" />
                    {preview.unknown_lines > 0 ? `${preview.unknown_lines} lines not understood` : "Some hands were left out"}
                  </summary>
                  <ul className="mt-2 space-y-1 font-mono text-muted-foreground">
                    {preview.problems.map((p, i) => (
                      <li key={i} className="break-all">
                        {p}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}

          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!preview?.hands || busy} onClick={() => void save()}>
              {busy && preview ? "Importing…" : `Import ${preview?.hands ?? ""} hands`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
