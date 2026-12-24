import { Check, UserRound } from "lucide-react";
import type { Stage } from "../lib/story.ts";

const SAID = { done: "done", now: "in progress", todo: "not yet", skipped: "not needed" };

/** The agents' own route: one stop per stage of a run. */
export function Rail({ stages }: { stages: Stage[] }) {
  const at = stages.findIndex((s) => s.state === "now");
  return (
    <div className="rail">
      <p className="rail-now" aria-hidden="true">
        {at < 0 ? "This run has ended" : <>Step {at + 1} of {stages.length}: <strong>{stages[at]!.name}</strong></>}
      </p>
      <ol aria-label="How far this run has come">
        {stages.map((s) => (
          <li key={s.id} className={`${s.state}${s.id === "you" ? " you" : ""}`} aria-current={s.state === "now" ? "step" : undefined}>
            <span className="stop" aria-hidden="true">
              {s.state === "done" ? <Check size={12} strokeWidth={3.5} /> : s.id === "you" ? <UserRound size={12} strokeWidth={2.6} /> : null}
            </span>
            <span className="name">{s.name}<span className="unseen">, {SAID[s.state]}</span></span>
          </li>
        ))}
      </ol>
    </div>
  );
}
