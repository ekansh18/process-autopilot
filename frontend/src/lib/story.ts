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
      "Nothing was changed. In a live run the agents would now propose a different fix, using your comment.";
    return [decided, { ...next(), step: "approve", type: "ended", payload: { outcome: "stopped", reason } }];
  }
  return [
    decided,
    { ...next(), step: "apply", type: "applied", payload: { change_id } },
    { ...next(), step: "verify", type: "verified", payload: run.after_approval },
    { ...next(), step: "verify", type: "ended", payload: { outcome: "applied", reason: "The fix is in force." } },
  ];
}
