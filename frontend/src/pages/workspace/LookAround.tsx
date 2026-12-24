import { useState } from "react";
import { CaseTable, StepTable } from "../../components/CaseTable.tsx";
import { GroupFilter } from "../../components/GroupFilter.tsx";
import { ProcessMap, Toggle } from "../../components/ProcessMap.tsx";
import { api } from "../../lib/api.ts";
import type { Group, Log } from "../../lib/types.ts";
import { useLoad } from "../../lib/useLoad.ts";
import { FIELD_HELP, groupTitle, number, percent, plain, sentence } from "../../lib/words.ts";
import type { StepProps } from "../Workspace.tsx";

type View = "map" | "cases" | "raw";

export function LookAround({ log, where, go, onLog }: StepProps) {
  const [view, setView] = useState<View>("map");
  const { description: d } = log;
  const unused = Object.entries(log.not_used);
  return (
    <>
      <section className="card">
        <dl className="facts-row">
          <div><dt>Cases</dt><dd>{number(d.orders)}</dd></div>
          <div><dt>Steps</dt><dd>{number(d.events)}</dd></div>
          <div><dt>Kinds of steps</dt><dd>{Object.keys(d.activities).length}</dd></div>
          {d.model && <div><dt>Follow your BPMN model</dt><dd>{percent(d.model.cases_that_follow_it / d.orders)}</dd></div>}
          {log.cases_with_note > 0 && <div><dt>Cases with a note</dt><dd>{number(log.cases_with_note)}</dd></div>}
        </dl>
        {log.kind === "purchasing" && (
          <p>
            One case is one purchase order, from creating it to paying the invoice. Some orders have a note that
            someone wrote on the invoice.
          </p>
        )}
        {d.model && d.model.steps_only_in_the_log.length > 0 && <p>Steps in the log that the model does not know: {d.model.steps_only_in_the_log.join(", ")}.</p>}
        {d.model && d.model.steps_only_in_the_model.length > 0 && <p>Steps in the model that never happen in the log: {d.model.steps_only_in_the_model.join(", ")}.</p>}
        {log.warnings.map((w) => <p key={w}>{w}</p>)}
        <Attributes log={log} onLog={onLog} />
        {unused.length > 0 && (
          <details>
            <summary>{unused.length === 1 ? "1 attribute cannot be compared" : `${unused.length} attributes cannot be compared`}</summary>
            <ul className="plain">{unused.map(([name, why]) => <li key={name}>{plain(name)}: {why}</li>)}</ul>
          </details>
        )}
      </section>
      <section className="card" aria-label="The log">
        <header>
          <Toggle<View> label="Show" value={view} options={[["map", "Process map"], ["cases", "Cases"], ["raw", "Raw log"]]} onChange={setView} />
        </header>
        {view !== "raw" && <GroupFilter log={log} where={where} onChange={(w) => go({ where: w })} />}
        {view === "map" && <GroupMap log={log} where={where} />}
        {view === "cases" && <CaseTable log={log} where={where} />}
        {view === "raw" && <StepTable log={log} />}
      </section>
      <div><button type="button" className="primary" onClick={() => go({ step: "problem" })}>Next: what is a problem?</button></div>
    </>
  );
}

/** The process map of one group of cases. */
export function GroupMap({ log, where, problem }: { log: Log; where: Group; problem?: string }) {
  const all = !Object.keys(where).length;
  const { data, error, busy } = useLoad(JSON.stringify(where), async () => (all ? log.process_map : api.map(log.id, where)));
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p className="hint">Drawing the map</p>;
  if (!data.orders) return <p>There is no such case.</p>;
  return (
    <div aria-busy={busy}>
      {/* A new map gets a new key, so that it is fitted into view again. */}
      <ProcessMap key={`${data.orders} ${data.activities.length}`} map={data} problem={problem} title={all ? "All cases" : groupTitle(where)} />
    </div>
  );
}

const MOST = 7;

/** Which attributes are compared. More would not fit in the questions the agents may ask. */
function Attributes({ log, onLog }: { log: Log; onLog: (log: Log) => void }) {
  const now = Object.keys(log.description.dimensions);
  const [chosen, setChosen] = useState(now);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string>();
  if (!now.length) return <p>This log has no attribute that cases can be compared by, such as a region or a department.</p>;
  if (!open) {
    return (
      <div className="stack">
        <div className="row">
          <span>Cases are compared by {now.map(plain).join(", ")}.</span>
          {log.can_add_checks && log.comparable.length > 1 && <button type="button" className="quiet" onClick={() => setOpen(true)}>Choose attributes</button>}
        </div>
        {log.kind === "purchasing" && (
          <details>
            <summary>What do these mean?</summary>
            <dl className="help">{now.filter((n) => FIELD_HELP[n]).map((n) => <div key={n}><dt>{sentence(n)}</dt><dd>{FIELD_HELP[n]}</dd></div>)}</dl>
          </details>
        )}
      </div>
    );
  }
  const save = () =>
    api.compareBy(log.id, chosen).then(
      (changed) => {
        onLog(changed);
        setOpen(false);
      },
      (e: Error) => setError(e.message),
    );
  return (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <fieldset className="ticks">
        <legend>Compare cases by up to {MOST} attributes</legend>
        {log.comparable.map((name) => (
          <label key={name}>
            <input
              type="checkbox" checked={chosen.includes(name)} disabled={!chosen.includes(name) && chosen.length >= MOST}
              onChange={(e) => setChosen(e.target.checked ? [...chosen, name] : chosen.filter((c) => c !== name))}
            />
            {plain(name)}
          </label>
        ))}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button className="primary" disabled={!chosen.length}>Compare by these</button>
        <button type="button" onClick={() => { setChosen(now); setOpen(false); }}>Cancel</button>
      </div>
    </form>
  );
}
