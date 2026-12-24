// Turns the raw list of events into what the page shows.
import type { Evidence, EventOf, Finding, Measure, Recording, RunEvent, Status } from "./types.ts";

export type Step =
  | { kind: "questions"; key: number; asked: Evidence[]; failed: number }
  | { kind: "event"; key: number; event: Exclude<RunEvent, EventOf<"evidence" | "tool_failed">> };

export interface Story {
  steps: Step[];
  detected?: EventOf<"detected">["payload"];
  finding?: Finding;
  evidence: Map<string, Evidence>;
  /** The change waiting for a person, if any. */
  pending?: EventOf<"approval_requested">["payload"];
  comparison?: { kind: "trial" | "real"; before: Measure; after: Measure };
  outcome?: string;
}

export function tell(events: RunEvent[]): Story {
  const story: Story = { steps: [], evidence: new Map() };
  for (const event of events) {
    if (event.type === "evidence" || event.type === "tool_failed") {
      let last = story.steps.at(-1);
      if (last?.kind !== "questions") {
        last = { kind: "questions", key: event.seq, asked: [], failed: 0 };
        story.steps.push(last);
      }
      if (event.type === "evidence") {
        last.asked.push(event.payload);
        story.evidence.set(event.payload.evidence_id, event.payload);
      } else last.failed += 1;
      continue;
    }
    story.steps.push({ kind: "event", key: event.seq, event });
    switch (event.type) {
      case "detected":
        story.detected = event.payload;
        // The first overview is evidence too. The log keeps only its result.
        story.evidence.set("E2", {
          evidence_id: "E2",
          tool: "list_deviations",
          args: {},
          data: { orders: event.payload.orders, problems: event.payload.problems },
        });
        break;
      case "finding":
        story.finding = event.payload.finding;
        break;
      case "tried":
        story.comparison = { kind: "trial", ...event.payload.trial };
        break;
      case "approval_requested":
        story.pending = event.payload;
        break;
      case "decided":
        story.pending = undefined;
        break;
      case "verified": {
        const { this_period: before, next_period: after } = event.payload;
        story.comparison = { kind: "real", before, after };
        break;
      }
      case "ended":
        story.outcome = event.payload.outcome;
    }
  }
  return story;
}

type StageId = "log" | "ask" | "check" | "critic" | "fix" | "trial" | "you" | "after";

export interface Stage {
  id: StageId;
  name: string;
  state: "done" | "now" | "todo" | "skipped";
}

/** The stops of a run, and the event that completes each of them. */
const STAGES: [id: StageId, name: string, done: RunEvent["type"]][] = [
  ["log", "Count problems", "detected"],
  ["ask", "Look for the cause", "finding"],
  ["check", "Check the numbers", "evidence_confirmed"],
  ["critic", "Second check", "verdict"],
  ["fix", "Suggest a rule", "designed"],
  ["trial", "Test it", "tried"],
  ["you", "Your decision", "decided"],
  ["after", "Next six months", "verified"],
];

function stageAfter(event: RunEvent, finding: Finding | undefined): StageId | undefined {
  switch (event.type) {
    case "detected":
    case "evidence":
    case "tool_failed":
    case "evidence_rejected":
      return "ask";
    case "finding":
      return "check";
    case "evidence_confirmed":
      return "critic";
    case "verdict":
      if (!event.payload.agrees) return "ask";
      return finding?.conclusion === "root_cause" ? "fix" : undefined;
    case "designed":
      return "trial";
    case "tried":
    case "approval_requested":
      return "you";
    case "decided":
      return event.payload.approved ? "after" : "fix";
    case "applied":
      return "after";
    default:
      return undefined;
  }
}

/** How far a run has come. Without a person to decide (your own log), there are no fixes. */
export function stages(events: RunEvent[], status: Status, canFix: boolean): Stage[] {
  const { detected, finding } = tell(events);
  const rules = detected?.model.startsWith("rules") ?? false;
  const route = STAGES.filter(([id]) =>
    !(rules && id === "critic") && (canFix || !["fix", "trial", "you", "after"].includes(id)));
  const over = status === "finished" || status === "failed" || status === "interrupted";
  const last = events.at(-1);
  const next = !over && last ? stageAfter(last, finding) : undefined;
  const now = route.findIndex(([id]) => id === (rules && next === "critic" ? "fix" : next));
  const seen = new Set(events.map((e) => e.type));
  return route.map(([id, name, done], i) => ({
    id, name,
    state: i === now ? "now" : seen.has(done) && (now < 0 || i < now) ? "done" : over ? "skipped" : "todo",
  }));
}

/** What a live run is doing, judging by its last event. `over` means no more events will come. */
export function statusOf(events: RunEvent[], over: boolean): Status {
  const last = events.at(-1)?.type;
  if (last === "ended") return "finished";
  if (last === "failed") return "failed";
  if (last === "approval_requested") return "waiting";
  return over ? "interrupted" : "running";
}

const PAUSES: Partial<Record<RunEvent["type"], number>> = {
  detected: 300,
  evidence: 260,
  finding: 1500,
  evidence_rejected: 1900,
  evidence_confirmed: 1600,
  verdict: 1300,
  designed: 1900,
  tried: 1300,
};

/** Milliseconds to wait before showing this event in a replay. The real pauses were longer. */
export const pauseBefore = (event: RunEvent) => PAUSES[event.type] ?? 700;

/** What follows a visitor's decision in a recording. */
export function afterDecision(run: Recording, approved: boolean, comment: string): RunEvent[] {
  const asked = run.events.at(-1);
  if (asked?.type !== "approval_requested" || !run.after_approval) return [];
  const { change_id } = asked.payload;
  let seq = asked.seq;
  const next = () => ({ seq: ++seq, time: asked.time });
  const decided: RunEvent = {
    ...next(), step: "approve", type: "decided", payload: { change_id, approved, comment },
  };
  if (!approved) {
    const reason =
      "Nothing was changed. In a run of your own, the agents would now suggest another rule, using your comment.";
    return [decided, { ...next(), step: "approve", type: "ended", payload: { outcome: "stopped", reason } }];
  }
  return [
    decided,
    { ...next(), step: "apply", type: "applied", payload: { change_id } },
    { ...next(), step: "verify", type: "verified", payload: run.after_approval },
    { ...next(), step: "verify", type: "ended", payload: { outcome: "applied", reason: "The rule is in force." } },
  ];
}
