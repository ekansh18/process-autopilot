import { useEffect, useMemo, useState } from "react";
import { api, type RunSummary, type ServerStatus } from "../lib/api.ts";
import { tell } from "../lib/story.ts";
import type { Group, Log, Problem } from "../lib/types.ts";
import { useRun } from "../lib/useRun.ts";
import { changeInWords, conclusionTitle, day, groupTitle, number, readable, titleOf } from "../lib/words.ts";
import { BeforeAfter } from "./BeforeAfter.tsx";
import { EvidencePanel } from "./EvidencePanel.tsx";
import { Timeline } from "./Timeline.tsx";

interface Props {
  log: Log;
  problem: Problem;
  server: ServerStatus;
  /** The comparison found no group. */
  unclear: boolean;
  onGroup: (problem: string, group: Group) => void;
  /** Opens the page where rules are tested and applied. */
  onRule: (problem: string, group: Group) => void;
}

/** The second step, only if a person asks for it: the agents read notes and explain. */
export function AskAgents({ log, problem, server, unclear, onGroup, onRule }: Props) {
  const [run, setRun] = useState<RunSummary>();
  const [error, setError] = useState<string>();
  const fixed = log.kind === "purchasing"; // there the agents always look at all three problems
  useEffect(() => {
    let current = true;
    api.runs().then((all) => {
      const last = all
        .filter((r) => r.source === log.id && r.engine === "ai" && (fixed || r.problem === problem.problem))
        .sort((a, b) => (a.started ?? "").localeCompare(b.started ?? ""))
        .at(-1);
      if (current) setRun(last);
    }, () => undefined);
    return () => {
      current = false;
    };
  }, [log.id, problem.problem, fixed]);

  const ask = () => {
    setError(undefined);
    api.start(log.id, "ai", fixed ? undefined : problem.problem).then(setRun, (e: Error) => setError(e.message));
  };
  const reason = log.cases_with_note > 0
    ? `Worth asking here: ${number(log.cases_with_note)} cases have a note, and a note can say that something was agreed. The comparison above does not read them.`
    : unclear ? "Worth asking here: the comparison above found no group." : undefined;
  return (
    <section className="card" aria-labelledby="ask-title">
      <h2 id="ask-title">Ask the AI agents</h2>
      <p>
        {fixed
          ? "Three AI helpers. One looks for the group of orders behind a problem, one checks that answer, one suggests a rule. They can't apply anything. Only you can."
          : "Two AI helpers. One looks for the group of cases behind the problem and reads the notes, one checks that answer. They only explain."}
      </p>
      {reason && <p>{reason}</p>}
      {server.ai ? (
        <p>
          This sends counts, attribute values and notes from this log to {server.service} (model {server.model}).
          {log.kind === "upload" && " Check that you may share them."} It takes 1 to 3 minutes.
        </p>
      ) : <p>They need an AI service, which is not set up. {server.reason} The README shows how. Everything above works without it.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {server.ai && !run && <div><button type="button" className="primary" onClick={ask}>{fixed ? "Ask about this log" : "Ask about this problem"}</button></div>}
      {run && <Run key={run.id} run={run} log={log} problem={problem} canAsk={server.ai} onAgain={ask} onGroup={onGroup} onRule={onRule} />}
    </section>
  );
}

function Run({ run, log, problem, canAsk, onAgain, onGroup, onRule }: {
  run: RunSummary; log: Log; problem: Problem; canAsk: boolean; onAgain: () => void; onGroup: Props["onGroup"]; onRule: Props["onRule"];
}) {
  const { events, status } = useRun(run.id);
  const story = useMemo(() => tell(events), [events]);
  const [open, setOpen] = useState<string>();
  const [error, setError] = useState<string>();
  const { finding, pending, comparison, outcome } = story;
  const evidence = open ? story.evidence.get(open) : undefined;
  const over = status === "finished" || status === "failed" || status === "interrupted";
  const group = finding?.cause ?? {};
  const about = finding?.problem ?? problem.problem;
  const usable = over && outcome !== "inconclusive" && Object.keys(group).length > 0 &&
    Object.keys(group).every((name) => name in log.description.dimensions) && log.problems.some((p) => p.problem === about);
  return (
    <div className="stack">
      {finding && over && outcome !== "inconclusive" && (
        <div className="answer-box">
          <h3>Their answer{run.started && `, ${day(run.started)}`}</h3>
          <p className="verdict">{log.kind === "purchasing" ? conclusionTitle(finding) : answerTitle(finding.conclusion, titleOf(problem), group)}</p>
          <p>{readable(finding.summary)}</p>
          {usable && <div><button type="button" onClick={() => onGroup(about, group)}>Look inside this group</button></div>}
        </div>
      )}
      {status === "interrupted" && <p role="status">This run was cut off, for example because the program was stopped. Ask again to start a new one.</p>}
      <details open={!over}>
        <summary>{over ? "Show how they got there" : "What they are doing"}</summary>
        <Timeline story={story} status={status} onEvidence={setOpen} />
      </details>
      {pending && (
        <div className="answer-box">
          <h3>They suggest a rule</h3>
          <p className="verdict">{changeInWords(pending.change)}</p>
          <p>It is only a suggestion. Test it next to rules of your own, then decide.</p>
          <div>
            <button
              type="button" className="primary"
              onClick={() => api.testRules(log.id, [pending.change]).then(() => onRule(about, group), (e: Error) => setError(e.message))}
            >
              Test this rule
            </button>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
        </div>
      )}
      {comparison && <BeforeAfter {...comparison} problem={finding?.problem} />}
      {over && canAsk && <div><button type="button" onClick={onAgain}>Ask again</button></div>}
      {evidence && <EvidencePanel key={open} evidence={evidence} onClose={() => setOpen(undefined)} />}
    </div>
  );
}

const answerTitle = (conclusion: string, problem: string, group: Group) =>
  conclusion === "no_single_cause" ? "No group stands out. This looks like chance."
    : conclusion === "allowed" ? `${groupTitle(group)}. The notes explain it, so it is not a problem.`
    : `${problem}: ${groupTitle(group)}`;
