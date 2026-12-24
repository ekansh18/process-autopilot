import { useEffect, useState } from "react";
import { api } from "../lib/api.ts";
import type { CaseRow, Group, Log } from "../lib/types.ts";
import { useLoad } from "../lib/useLoad.ts";
import { cases, day, groupTitle, number, sentence, titleOf } from "../lib/words.ts";
import { Panel } from "./Panel.tsx";

interface Props {
  log: Log;
  where: Group;
  problem?: string;
}

/** The cases of a group. Choosing one shows its steps. */
export function CaseTable({ log, where, problem }: Props) {
  const question = JSON.stringify([where, problem]);
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<CaseRow>();
  useEffect(() => setPage(0), [question]);
  const { data, error, busy } = useLoad(`${question} ${page}`, () => api.cases(log.id, where, page, problem));
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p className="hint">Loading the cases</p>;
  if (!data.total) return <p>There is no such case.</p>;
  const attributes = Object.keys(log.description.dimensions);
  const amounts = data.rows.some((r) => r.amount !== null);
  const notes = log.cases_with_note > 0;
  const names = new Map(log.problems.map((p) => [p.problem, titleOf(p)]));
  return (
    <div className="stack" aria-busy={busy}>
      <div className="scroll">
        <table className="cases">
          <thead>
            <tr>
              <th>Case</th><th>Started</th><th className="n">{log.kind === "purchasing" ? "Days until paid" : "Days"}</th>
              {amounts && <th className="n">Amount</th>}
              {attributes.map((a) => <th key={a}>{sentence(a)}</th>)}
              {!problem && <th>Problems</th>}
              {notes && <th>Note</th>}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r) => (
              <tr key={r.case}>
                <td><button type="button" className="link" onClick={() => setOpen(r)}>{r.case}</button></td>
                <td>{day(r.started)}</td>
                <td className="n">{r.days ?? ""}</td>
                {amounts && <td className="n">{r.amount === null ? "" : number(Math.round(r.amount))}</td>}
                {attributes.map((a) => <td key={a}>{r.attributes[a] ?? ""}</td>)}
                {!problem && <td>{r.problems.map((p) => names.get(p)).join(", ")}</td>}
                {notes && <td>{r.note ?? ""}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager {...data} what={cases(data.total)} onPage={setPage} />
      {open && <CaseDetails log={log} row={open} onClose={() => setOpen(undefined)} />}
    </div>
  );
}

function CaseDetails({ log, row, onClose }: { log: Log; row: CaseRow; onClose: () => void }) {
  const { data, error } = useLoad(row.case, () => api.oneCase(log.id, row.case));
  const known = Object.fromEntries(Object.entries(row.attributes).filter((a): a is [string, string] => a[1] !== null));
  const mine = log.problems.filter((p) => row.problems.includes(p.problem));
  return (
    <Panel title={row.case} onClose={onClose}>
      <p>{groupTitle(known)}</p>
      {mine.length > 0 && (
        <section>
          <h3>Problems</h3>
          <ul className="plain">{mine.map((p) => <li key={p.problem}>{titleOf(p)}</li>)}</ul>
        </section>
      )}
      {row.note && <section><h3>Note</h3><p><q>{row.note}</q></p></section>}
      <section>
        <h3>What happened</h3>
        {error && <p className="error" role="alert">{error}</p>}
        <ol className="happened">
          {data?.events.map((e, i) => (
            <li key={i}><time>{day(e.time)}, {e.time.slice(11)}</time><span>{e.activity}{e.approver && ` (${e.approver})`}</span></li>
          ))}
        </ol>
        {!!data?.events_not_shown && <p className="hint">{number(data.events_not_shown)} more steps are not shown.</p>}
      </section>
    </Panel>
  );
}

/** The log as it was read, one row per step. */
export function StepTable({ log }: { log: Log }) {
  const [page, setPage] = useState(0);
  const { data, error, busy } = useLoad(`${log.id} ${page}`, () => api.steps(log.id, page));
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p className="hint">Loading the log</p>;
  return (
    <div className="stack" aria-busy={busy}>
      <div className="scroll">
        <table className="cases">
          <thead><tr><th>Case</th><th>Step</th><th>Time</th></tr></thead>
          <tbody>
            {data.rows.map((r, i) => <tr key={i}><td>{r.case}</td><td>{r.activity}</td><td>{r.time}</td></tr>)}
          </tbody>
        </table>
      </div>
      <Pager {...data} what={`${number(data.total)} steps`} onPage={setPage} />
    </div>
  );
}

function Pager(props: { page: number; pages: number; what: string; onPage: (page: number) => void }) {
  const { page, pages, what, onPage } = props;
  return (
    <div className="row pager">
      <span>{what}{pages > 1 && `, page ${number(page + 1)} of ${number(pages)}`}</span>
      {pages > 1 && (
        <>
          <button type="button" className="quiet" disabled={page === 0} onClick={() => onPage(page - 1)}>Previous</button>
          <button type="button" className="quiet" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>Next</button>
        </>
      )}
    </div>
  );
}
