import { ArrowRight } from "lucide-react";
import type { Measure } from "../lib/types.ts";
import { problemName } from "../lib/words.ts";

interface Props {
  kind: "trial" | "real";
  before: Measure;
  after: Measure;
  problem?: string;
}

export function BeforeAfter({ kind, before, after, problem }: Props) {
  const problems = Object.keys(before).filter((k) => k !== "orders" && k !== "mean_days_to_pay");
  problems.sort((a, b) => Number(b === problem) - Number(a === problem));
  const most = Math.max(1, ...problems.flatMap((p) => [before[p]!, after[p]!])) * 1.12;
  const names = kind === "trial" ? ["Without the rule", "With the rule"] : ["These six months", "Next six months, rule in force"];
  return (
    <section className="compare" aria-labelledby="compare-title">
      <header>
        <h2 id="compare-title">{kind === "trial" ? "Test result" : "After the rule was applied"}</h2>
        <p className="legend">
          <span><i className="key calm" />{names[0]}</span>
          <span><i className="key fix" />{names[1]}</span>
        </p>
      </header>
      <p className="hint">Affected orders out of {before.orders!.toLocaleString("en-US")}. The effect is simulated.</p>
      {problem && before[problem] !== undefined && (
        <p className="headline">
          <strong>{before[problem]}</strong>
          <ArrowRight size={26} aria-label="then" />
          <strong className="now">{after[problem]}</strong>
          <span>{problemName(problem)}</span>
        </p>
      )}
      <div className="pairs">
        {problems.map((p) => (
          <div className="pair" key={p} title={`${names[0]}: ${before[p]}. ${names[1]}: ${after[p]}.`}>
            <span className="name">{problemName(p)}</span>
            {([["calm", before[p]!], ["fix", after[p]!]] as const).map(([style, value]) => (
              <span className="track" key={style}>
                <i className={style} style={{ width: `${(100 * value) / most}%` }} />
                <b style={{ left: `${(100 * value) / most}%` }}>{value}</b>
              </span>
            ))}
          </div>
        ))}
      </div>
      <p className="hint">
        Average time to pay: {before.mean_days_to_pay!.toFixed(1)} days, then {after.mean_days_to_pay!.toFixed(1)} days.
      </p>
    </section>
  );
}
