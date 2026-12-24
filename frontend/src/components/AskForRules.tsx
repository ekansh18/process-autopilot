import { useEffect, useMemo, useState } from "react";
import { api, type RunSummary, type ServerStatus } from "../lib/api.ts";
import { type Found, limitInWords, tellRepair, type Understood } from "../lib/repair.ts";
import type { Group, Log, Problem, RuleState, RunEvent, Status } from "../lib/types.ts";
import { useRun } from "../lib/useRun.ts";
import { changeInWords, groupTitle, readable, titleOf } from "../lib/words.ts";
import { Decision } from "./Decision.tsx";

interface Props {
  log: Log;
  problem?: Problem;
  where: Group;
  server: ServerStatus;
  /** Tests are shown with the person's own, so the page has to read them again. */
  onTests: () => void;
  onState: (state: RuleState) => void;
  /** Opens the question whether to put this test in force. */
  onChoose: (id: string) => void;
}

/** Looks for rules, by plain search or with the repair agent. Both start only when a person asks. */
export function AskForRules({ log, problem, where, server, onTests, onState, onChoose }: Props) {
  const [run, setRun] = useState<RunSummary>();
  const [words, setWords] = useState("");
  const [found, setFound] = useState<Found>();
  const [searching, setSearching] = useState(false);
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
  const search = () => {
    setError(undefined);
    setFound(undefined);
    setSearching(true);
    api.searchRules(log.id, problem!.problem, where, words.trim())
      .then((answer) => {
        setFound(answer);
        onState(answer);
      }, (e: Error) => setError(e.message))
      .finally(() => setSearching(false));
  };
  const ask = () => {
    setError(undefined);
    setFound(undefined);
    api.repair(log.id, problem!.problem, where, words.trim()).then(setRun, (e: Error) => setError(e.message));
  };
  return (
    <section className="card" aria-labelledby="ask-rules-title">
      <h2 id="ask-rules-title">Let the program look for rules</h2>
      {!chosen ? <p>Choose a problem and a group in “Find the cause” first, so that it knows what to repair.</p>
        : (
          <>
            <p>
              It looks for rules against this: <strong>{titleOf(problem)}, {groupTitle(where)}</strong>.
              A good set removes at least 80% of the problem there, makes payments at most one day slower on average, and causes no more late ones.
              All tests appear in the table with yours. Only you can apply one.
            </p>
            <label className="wide">
              What does it have to respect? (optional)
              <textarea
                rows={3} maxLength={500} value={words} onChange={(e) => setWords(e.target.value)}
                placeholder="For example: Approver D is on holiday. At most 20 invoices may be checked by hand."
              />
            </label>
            <dl className="ways">
              <dt>Search</dt>
              <dd>
                Code works out which sets fit the counts, tests up to 8 and keeps the best. It takes a few seconds.
                {" "}{server.ai ? `If you wrote something above, that text goes to ${server.service} (model ${server.model}) to be read.` : "Without an AI service it can't read what you write above."}
              </dd>
              <dt>AI agent</dt>
              <dd>
                {server.ai
                  ? `Tries one set after the other, learns from each test and explains its choice. It usually takes 1 to 5 minutes, and sends your text and counts from this log to ${server.service}.`
                  : `Needs an AI service, which is not set up. ${server.reason ?? ""} The README shows how.`}
              </dd>
            </dl>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="row">
              <button type="button" className="primary" disabled={busy || searching || (!server.ai && words.trim() !== "")} onClick={search}>
                {searching ? "Searching" : "Search for rules"}
              </button>
              <button type="button" disabled={busy || searching || !server.ai} onClick={ask}>Ask the AI agent</button>
            </div>
          </>
        )}
      {found && (
        <div className="stack">
          <Understanding of={found.understood} />
          <div className="answer-box" role="status">
            <h3>{found.found ? "The best set it found" : "None of the sets it tried is good enough"}</h3>
            {found.found ? (
              <>
                <ul className="plain">{best(found).map((r) => <li key={JSON.stringify(r)}>{changeInWords(r)}</li>)}</ul>
                <div><button type="button" onClick={() => onChoose(found.found!)}>Apply this set</button></div>
              </>
            ) : found.tested > 0
              ? <p>It tested {found.tested}. The table below shows what each one lacks. The AI agent may still find one, but often this means that your limits rule out every good set.</p>
              : <p>No set can reach 80% of the problem without breaking a limit, so there was nothing to test.</p>}
          </div>
        </div>
      )}
      {run && !found && <Progress key={run.id} run={run} events={events} status={status} onTests={onTests} />}
    </section>
  );
}

const best = (found: Found & Partial<RuleState>) => found.tests?.find((t) => t.id === found.found)?.rules ?? [];

/** Lets the person see whether their words were understood. */
const Understanding = ({ of: understood }: { of: Understood[] }) =>
  understood.length === 0 ? null : (
    <div>
      <h3>How it understood you</h3>
      <ul className="understood">
        {understood.map((u, i) => (
          <li key={i}>
            <q>{u.words}</q>
            <span>{u.limit ? limitInWords(u.limit) : "The program can't check this. Look at it yourself before you decide."}</span>
          </li>
        ))}
      </ul>
    </div>
  );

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
      <Understanding of={told.understood} />
      {status === "running" && (
        <p role="status">{told.tests === 0 ? "Thinking about a first set of rules" : `${told.tests} ${told.tests === 1 ? "set" : "sets"} tested, still working`}</p>
      )}
      {status === "interrupted" && <p role="status">This search was cut off, for example because the program was stopped. You can start it again.</p>}
      {told.failed && <p className="error" role="alert">{told.failed}</p>}
      {told.pending && (
        <>
          <div className="answer-box">
            <h3>Its suggestion</h3>
            <p>{readable(told.pending.explanation) || "Its explanation contained numbers that are in no test, so it is not shown. The figures in the table below are right."}</p>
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
          {told.outcome !== "applied" && told.outcome !== "rejected" && told.reason && <p>{readable(told.reason)}</p>}
        </div>
      )}
    </div>
  );
}
