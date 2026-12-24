import { percent } from "../lib/words.ts";

export interface Bar {
  label: string;
  rate: number;
  affected: number;
  orders: number;
  standsOut: boolean;
}

/** One bar per group, against the average of all orders. */
export function RateBars({ bars, average, legend = true }: { bars: Bar[]; average?: number; legend?: boolean }) {
  const most = Math.max(average ?? 0, ...bars.map((b) => b.rate)) * 1.12 || 1;
  return (
    <figure className="bars">
      {legend && <figcaption className="legend">
        <span><i className="key alarm" />More than chance explains</span>
        <span><i className="key calm" />Could be chance</span>
        {average !== undefined && <span><i className="key dash" />Average {percent(average)}</span>}
      </figcaption>}
      <div className="plot">
        {bars.map((b) => (
          <div className="bar" key={b.label} tabIndex={0} title={`${b.affected} of ${b.orders} cases`}>
            <span className="name">{b.label}</span>
            <span className="track">
              <i className={b.standsOut ? "alarm" : "calm"} style={{ width: `${(100 * b.rate) / most}%` }} />
              <b style={{ left: `${(100 * b.rate) / most}%` }}>{percent(b.rate)}</b>
              {average !== undefined && <u style={{ left: `${(100 * average) / most}%` }} />}
            </span>
            <span className="tip">{b.affected} of {b.orders}</span>
          </div>
        ))}
      </div>
    </figure>
  );
}
