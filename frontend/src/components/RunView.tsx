import { Check, UserRound, X } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { stages, tell } from "../lib/story.ts";
import type { RunEvent, Status, Truth } from "../lib/types.ts";
import { changeInWords, conclusionTitle, number, percent, problemName } from "../lib/words.ts";
import { BeforeAfter } from "./BeforeAfter.tsx";
import { EvidencePanel } from "./EvidencePanel.tsx";
import { ProcessMap } from "./ProcessMap.tsx";
import { Rail } from "./Rail.tsx";
import { Timeline } from "./Timeline.tsx";

interface Props {
  events: RunEvent[];
  status: Status;
  onDecide?: (changeId: string, approved: boolean, comment: string) => Promise<void> | void;
  truth?: Truth;
  controls?: ReactNode;
}

/** One run, live or recorded. */
export function RunView({ events, status, onDecide, truth, controls }: Props) {
  const story = useMemo(() => tell(events), [events]);
  const route = useMemo(() => stages(events, status, !!onDecide), [events, status, !!onDecide]);
  const [open, setOpen] = useState<string>();
  const [picked, setPicked] = useState<string>();
  const { detected, finding, comparison, pending } = story;
  const problem = picked ?? finding?.problem;
  const evidence = open ? story.evidence.get(open) : undefined;

  if (!detected) {
    return (
      <div className="console waiting-room" aria-busy={status === "running"}>
        {events.at(-1)?.type === "failed" ? <Timeline story={story} status={status} onEvidence={setOpen} /> : <p>Preparing the log</p>}
        {controls}
      </div>
    );
  }
  return (
    <div className="console">
      <header className="console-top">
        <Rail stages={route} />
        {controls}
      </header>
      <div className="run">
        <div className="run-main">
          <div className="problems" role="group" aria-label="Problems in this log. Choose one to mark it on the map.">
            {detected.problems.map((p) => {
              const found = finding?.problem === p.problem && finding.conclusion === "root_cause";
              return (
                <button
                  key={p.problem} type="button" aria-pressed={problem === p.problem}
                  className={found ? "problem found" : "problem"}
                  onClick={() => setPicked(p.problem)}
                >
                  <span>{problemName(p.problem)}</span>
                  <strong>{number(p.orders)}</strong>
                  <small>{found ? "Cause found" : `${percent(p.rate)} of ${number(detected.orders)}`}</small>
                </button>
              );
            })}
          </div>
          <ProcessMap map={detected.process_map} problem={problem} />
        </div>
        <section className="run-agents" aria-labelledby="agents-title">
          <div className="run-agents-inner">
            <h2 id="agents-title">What the agents did</h2>
            <Timeline story={story} status={status} now={route.find((s) => s.state === "now")?.id} onEvidence={setOpen} />
            {pending && onDecide && (
              <Decision key={pending.change_id + events.length} title={changeInWords(pending.change)} onDecide={(ok, comment) => onDecide(pending.change_id, ok, comment)} />
            )}
            {truth && story.outcome && <Answer truth={truth} finding={finding} outcome={story.outcome} />}
          </div>
        </section>
      </div>
      {comparison && <BeforeAfter {...comparison} problem={finding?.problem} />}
      {evidence && <EvidencePanel key={open} evidence={evidence} onClose={() => setOpen(undefined)} />}
    </div>
  );
}

function Decision({ title, onDecide }: { title: string; onDecide: (approved: boolean, comment: string) => Promise<void> | void }) {
  const [comment, setComment] = useState("");
  const [state, setState] = useState<{ busy: boolean; error?: string }>({ busy: false });
  const answer = async (approved: boolean) => {
    setState({ busy: true });
    try {
      await onDecide(approved, comment.trim());
    } catch (error) {
      setState({ busy: false, error: (error as Error).message });
    }
  };
  return (
    <form className="decision" onSubmit={(e) => e.preventDefault()}>
      <h3><UserRound size={17} aria-hidden="true" />Your decision</h3>
      <p>{title}.</p>
      <label>
        Comment for the agents (optional)
        <input value={comment} maxLength={500} onChange={(e) => setComment(e.target.value)} />
      </label>
      <div className="row">
        <button type="button" className="primary" disabled={state.busy} onClick={() => answer(true)}>
          <Check size={16} aria-hidden="true" />Approve this fix
        </button>
        <button type="button" disabled={state.busy} onClick={() => answer(false)}>
          <X size={16} aria-hidden="true" />Reject
        </button>
      </div>
      {state.error && <p className="error" role="alert">{state.error}</p>}
    </form>
  );
}

function Answer({ truth, finding, outcome }: { truth: Truth; finding: ReturnType<typeof tell>["finding"]; outcome: string }) {
  const same = (a: object, b: object) =>
    JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());
  const right =
    outcome !== "inconclusive" && finding?.conclusion === truth.conclusion &&
    (truth.conclusion === "no_single_cause" ||
      ((finding.problem ?? null) === truth.problem && same(finding.cause, truth.cause)));
  return (
    <div className={right ? "answer good" : "answer alarm"} role="status">
      {right ? <Check size={18} aria-hidden="true" /> : <X size={18} aria-hidden="true" />}
      <p>
        <strong>{right ? "The agents were right." : "The agents were wrong."}</strong>{" "}
        Planted in the data: {conclusionTitle({ ...truth, problem: truth.problem ?? undefined }).replace(/^No single cause$/, "nothing, only chance")}.
      </p>
    </div>
  );
}
