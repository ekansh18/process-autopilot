import { Bot, Calculator, UserRound } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { Stage, Step, Story } from "../lib/story.ts";
import type { Status } from "../lib/types.ts";
import { changeInWords, conclusionTitle, number, outcomeName, problemName, question, readable } from "../lib/words.ts";

type Who = "ai" | "code" | "person";
const WHO = { ai: [Bot, "AI agent"], code: [Calculator, "Code"], person: [UserRound, "You"] } as const;

const BUSY: Partial<Record<Stage["id"], string>> = {
  ask: "The agents are looking at the numbers",
  check: "Checking every number against the log",
  critic: "A second agent is checking the answer",
  fix: "The agents are working on a rule",
  trial: "Testing the rule on a copy",
  after: "Applying the rule",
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

  if (step.kind === "questions") {
    const count = step.asked.length;
    return (
      <Item who={agent} title={`${rules ? "The rules" : "The agents"} looked at ${count} thing${count === 1 ? "" : "s"}`}>
        <details open={count <= 3}>
          <summary>{count <= 3 ? "What they looked at" : "Show what they looked at"}</summary>
          <ul className="questions">
            {step.asked.map((e) => <li key={e.evidence_id}><button type="button" className="link" onClick={() => onEvidence(e.evidence_id)}>{question(e)}</button></li>)}
          </ul>
        </details>
        {step.failed > 0 && <p className="hint">{step.failed} of their questions did not work, so they asked in another way.</p>}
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
        <Item who={agent} title={rules ? "What the rules found" : "What the agents found"} strong>
          <p className="verdict">{conclusionTitle(finding)}</p>
          <p>{readable(finding.summary)}</p>
          <ul className="claims">
            {finding.claims.map((c, i) => <li key={i}>{readable(c.statement)} <Numbers ids={c.evidence_ids.filter((id) => story.evidence.has(id))} onOpen={onEvidence} /></li>)}
          </ul>
        </Item>
      );
    }
    case "evidence_rejected":
      return (
        <Item who="code" title="The answer was sent back" tone="alarm">
          <ul>{event.payload.problems.map((p) => <li key={p}>{sentBack(p)}</li>)}</ul>
        </Item>
      );
    case "evidence_confirmed":
      return <Item who="code" title="Every number was checked against the log" tone="good"><p>Each one appears in the counts the answer points to.</p></Item>;
    case "verdict":
      if (rules) return null; // rules have no second check
      return (
        <Item who="ai" title={event.payload.agrees ? "A second check agreed" : "A second check disagreed"} tone={event.payload.agrees ? "good" : "alarm"}>
          <p>{readable(event.payload.reason)}</p>
        </Item>
      );
    case "designed":
      return (
        <Item who={agent} title={rules ? "Suggested rule" : "They suggest this rule"} strong>
          <p className="verdict">{changeInWords(event.payload.change)}</p>
          <p>{readable(event.payload.rationale)}</p>
        </Item>
      );
    case "tried": {
      const { before, after } = event.payload.trial;
      const problem = story.finding?.problem;
      return (
        <Item who="code" title="Test result">
          {problem && <p>{problemName(problem)}: {before[problem]} orders without the rule, {after[problem]} with it.</p>}
        </Item>
      );
    }
    case "approval_requested":
      return <Item who="code" title="Waiting for your decision"><p>The rule is not in force until you approve it.</p></Item>;
    case "decided":
      return (
        <Item who="person" title={event.payload.approved ? "Approved" : "Rejected"}>
          {event.payload.comment && <p><q>{event.payload.comment}</q></p>}
        </Item>
      );
    case "applied":
      return <Item who="code" title="Rule applied"><p>The rule is now in force in the simulated ERP.</p></Item>;
    case "verified": {
      const problem = story.finding?.problem;
      const { this_period: before, next_period: after } = event.payload;
      return (
        <Item who="code" title="Checked on the next six months" tone="good">
          {problem && <p>{problemName(problem)}: {before[problem]} orders before, {after[problem]} after.</p>}
        </Item>
      );
    }
    case "ended":
      return <Item who="code" title={outcomeName(event.payload.outcome)}><p>{readable(event.payload.reason)}</p></Item>;
    case "failed":
      return <Item who="code" title="The run stopped" tone="alarm"><p>{readable(event.payload.reason)}</p></Item>;
  }
}

/** Opens the counts behind a statement. */
function Numbers({ ids, onOpen }: { ids: string[]; onOpen: (id: string) => void }) {
  if (!ids.length) return null;
  const [first, ...more] = ids;
  return (
    <span className="numbers">
      <button type="button" className="link" onClick={() => onOpen(first!)}>See the numbers</button>
      {more.map((id, i) => (
        <button key={id} type="button" className="link" aria-label={`See more numbers, ${i + 2}`} onClick={() => onOpen(id)}>{i + 2}</button>
      ))}
    </span>
  );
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
function sentBack(text: string): string {
  const missing = text.match(/^Call (\w+) with exactly/);
  if (missing?.[1] === "narrow_down") return "It has not looked inside exactly this group yet.";
  if (missing?.[1] === "read_notes") return "It has not read the notes of exactly this group yet.";
  if (text.startsWith("No cited compare_groups")) return "No cited comparison shows exactly this group standing out beyond chance.";
  return readable(text);
}
