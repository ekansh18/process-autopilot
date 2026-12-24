import { useEffect, useMemo, useState } from "react";
import { api, type RunSummary, type ServerStatus } from "../lib/api.ts";
import { limitInWords, tellRepair } from "../lib/repair.ts";
import type { Group, Log, Problem, RunEvent, Status } from "../lib/types.ts";
import { useRun } from "../lib/useRun.ts";
import { groupTitle, titleOf } from "../lib/words.ts";
import { Decision } from "./Decision.tsx";

interface Props {
  log: Log;
  problem?: Problem;
  where: Group;
  server: ServerStatus;
  /** Its tests and rules are shown with the person's own, so the page has to read them again. */
  onTests: () => void;
}

/** Lets the repair agent look for rules. It starts only when a person asks. */
export function AskForRules({ log, problem, where, server, onTests }: Props) {
  const [run, setRun] = useState<RunSummary>();
  const [words, setWords] = useState("");
  const [error, setError] = useState<string>();
  useEffect(() => {
    let current = true;
    api.runs().then((all) => {
      const last = all
        .filter((r) => r.source === log.id && r.engine === "repair")
        .sort((a, b) => (a.started ?? "").localeCompare(b.started ?? ""))
        .at(-1);
      if (current && (last?.status === "running" || last?.status === "waiting")) setRun(last);
    }, () => undefined);
    return () => {
      current = false;
    };
  }, [log.id]);
  const { events, status } = useRun(run?.id);
  const busy = run !== undefined && (status === "running" || status === "waiting");
  const chosen = problem && Object.keys(where).length > 0;
  const ask = () => {
    setError(undefined);
    api.repair(log.id, problem!.problem, where, words.trim()).then(setRun, (e: Error) => setError(e.message));
  };
  return (
    <section className="card" aria-labelledby="ask-rules-title">
      <h2 id="ask-rules-title">Let the AI look for rules</h2>
      <p>
        It tries up to 8 sets of rules, looks at what each one costs, and suggests one. Its tests appear in the table with yours.
        It can't apply anything. Only you can.
      </p>
      {!server.ai ? <p>It needs an AI service, which is not set up. {server.reason} The README shows how. You can test rules of your own without it.</p>
        : !chosen ? <p>Choose a problem and a group in “Find the cause” first, so that it knows what to repair.</p>
        : (
          <>
            <p>It will look for rules against this: <strong>{titleOf(problem)}, {groupTitle(where)}</strong>.</p>
            <label className="wide">
              What does it have to respect? (optional)
              <textarea
                rows={3} maxLength={500} value={words} onChange={(e) => setWords(e.target.value)}
                placeholder="For example: Approver D is on holiday. At most 20 invoices may be checked by hand."
              />
            </label>
            <p className="hint">
              This sends your text and counts from this log to {server.service} (model {server.model}). It takes 1 to 5 minutes.
            </p>
            {error && <p className="error" role="alert">{error}</p>}
            <div>
              <button type="button" className="primary" disabled={busy} onClick={ask}>{run && !busy ? "Look again" : "Look for rules"}</button>
            </div>
          </>
        )}
      {run && <Progress key={run.id} run={run} events={events} status={status} onTests={onTests} />}
    </section>
  );
}

const OUTCOMES: Record<string, string> = {
  no_good_rule: "It found no set of rules that is good enough",
  inconclusive: "It did not reach a result you could rely on",
  rejected: "You rejected both suggestions, so it stopped",
  applied: "Your rules are in force",
};

function Progress({ run, events, status, onTests }: { run: RunSummary; events: RunEvent[]; status: Status; onTests: () => void }) {
  const told = useMemo(() => tellRepair(events), [events]);
  useEffect(() => {
    if (told.tests || told.applied) onTests();
  }, [told.tests, told.applied]);
  return (
    <div className="stack">
      {told.understood.length > 0 && (
        <div>
          <h3>How it understood you</h3>
          <ul className="understood">
            {told.understood.map((u, i) => (
              <li key={i}>
                <q>{u.words}</q>
                <span>{u.limit ? limitInWords(u.limit) : "This can't be checked by the program. Look at it yourself before you decide."}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {status === "running" && (
        <p role="status">{told.tests === 0 ? "Thinking about a first set of rules" : `${told.tests} ${told.tests === 1 ? "set" : "sets"} tested, still working`}</p>
      )}
      {status === "interrupted" && <p role="status">This search was cut off, for example because the program was stopped. You can start it again.</p>}
      {told.failed && <p className="error" role="alert">{told.failed}</p>}
      {told.pending && (
        <>
          <div className="answer-box">
            <h3>Its suggestion</h3>
            <p>{told.pending.explanation || "Its explanation contained numbers that are in no test, so it is not shown. The figures in the table below are right."}</p>
          </div>
          <Decision
            key={told.pending.change_id} changes={told.pending.rules}
            onDecide={(approved, comment) => api.decide(run.id, told.pending!.change_id, approved, comment).then(() => undefined)}
          />
        </>
      )}
      {told.outcome && (
        <div className="answer-box" role="status">
          <h3>{OUTCOMES[told.outcome] ?? "It has finished"}</h3>
          {told.outcome !== "applied" && told.outcome !== "rejected" && told.reason && <p>{told.reason}</p>}
        </div>
      )}
    </div>
  );
}
