import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Evidence, Group, ProblemCount, ProcessMap } from "../lib/types.ts";
import { groupName, number, percent, plain, problemName, question, sentence } from "../lib/words.ts";
import { RateBars, type Bar } from "./Bars.tsx";

interface Row {
  orders: number;
  violations: number;
  rate: number;
  could_be_chance: boolean;
  small_sample: boolean;
}

const bar = (label: string, row: Row): Bar => ({
  label,
  rate: row.rate,
  affected: row.violations,
  orders: row.orders,
  standsOut: !row.could_be_chance && !row.small_sample,
});

/** The tool answer behind a claim, exactly as the agent received it. */
export function EvidencePanel({ evidence, onClose }: { evidence: Evidence; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog} className="panel" aria-labelledby="evidence-title" onClose={onClose}
      onClick={(e) => e.target === dialog.current && dialog.current?.close()}
    >
      <div>
        <header>
          <p className="chip still">{evidence.evidence_id}</p>
          <button type="button" className="quiet icon" onClick={() => dialog.current?.close()} aria-label="Close">
            <X size={18} />
          </button>
        </header>
        <h2 id="evidence-title">{question(evidence)}</h2>
        <Answer evidence={evidence} />
        <details className="as-table">
          <summary>Show the raw answer</summary>
          <pre>{JSON.stringify({ tool: evidence.tool, args: evidence.args, data: evidence.data }, null, 2)}</pre>
        </details>
      </div>
    </dialog>
  );
}

function Answer({ evidence: { tool, data } }: { evidence: Evidence }) {
  switch (tool) {
    case "compare_groups": {
      const total = `${problemName(data.problem)}: ${number(data.violations)} of ${number(data.orders)} cases (${percent(data.rate)}).`;
      const rows = data.groups as (Row & Record<string, any>)[];
      const known = ["orders", "violations", "rate", "lift", "expected", "could_be_chance", "share_of_violations", "small_sample"];
      const name = (g: Record<string, any>) =>
        groupName(Object.fromEntries(Object.entries(g).filter(([k]) => !known.includes(k))) as Group);
      return (
        <>
          <p>{total}</p>
          <RateBars bars={rows.map((g) => bar(name(g), g))} average={data.rate} />
          {data.groups_not_shown > 0 && <p className="hint">{data.groups_not_shown} more groups are not shown.</p>}
          <table>
            <thead><tr><th>Group</th><th className="n">Affected</th><th className="n">Cases</th><th className="n">Expected by chance</th></tr></thead>
            <tbody>
              {rows.map((g) => (
                <tr key={name(g)}>
                  <td>{name(g)}</td><td className="n">{g.violations}</td><td className="n">{g.orders}</td><td className="n">{g.expected}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      );
    }
    case "narrow_down":
      return (
        <>
          <p>{number(data.violations)} of {number(data.orders)} cases in this group are affected ({percent(data.rate)}).</p>
          {Object.entries(data.within_group as Record<string, (Row & { value: string })[]>).map(([dimension, rows], i) => (
            <section key={dimension}>
              <h3>By {plain(dimension)}</h3>
              <RateBars bars={rows.map((r) => bar(r.value, r))} average={data.rate} legend={i === 0} />
            </section>
          ))}
        </>
      );
    case "read_notes":
      return data.notes.length ? (
        <>
          <p>{data.orders_with_note} of {data.orders} affected cases have a note.</p>
          <ul className="notes">
            {(data.notes as { note: string; orders: number }[]).map((n) => (
              <li key={n.note}><q>{n.note}</q><span>{n.orders}×</span></li>
            ))}
          </ul>
        </>
      ) : <p>None of the {data.orders} affected cases has a note.</p>;
    case "list_deviations":
      return (
        <table>
          <thead><tr><th>Problem</th><th className="n">Cases</th><th className="n">Share</th></tr></thead>
          <tbody>
            {(data.problems as ProblemCount[]).map((p) => (
              <tr key={p.problem}><td>{problemName(p.problem)}</td><td className="n">{p.orders}</td><td className="n">{percent(p.rate)}</td></tr>
            ))}
          </tbody>
        </table>
      );
    case "get_case_timeline":
      return (
        <ol className="plain">
          {(data.events as { time: string; activity: string; approver?: string }[]).map((e, i) => (
            <li key={i}><time>{e.time}</time> {e.activity}{e.approver && ` (${e.approver})`}</li>
          ))}
        </ol>
      );
    case "get_process_map":
      return (
        <table>
          <thead><tr><th>From</th><th>To</th><th className="n">How often</th></tr></thead>
          <tbody>
            {(data as ProcessMap).flows.map((f) => (
              <tr key={f.from + f.to}><td>{f.from}</td><td>{f.to}</td><td className="n">{number(f.count)}</td></tr>
            ))}
          </tbody>
        </table>
      );
    default:
      return <p>{sentence(tool)}: see the raw answer below.</p>;
  }
}
