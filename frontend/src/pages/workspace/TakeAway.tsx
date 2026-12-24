import { Download, Printer } from "lucide-react";
import { api, fileAddress } from "../../lib/api.ts";
import { blocks, type Block } from "../../lib/markdown.ts";
import { useLoad } from "../../lib/useLoad.ts";
import { groupTitle, titleOf } from "../../lib/words.ts";
import type { StepProps } from "../Workspace.tsx";

export function TakeAway({ log, problem, where, go }: StepProps) {
  if (!problem) {
    return (
      <section className="card">
        <p>First choose the problem the report should be about.</p>
        <div><button type="button" className="primary" onClick={() => go({ step: "cause" })}>Choose a problem</button></div>
      </section>
    );
  }
  const ask = { problem: problem.problem, where };
  return (
    <>
      <section className="card no-print">
        <p>
          About: <strong>{titleOf(problem)}</strong>. Group: <strong>{groupTitle(where)}</strong>.{" "}
          <button type="button" className="link" onClick={() => go({ step: "cause" })}>Change</button>
        </p>
        <div className="row">
          <a className="button primary" href={fileAddress(log.id, "report.md", ask)}><Download size={16} aria-hidden="true" />Report (Markdown)</a>
          <a className="button" href={fileAddress(log.id, "cases.csv", ask)}><Download size={16} aria-hidden="true" />Affected cases (CSV)</a>
          <button type="button" onClick={() => print()}><Printer size={16} aria-hidden="true" />Print or save as PDF</button>
        </div>
        <p className="hint">The report is written by code, from the counts. The agents' answer is not part of it.</p>
      </section>
      <Report id={log.id} problem={problem.problem} where={where} />
    </>
  );
}

function Report({ id, problem, where }: { id: string; problem: string; where: StepProps["where"] }) {
  const { data, error } = useLoad(JSON.stringify([problem, where]), () => api.report(id, problem, where));
  if (error) return <p className="card error" role="alert">{error}</p>;
  if (!data) return <p className="card hint">Writing the report</p>;
  return <article className="card report">{blocks(data).map((b, i) => <Part key={i} block={b} />)}</article>;
}

function Part({ block }: { block: Block }) {
  switch (block.kind) {
    case "heading":
      return block.level === 1 ? <h2 className="report-title">{block.text}</h2> : <h3>{block.text}</h3>;
    case "list":
      return <ul className="plain">{block.items.map((t, i) => <li key={i}>{t}</li>)}</ul>;
    case "table":
      return (
        <div className="scroll">
          <table>
            <thead><tr>{block.head.map((h, i) => <th key={i} className={i ? "n" : undefined}>{h}</th>)}</tr></thead>
            <tbody>{block.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={j ? "n" : undefined}>{c}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    default:
      return <p>{block.text}</p>;
  }
}
