import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../lib/api.ts";
import type { Check, Log, Problem } from "../../lib/types.ts";
import { cases, CHECK_KINDS, EXPLAINED, number, percent, titleOf } from "../../lib/words.ts";
import type { StepProps } from "../Workspace.tsx";

const MOST = 6;

export function DefineProblem({ log, go, onLog }: StepProps) {
  const [error, setError] = useState<string>();
  const own = log.problems.filter((p) => p.check);
  const given = log.problems.filter((p) => !p.check);
  const remove = (p: Problem) => api.removeCheck(log.id, p.problem).then(onLog, (e: Error) => setError(e.message));
  const list = (problems: Problem[]) => (
    <ul className="problem-list">
      {problems.map((p) => (
        <li key={p.problem}>
          <div>
            <h3>{titleOf(p)}</h3>
            <Meaning problem={p} />
          </div>
          <p className="count"><strong>{number(p.orders)}</strong> {p.orders === 1 ? "case" : "cases"}, {percent(p.rate)}</p>
          <div className="row">
            <button type="button" disabled={!p.orders || !log.can_investigate} onClick={() => go({ step: "cause", problem: p.problem, where: {} })}>Find the cause</button>
            {p.check && (
              <button type="button" className="quiet" onClick={() => void remove(p)} aria-label={`Remove: ${titleOf(p)}`}><Trash2 size={15} aria-hidden="true" />Remove</button>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
  return (
    <>
      {log.can_add_checks && (
        <section className="card">
          <h2>Your own checks</h2>
          {own.length > 0 ? list(own) : <p>You know your process. Say what should not happen in it, and see how often it does.</p>}
          {own.length < MOST ? <AddCheck log={log} onLog={onLog} /> : <p className="hint">A log can have {MOST} checks of your own. Remove one to add another.</p>}
        </section>
      )}
      {error && <p className="card error" role="alert">{error}</p>}
      <section className="card">
        <h2>{log.can_add_checks ? "Already checked for you" : "Problems in this example"}</h2>
        {given.length ? list(given) : <p>Nothing. Add a check of your own above.</p>}
        {!log.can_add_checks && <p className="hint">The problems of the purchasing examples are set. In your own log, and in the insurance example, you can add your own.</p>}
      </section>
    </>
  );
}

export function Meaning({ problem }: { problem: Problem }) {
  const known = EXPLAINED[problem.problem];
  if (!known) return problem.title ? null : <p>{problem.meaning}</p>;
  return (
    <>
      <p>{known.what} {known.why}</p>
      {problem.amount !== undefined && <p>{number(Math.round(problem.amount))} {known.money}, in the currency of the example.</p>}
    </>
  );
}

/** A check is written as a sentence with choices. The count is shown before it is added. */
function AddCheck({ log, onLog }: { log: Log; onLog: (log: Log) => void }) {
  const steps = Object.keys(log.description.activities);
  const kinds = steps.length > 1 ? CHECK_KINDS : CHECK_KINDS.filter(([k]) => k !== "skipped" && k !== "slow");
  const [kind, setKind] = useState<Check["kind"]>(kinds[0]![0]);
  const [first, setFirst] = useState("");
  const [second, setSecond] = useState("");
  const [third, setThird] = useState("");
  const [days, setDays] = useState("10");
  const [count, setCount] = useState<{ orders: number; of: number }>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const check = toCheck(kind, first, second, third, Number(days));
  const key = JSON.stringify(check);

  useEffect(() => {
    setCount(undefined);
    setError(undefined);
    if (!check) return;
    let current = true;
    const timer = setTimeout(() => {
      api.preview(log.id, check).then((c) => current && setCount(c), (e: Error) => current && setError(e.message));
    }, 250);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [key]);

  const add = async () => {
    if (!check) return;
    setBusy(true);
    try {
      onLog((await api.addCheck(log.id, check)).log);
      setFirst("");
      setSecond("");
      setThird("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const step = (label: string, value: string, change: (v: string) => void, others: string[] = [], empty = "Choose a step") => (
    <select aria-label={label} value={value} onChange={(e) => change(e.target.value)}>
      <option value="">{empty}</option>
      {steps.filter((s) => !others.includes(s)).map((s) => <option key={s}>{s}</option>)}
    </select>
  );

  return (
    <form className="add-check" onSubmit={(e) => { e.preventDefault(); void add(); }}>
      <h3>Add a check</h3>
      <label>
        It is a problem when
        <select value={kind} onChange={(e) => setKind(e.target.value as Check["kind"])}>
          {kinds.map(([k, text]) => <option key={k} value={k}>{text}</option>)}
        </select>
      </label>
      <p className="blanks">
        {kind === "missing" && <>{step("Step", first, setFirst)} never happens</>}
        {kind === "present" && <>{step("Step", first, setFirst)} happens</>}
        {kind === "repeated" && <>{step("Step", first, setFirst)} happens more than once</>}
        {kind === "skipped" && (
          <>
            {step("Step", first, setFirst, [second, third])} happens without {step("Step that must come before", second, setSecond, [first, third])}
            {" or "}{step("Another step that is just as good", third, setThird, [first, second], "(no other step)")} before it
          </>
        )}
        {kind === "slow" && (
          <>
            more than <input type="number" aria-label="Days" min="0.1" max="36500" step="any" value={days} onChange={(e) => setDays(e.target.value)} /> days
            from {step("First step", first, setFirst, [second])} to {step("Last step", second, setSecond, [first])}
          </>
        )}
      </p>
      <p role="status">
        {error ? <span className="error">{error}</span>
          : !check ? "Fill in the sentence to see how often it happens."
          : count ? <><strong>{cases(count.orders)}</strong> of {number(count.of)} {count.orders === 1 ? "has" : "have"} this problem ({percent(count.orders / count.of)}).</>
          : "Counting"}
      </p>
      <div><button className="primary" disabled={!check || !count || busy}><Plus size={16} aria-hidden="true" />Add this check</button></div>
    </form>
  );
}

function toCheck(kind: Check["kind"], first: string, second: string, third: string, days: number): Check | undefined {
  if (!first) return undefined;
  if (kind === "skipped") return second ? { kind, step: first, needs: second, or_needs: third || null } : undefined;
  if (kind === "slow") return second && days > 0 && days <= 36_500 ? { kind, start: first, end: second, days } : undefined;
  return { kind, step: first };
}
