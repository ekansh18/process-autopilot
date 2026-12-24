import { Bot, Calculator, UserRound } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { Stage, Step, Story } from "../lib/story.ts";
import type { Status } from "../lib/types.ts";
import { changeInWords, conclusionTitle, number, outcomeName, problemName, question } from "../lib/words.ts";

type Who = "ai" | "code" | "person";
const WHO = { ai: [Bot, "AI"], code: [Calculator, "Code"], person: [UserRound, "Person"] } as const;

const BUSY: Partial<Record<Stage["id"], string>> = {
  ask: "The investigator is asking the data",
  check: "Checking every number against its evidence",
  critic: "The critic is reviewing the finding",
  fix: "The fix designer is working on a proposal",
  trial: "Trying the fix on a copy",
  after: "Applying the fix",
};

interface Props {
  story: Story;
  status: Status;
  now?: Stage["id"];
  onEvidence: (id: string) => void;
}

export function Timeline({ story, status, now, onEvidence }: Props) {
  const rules = story.detected?.model.startsWith("rules") ?? false;
  const list = useRef<HTMLOListElement>(null);
  const following = useRef(true); // until the reader scrolls up
  useEffect(() => {
    const box = list.current;
    if (box && following.current) box.scrollTop = box.scrollHeight;
  });
  return (
    <ol
      ref={list} className="timeline" tabIndex={0} aria-label="What the agents did"
      onScroll={({ currentTarget: t }) => {
        following.current = t.scrollHeight - t.scrollTop - t.clientHeight < 60;
      }}
    >
      {story.steps.map((step) => <Entry key={step.key} step={step} story={story} onEvidence={onEvidence} />)}
      {status === "running" && <li className="working"><span className="mark" aria-hidden="true"><i /><i /><i /></span><p>{(!rules && now && BUSY[now]) || "Working"}</p></li>}
    </ol>
  );
}

function Entry({ step, story, onEvidence }: { step: Step; story: Story; onEvidence: Props["onEvidence"] }) {
  const rules = story.detected?.model.startsWith("rules") ?? false;
  const agent: Who = rules ? "code" : "ai";
  const chip = (id: string) =>
    story.evidence.has(id) ? (
      <button type="button" key={id} className="chip" title="See this evidence" onClick={() => onEvidence(id)}>{id}</button>
    ) : (
      <span key={id} className="chip still" title="Overview given to the agents at the start">{id}</span>
    );

  if (step.kind === "questions") {
    const count = step.asked.length;
    return (
      <Item who={agent} title={`${rules ? "Fixed rules" : "Investigator"} asked ${count} question${count === 1 ? "" : "s"}`}>
        <details open={count <= 3}>
          <summary>{count <= 3 ? "Questions" : "Show the questions"}</summary>
          <ul className="questions">
            {step.asked.map((e) => <li key={e.evidence_id}>{chip(e.evidence_id)}<span>{question(e)}</span></li>)}
          </ul>
        </details>
        {step.failed > 0 && <p className="hint">{step.failed} question could not be answered, so it was asked differently.</p>}
      </Item>
    );
  }

  const { event } = step;
  switch (event.type) {
    case "detected":
      return (
        <Item who="code" title={`Checked ${number(event.payload.orders)} cases`}>
          <p>{event.payload.problems.map((p) => `${problemName(p.problem)}: ${p.orders}`).join(". ")}.</p>
        </Item>
      );
    case "finding": {
      const { finding } = event.payload;
      return (
        <Item who={agent} title={rules ? "What the rules found" : "Investigator's finding"} strong>
          <p className="verdict">{conclusionTitle(finding)}</p>
          <p>{finding.summary}</p>
          <ul className="claims">
            {finding.claims.map((c, i) => <li key={i}>{c.statement} <span className="chips">{c.evidence_ids.map(chip)}</span></li>)}
          </ul>
        </Item>
      );
    }
    case "evidence_rejected":
      return (
        <Item who="code" title="Evidence check: sent back" tone="alarm">
          <ul>{event.payload.problems.map((p) => <li key={p}>{readable(p)}</li>)}</ul>
        </Item>
      );
    case "evidence_confirmed":
      return <Item who="code" title="Evidence check: passed" tone="good"><p>Every number appears in the evidence it cites.</p></Item>;
    case "verdict":
      if (rules) return null; // rules have no critic
      return (
        <Item who="ai" title={event.payload.agrees ? "Critic agrees" : "Critic disagrees"} tone={event.payload.agrees ? "good" : "alarm"}>
          <p>{event.payload.reason}</p>
        </Item>
      );
    case "designed":
      return (
        <Item who={agent} title={rules ? "Proposed fix" : "Fix designer's proposal"} strong>
          <p className="verdict">{changeInWords(event.payload.change)}</p>
          <p>{event.payload.rationale}</p>
        </Item>
      );
    case "tried": {
      const { before, after } = event.payload.trial;
      const problem = story.finding?.problem;
      return (
        <Item who="code" title="Tried on a copy">
          {problem && <p>{problemName(problem)}: {before[problem]} orders without the fix, {after[problem]} with it.</p>}
        </Item>
      );
    }
    case "approval_requested":
      return <Item who="code" title="Paused for a person's decision"><p>The ERP refuses this change until someone approves exactly this one.</p></Item>;
    case "decided":
      return (
        <Item who="person" title={event.payload.approved ? "Approved" : "Rejected"}>
          {event.payload.comment && <p><q>{event.payload.comment}</q></p>}
        </Item>
      );
    case "applied":
      return <Item who="code" title="Fix applied"><p>The rule is now in force in the simulated ERP.</p></Item>;
    case "verified": {
      const problem = story.finding?.problem;
      const { this_period: before, next_period: after } = event.payload;
      return (
        <Item who="code" title="Checked on the next period" tone="good">
          {problem && <p>{problemName(problem)}: {before[problem]} orders before, {after[problem]} after.</p>}
        </Item>
      );
    }
    case "ended":
      return <Item who="code" title={outcomeName(event.payload.outcome)}><p>{event.payload.reason}</p></Item>;
    case "failed":
      return <Item who="code" title="The run stopped" tone="alarm"><p>{event.payload.reason}</p></Item>;
  }
}

function Item(props: { who: Who; title: string; tone?: "alarm" | "good"; strong?: boolean; children?: ReactNode }) {
  const [Icon, name] = WHO[props.who];
  return (
    <li className={["entry", props.who, props.tone, props.strong && "strong"].filter(Boolean).join(" ")}>
      <span className="mark" aria-hidden="true"><Icon size={16} /></span>
      <div>
        <h3>{props.title}<span className="who">{name}</span></h3>
        {props.children}
      </div>
    </li>
  );
}

/** The check speaks to the model, with tool names and braces. This is the same for people. */
function readable(text: string): string {
  const missing = text.match(/^Call (\w+) with exactly/);
  if (missing?.[1] === "narrow_down") return "It has not looked inside exactly this group yet.";
  if (missing?.[1] === "read_notes") return "It has not read the notes of exactly this group yet.";
  if (text.startsWith("No cited compare_groups")) return "No cited comparison shows exactly this group standing out beyond chance.";
  return text;
}
