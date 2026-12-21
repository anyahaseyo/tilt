import { isRed, rankLabel, suitSymbol } from "./poker";

export function Card({ card, small = false }: { card?: string; small?: boolean }) {
  const size = small ? " card-small" : "";
  if (!card) return <div className={`card card-back${size}`} aria-label="face-down card" />;
  return (
    <div className={`card${isRed(card) ? " card-red" : ""}${size}`} aria-label={card}>
      <span className="card-rank">{rankLabel(card)}</span>
      <span className="card-suit">{suitSymbol(card)}</span>
    </div>
  );
}
