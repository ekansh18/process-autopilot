import { Check, X } from "lucide-react";
import { useState } from "react";
import { PageTop } from "../components/PageTop.tsx";
import type { Results as Data } from "../lib/types.ts";
import { useResults } from "../lib/useResults.ts";
import { conclusionTitle } from "../lib/words.ts";

const SYSTEMS = [
  ["agents", "Agents", "One looks for the cause, one checks it, one suggests a rule"],
  ["rules", "Fixed rules", "Compares every pair of attributes, no AI"],
  ["single-prompt", "One prompt", "The same model, asked once, without tools"],
] as const;

export function Results() {
  const { data, failed } = useResults();
  if (!data) {
    return (
      <>
        <PageTop title="How often are the agents right?" />
          {failed ? <p className="card error" role="alert">The results could not be loaded.</p> : <p className="card" aria-busy="true">Loading the results</p>}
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
      <PageTop title={`The agents found the right answer in ${count("agents", (s) => s.correct)} of ${scenarios.length} unseen cases`}>
        <p>
          Every case has a known answer, hidden in simulated data. The agents were frozen first, then ran
          once on each case. Naming only the supplier when just its rush orders are affected counts as wrong.
        </p>
      </PageTop>
        <Score scenarios={scenarios} />
        <section className="card">
          <h2>Case by case</h2>
          <div className="scroll">
            <table className="matrix">
              <thead>
                <tr><th>Case</th><th>What it tests</th><th>Hidden in the data</th>{SYSTEMS.map(([id, name]) => <th key={id} className="c">{name}</th>)}</tr>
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
                    <td>The suggested rule removes at least 80% of the problem</td>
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
        <RepairScore />
        <RealData />
    </>
  );
}

/** From docs/results.md. */
const REPAIRS: [way: string, right: number][] = [
  ["Repair agent", 15],
  ["Limits read by the AI, then search by code", 15],
  ["The same model, one answer without tests", 12],
  ["Search by code that can't read limits", 8],
  ["The obvious rule for the group", 4],
];

function RepairScore() {
  return (
    <section className="card prose">
      <h2>And the rules it finds?</h2>
      <p>
        16 more unseen cases: a problem, its group, and limits in a person's own words. A set of rules counts if it still works in the next
        six months, which no test had seen. In 5 cases no set can work, and saying so is the right answer.
      </p>
      <table className="versus">
        <thead><tr><th>Way</th><th className="n">Right</th></tr></thead>
        <tbody>{REPAIRS.map(([way, right]) => <tr key={way}><td>{way}</td><td className="n">{right} of 16</td></tr>)}</tbody>
      </table>
      <p>
        The AI is needed to understand the limits. Once they are clear, the search does as well as the agent, in seconds. That is why the
        page offers the search first. All of this is simulated, and 16 cases are few.
      </p>
    </section>
  );
}

/** From docs/real-data.md. Real logs have no known answers, so there is no score here. */
function RealData() {
  return (
    <section className="card prose">
      <h2>And on real data?</h2>
      <p>
        The app was also tried on the public travel expense logs of a Dutch university (BPI Challenge 2020):
        33,000 cases in five logs. Nobody knows the right answers there, so this shows whether the app is useful, not how accurate it is.
      </p>
      <ul>
        <li><strong>Confirmed by published reports:</strong> two payments without approval, about 450 trips without a permit in one department, and about 309 late declarations.</li>
        <li><strong>Missed:</strong> approvals made automatically within seconds, and claims that may have been filed twice in different logs.</li>
        <li><strong>A wrong turn:</strong> a check that knew only one of two possible approvers pointed at the wrong trips. A check can now name both.</li>
        <li><strong>The agents</strong> found nothing the fixed rules had not found. These logs have no notes to read.</li>
        <li><strong>Seven faults came to light</strong> that simulated data had never shown. The worst one refused correct answers of the agents. All are repaired.</li>
      </ul>
      <p className="hint">
        Data: B. van Dongen, <a href="https://doi.org/10.4121/uuid:52fb97d4-4588-43c9-9d04-3604d4613b51" target="_blank" rel="noreferrer">BPI Challenge 2020</a>,
        4TU.ResearchData, CC BY-NC 4.0. The full account is in docs/real-data.md.
      </p>
    </section>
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
