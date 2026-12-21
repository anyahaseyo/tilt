import { Card } from "./Card";
import { blindSeats, describeAction } from "./poker";
import type { HandResult, PlayerView, SeatView } from "./types";

interface Props {
  view: SeatView;
  result: HandResult | null;
}

/** Seat positions around the oval, with my seat at the bottom. */
function positions(players: PlayerView[], mySeat: number | null) {
  const n = players.length;
  const me = Math.max(0, players.findIndex((p) => p.seat === mySeat));
  return players.map((p, i) => {
    const angle = Math.PI / 2 + ((i - me + n) % n) * ((2 * Math.PI) / n);
    return {
      player: p,
      seat: { left: 50 + 47 * Math.cos(angle), top: 50 + 44 * Math.sin(angle) },
      bet: { left: 50 + 30 * Math.cos(angle), top: 50 + 27 * Math.sin(angle) },
    };
  });
}

export function Table({ view, result }: Props) {
  const { sb, bb } = blindSeats(view);
  const names = new Map(view.players.map((p) => [p.seat, p.name]));
  const inHand = view.street !== "waiting";

  return (
    <div className="table">
      <div className="felt" />
      <div className="center">
        <div className="board">
          {view.board.map((c) => (
            <Card key={c} card={c} />
          ))}
        </div>
        {result ? (
          <ResultBanner result={result} names={names} />
        ) : (
          view.pot > 0 && (
            <div className="pot">
              Pot {view.pot}
              {view.side_pots.length > 0 && (
                <span className="side-pots"> · side pots {view.side_pots.join(", ")}</span>
              )}
            </div>
          )
        )}
        {view.street === "waiting" && <div className="pot">Waiting for the first hand…</div>}
      </div>

      {positions(view.players, view.my_seat).map(({ player: p, seat, bet }) => {
        const mine = p.seat === view.my_seat;
        const shown = view.shown_cards_at_showdown[String(p.seat)];
        const cards = mine && view.my_hole_cards.length ? view.my_hole_cards : shown;
        const dealt = inHand && p.status !== "out" && p.status !== "folded";
        const net = result?.net[String(p.seat)];
        const classes = [
          "seat",
          mine && "seat-me",
          p.seat === view.to_act && "seat-acting",
          p.status === "folded" && "seat-folded",
          p.status === "out" && inHand && "seat-out",
          net !== undefined && net > 0 && "seat-winner",
        ].filter(Boolean);
        return (
          <div key={p.seat}>
            <div className={classes.join(" ")} style={{ left: `${seat.left}%`, top: `${seat.top}%` }}>
              <div className="seat-cards">
                {cards
                  ? cards.map((c) => <Card key={c} card={c} small={!mine} />)
                  : dealt && [<Card key="a" small />, <Card key="b" small />]}
              </div>
              <div className="seat-plate">
                <div className="seat-name">
                  {p.name}
                  {p.seat === view.to_act && !mine && <span className="thinking"> …</span>}
                </div>
                <div className="seat-stack">
                  {p.status === "all_in" ? "ALL IN" : p.stack.toLocaleString()}
                </div>
              </div>
              <div className="markers">
                {p.seat === view.button && <span className="marker marker-dealer">D</span>}
                {inHand && p.seat === sb && <span className="marker">SB</span>}
                {inHand && p.seat === bb && <span className="marker">BB</span>}
              </div>
            </div>
            {p.bet_this_street > 0 && (
              <div className="bet" style={{ left: `${bet.left}%`, top: `${bet.top}%` }}>
                {p.bet_this_street}
              </div>
            )}
          </div>
        );
      })}

      <ActionLog view={view} names={names} />
    </div>
  );
}

function ResultBanner({ result, names }: { result: HandResult; names: Map<number, string> }) {
  return (
    <div className="result">
      {result.pots.map((pot, i) => {
        const winners = Object.keys(pot.winners).map((s) => names.get(Number(s)) ?? `Seat ${s}`);
        const label = result.pots.length > 1 ? (i === 0 ? "main pot" : `side pot ${i}`) : "the pot";
        return (
          <div key={i}>
            {winners.join(" and ")} {winners.length > 1 ? "split" : "wins"} {label} ({pot.amount})
          </div>
        );
      })}
    </div>
  );
}

function ActionLog({ view, names }: { view: SeatView; names: Map<number, string> }) {
  const entries = view.action_log_this_hand.slice(-8);
  if (!entries.length) return null;
  return (
    <ol className="action-log" aria-label="this hand">
      {entries.map((a, i) => (
        <li key={i}>
          <span className="log-street">{a.street}</span> {describeAction(a, names.get(a.seat) ?? "?")}
        </li>
      ))}
    </ol>
  );
}
