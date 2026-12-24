import { Check, X } from "lucide-react";
import { useState } from "react";
import { Hero } from "../components/Hero.tsx";
import type { Results as Data } from "../lib/types.ts";
import { useResults } from "../lib/useResults.ts";
import { conclusionTitle } from "../lib/words.ts";

const SYSTEMS = [
  ["agents", "Agents", "Investigator, critic and fix designer, with tools and checks"],
  ["rules", "Fixed rules", "Compares every pair of attributes, no AI"],
  ["single-prompt", "One prompt", "The same model, asked once, without tools"],
] as const;

export function Results() {
  const { data, failed } = useResults();
  if (!data) {
    return (
      <>
        <Hero title="How often are the agents right?" />
        <div className="wrap">
          {failed ? <p className="card error" role="alert">The results could not be loaded.</p> : <p className="card" aria-busy="true">Loading the results</p>}
        </div>
      </>
    );
  }
  const { scenarios } = data;
  const count = (system: (typeof SYSTEMS)[number][0], pass: (s: Data["scenarios"][number]["systems"]["agents"]) => boolean | null) =>
    scenarios.filter((s) => pass(s.systems[system])).length;
  const mean = (system: (typeof SYSTEMS)[number][0]) =>
    scenarios.reduce((sum, s) => sum + s.systems[system].seconds, 0) / scenarios.length;
  const harmless = scenarios.filter((s) => s.systems.agents.false_alarm !== null).length;

  return (
    <>
      <Hero title={`The agents found the right answer in ${count("agents", (s) => s.correct)} of ${scenarios.length} unseen cases`}>
        <p>
          Every case has a known answer, planted in simulated data. The agents were frozen first, then ran
          once on each case. Naming only the supplier when just its rush orders are affected counts as wrong.
        </p>
      </Hero>
      <div className="wrap">
        <Score scenarios={scenarios} />
        <section className="card">
          <h2>Case by case</h2>
          <div className="scroll">
            <table className="matrix">
              <thead>
                <tr><th>Case</th><th>What it tests</th><th>Planted in the data</th>{SYSTEMS.map(([id, name]) => <th key={id} className="c">{name}</th>)}</tr>
              </thead>
              {LEVELS.map((level) => {
                const rows = scenarios.filter((s) => s.level === level);
                return (
                  <tbody key={level}>
                    <tr className="group">
                      <th colSpan={3} scope="rowgroup">{levelName(level)}</th>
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
              <table className="versus">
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
    </>
  );
}

const LEVELS = ["basic", "hard"] as const;
const levelName = (level: (typeof LEVELS)[number]) => (level === "basic" ? "Basic" : "Hard");

/** One line per system, one stop per case, so that the misses of all three can be compared. */
function Score({ scenarios }: { scenarios: Data["scenarios"] }) {
  const [active, setActive] = useState<Data["scenarios"][number]>();
  const answers = (s: Data["scenarios"][number]) =>
    SYSTEMS.map(([id, name]) => `${name} ${s.systems[id].correct ? "right" : "wrong"}`).join(", ");
  return (
    <section className="card score" aria-labelledby="score-title">
      <header>
        <h2 id="score-title">Every case, side by side</h2>
        <p className="legend">
          <span><Stop right />Right</span>
          <span><Stop right={false} />Wrong</span>
        </p>
      </header>
      <div className="score-lines">
        <div className="score-names">
          {SYSTEMS.map(([id, name, text]) => (
            <p key={id} title={text}>
              <strong>{scenarios.filter((s) => s.systems[id].correct).length}</strong>
              <span>{name}<small>of {scenarios.length} right</small></span>
            </p>
          ))}
        </div>
        {LEVELS.map((level) => {
          const cases = scenarios.filter((s) => s.level === level);
          return (
            <div key={level} className="score-group" style={{ flexGrow: cases.length }}>
              <h3>{levelName(level)}</h3>
              <div className="score-cases">
                {cases.map((s) => (
                  <a
                    key={s.id} href={`#/recorded/${s.id}`} aria-label={`${s.id}, ${s.tests}: ${answers(s)}`}
                    onMouseEnter={() => setActive(s)} onFocus={() => setActive(s)}
                    onMouseLeave={() => setActive(undefined)} onBlur={() => setActive(undefined)}
                  >
                    {SYSTEMS.map(([id]) => <span key={id} className={id}><Stop right={s.systems[id].correct} /></span>)}
                  </a>
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <p className="score-caption">
        {active ? <><strong>{active.id}, {active.tests}.</strong> {answers(active)}.</> : "Point at a case to see what it tests. Choose it to watch the agents."}
      </p>
    </section>
  );
}

const Stop = ({ right }: { right: boolean }) => (
  <i className={right ? "stop right-answer" : "stop wrong-answer"}>{!right && <X size={11} strokeWidth={4} aria-hidden="true" />}</i>
);

const Mark = ({ right }: { right: boolean }) =>
  right ? (
    <span className="mark-right"><Check size={15} aria-label="Right" /></span>
  ) : (
    <span className="mark-wrong"><X size={15} aria-label="Wrong" /></span>
  );
