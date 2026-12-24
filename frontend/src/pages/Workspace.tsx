import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { PageTop } from "../components/PageTop.tsx";
import { api, type ServerStatus } from "../lib/api.ts";
import { logAddress, type Route, type StepName } from "../lib/route.ts";
import type { Group, Log, Problem } from "../lib/types.ts";
import { useLoad } from "../lib/useLoad.ts";
import { cases, day } from "../lib/words.ts";
import { DefineProblem } from "./workspace/DefineProblem.tsx";
import { FindCause } from "./workspace/FindCause.tsx";
import { LookAround } from "./workspace/LookAround.tsx";
import { TestRule } from "./workspace/TestRule.tsx";
import { TakeAway } from "./workspace/TakeAway.tsx";

const NAMES: Record<StepName, string> = {
  look: "Look around",
  problem: "What is a problem?",
  cause: "Find the cause",
  report: "Take it with you",
  rule: "Test a rule",
};

/** What every step gets. `go` keeps the problem and the filter unless told otherwise. */
export interface StepProps {
  log: Log;
  problem?: Problem;
  where: Group;
  go: (to: { step?: StepName; problem?: string; where?: Group }) => void;
  onLog: (log: Log) => void;
}

export function Workspace({ id, route, server }: { id: string; route: Route; server: ServerStatus }) {
  const loaded = useLoad(id, () => api.log(id));
  const [changed, setChanged] = useState<Log>();
  const log = changed ?? loaded.data;
  const back = log && log.kind !== "upload" ? ["examples", "All examples"] : ["own", "Your logs"];
  const top = <a className="back" href={`#/${back[0]}`}><ArrowLeft size={16} aria-hidden="true" />{back[1]}</a>;

  if (!log) {
    return (
      <>
        {top}
        <PageTop title={loaded.error ? "This log cannot be opened" : "Opening the log"}>
          {loaded.error && <p role="alert">{loaded.error} Logs are kept only while the program runs, so you may have to add it again.</p>}
        </PageTop>
      </>
    );
  }
  const problem = log.problems.find((p) => p.problem === route.problem);
  // An attribute can be taken out of the comparison while an old address still filters by it.
  const where = Object.fromEntries(Object.entries(route.where).filter(([name]) => name in log.description.dimensions));
  const address = (step: StepName) => logAddress(id, step, problem?.problem, where);
  const props: StepProps = {
    log, problem, where, onLog: setChanged,
    go: (to) => {
      location.hash = logAddress(id, to.step ?? route.step, to.problem ?? problem?.problem, to.where ?? where);
    },
  };
  const { description: d } = log;
  return (
    <>
      {top}
      <PageTop title={log.name}>
        <p>{cases(d.orders)} from {day(d.first_event)} to {day(d.last_event)}{log.kind !== "upload" && ". Made-up data"}</p>
      </PageTop>
      <nav className="steps" aria-label="Steps">
        {(Object.keys(NAMES) as StepName[]).map((step, i) => (
          <a key={step} href={address(step)} aria-current={step === route.step ? "step" : undefined}><i>{i + 1}</i>{NAMES[step]}</a>
        ))}
      </nav>
      {route.step === "look" && <LookAround {...props} />}
      {route.step === "problem" && <DefineProblem {...props} />}
      {route.step === "cause" && <FindCause {...props} server={server} />}
      {route.step === "report" && <TakeAway {...props} />}
      {route.step === "rule" && <TestRule {...props} server={server} />}
    </>
  );
}
