import { Check, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { Results as Data } from "../lib/types.ts";
import { conclusionTitle } from "../lib/words.ts";

const SYSTEMS = [
  ["agents", "Agents", "Investigator, critic and fix designer, with tools and checks"],
  ["rules", "Fixed rules", "Compares every pair of attributes, no AI"],
  ["single-prompt", "One prompt", "The same model, asked once, without tools"],
] as const;

export function Results() {
  const [data, setData] = useState<Data>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    fetch("./demo/results.json").then((r) => r.json()).then(setData, () => setFailed(true));
  }, []);
  if (failed) return <p className="card error" role="alert">The results could not be loaded.</p>;
  if (!data) return null;
  const { scenarios } = data;
  const count = (system: (typeof SYSTEMS)[number][0], pass: (s: Data["scenarios"][number]["systems"]["agents"]) => boolean | null) =>
    scenarios.filter((s) => pass(s.systems[system])).length;
  const mean = (system: (typeof SYSTEMS)[number][0]) =>
    scenarios.reduce((sum, s) => sum + s.systems[system].seconds, 0) / scenarios.length;
  const harmless = scenarios.filter((s) => s.systems.agents.false_alarm !== null).length;

  return (
    <div className="results">
      <div className="intro">
        <h1>The agents found the right answer in {count("agents", (s) => s.correct)} of {scenarios.length} unseen cases</h1>
        <p>
          Every case has a known answer, planted in simulated data. The agents were frozen first, then ran
          once on each case. Naming only the supplier when just its rush orders are affected counts as wrong.
        </p>
      </div>
      <section className="card">
        <h2>Case by case</h2>
        <div className="scroll">
          <table className="matrix">
            <thead>
              <tr><th>Case</th><th>What it tests</th><th>Planted in the data</th>{SYSTEMS.map(([id, name]) => <th key={id} className="c">{name}</th>)}</tr>
            </thead>
            {(["basic", "hard"] as const).map((level) => {
              const rows = scenarios.filter((s) => s.level === level);
              return (
                <tbody key={level}>
                  <tr className="group">
                    <th colSpan={3} scope="rowgroup">{level === "basic" ? "Basic" : "Hard"}</th>
                    {SYSTEMS.map(([id]) => <td key={id} className="c">{rows.filter((s) => s.systems[id].correct).length} of {rows.length}</td>)}
                  </tr>
                  {rows.map((s) => (
                    <tr key={s.id}>
                      <td><a href={`#/recorded/${s.id}`} title="Watch the agents on this case">{s.id}</a></td>
                      <td>{s.tests}</td>
                      <td>{conclusionTitle({ ...s, problem: s.problem ?? undefined })}</td>
                      {SYSTEMS.map(([id]) => <td key={id} className="c"><Mark right={s.systems[id].correct} /></td>)}
                    </tr>
                  ))}
                </tbody>
              );
            })}
          </table>
        </div>
      </section>
      <div className="pair-cards">
        <section className="card">
          <h2>More than right or wrong</h2>
          <div className="scroll">
            <table>
              <thead><tr><th />{SYSTEMS.map(([id, name, text]) => <th key={id} className="n" title={text}>{name}</th>)}</tr></thead>
              <tbody>
                <tr><td>Right answer</td>{SYSTEMS.map(([id]) => <td key={id} className="n">{count(id, (s) => s.correct)} of {scenarios.length}</td>)}</tr>
                <tr>
                  <td>Fix removes at least 80% of the problem</td>
                  {SYSTEMS.map(([id]) => {
                    const asked = count(id, (s) => s.fix_works !== null);
                    return <td key={id} className="n">{asked ? `${count(id, (s) => s.fix_works)} of ${asked}` : "Not asked"}</td>;
                  })}
                </tr>
                <tr><td>Blamed something harmless</td>{SYSTEMS.map(([id]) => <td key={id} className="n">{count(id, (s) => s.false_alarm)} of {harmless}</td>)}</tr>
                <tr><td>Average time</td>{SYSTEMS.map(([id]) => <td key={id} className="n">{Math.round(mean(id))} s</td>)}</tr>
              </tbody>
            </table>
          </div>
        </section>
        <section className="card prose">
          <h2>How to read this</h2>
          <ul>
            <li>Simple rules are enough for the basic cases, in two seconds and for free.</li>
            <li>The agents are ahead where someone has to read notes to tell a mistake from an agreed exception.</li>
            <li>22 cases are few. Two answers ahead of the rules is a sign, not proof.</li>
            <li>Data and effects are simulated. Agents and prompt used the open model {data.model}.</li>
          </ul>
        </section>
      </div>
    </div>
  );
}

const Mark = ({ right }: { right: boolean }) =>
  right ? (
    <span className="mark-right"><Check size={15} aria-label="Right" /></span>
  ) : (
    <span className="mark-wrong"><X size={15} aria-label="Wrong" /></span>
  );
