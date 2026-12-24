import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { layout } from "./map.ts";
import { afterDecision, stages, statusOf, tell } from "./story.ts";
import type { Recording, Results } from "./types.ts";
import { changeInWords, conclusionTitle, question } from "./words.ts";

const DEMO = new URL("../../public/demo/", import.meta.url);
const read = (path: string) => JSON.parse(readFileSync(new URL(path, DEMO), "utf8"));
const runs: Recording[] = readdirSync(new URL("runs/", DEMO)).map((f) => read(`runs/${f}`));
const results: Results = read("results.json");

test("there is a recording for every published scenario, with the same verdict", () => {
  assert.equal(runs.length, 22);
  for (const s of results.scenarios) {
    assert.equal(runs.find((r) => r.id === s.id)?.correct, s.systems.agents.correct, s.id);
  }
  assert.equal(results.scenarios.filter((s) => s.systems.agents.correct).length, 21);
});

test("every recording can be told, and stops for a decision or an ending", () => {
  for (const run of runs) {
    const story = tell(run.events);
    assert.ok(story.detected && story.finding, run.id);
    assert.ok(story.pending || story.outcome, run.id);
    const shown = story.steps.map((s) => (s.kind === "event" ? conclusionTitle(story.finding!) : s.asked.map(question).join()));
    assert.ok(!/undefined|\[object|_/.test(shown.join()), `${run.id}: ${shown.join("\n")}`);
  }
});

test("every cited evidence can be opened, or belongs to the first overview", () => {
  for (const run of runs) {
    const { evidence, finding } = tell(run.events);
    for (const id of finding!.claims.flatMap((c) => c.evidence_ids)) {
      assert.ok(evidence.has(id) || ["E1", "E3"].includes(id), `${run.id} ${id}`);
    }
  }
});

test("approving a recording applies the fix once and shows the next period", () => {
  const run = runs.find((r) => r.id === "h19")!;
  const story = tell([...run.events, ...afterDecision(run, true, "")]);
  assert.equal(story.pending, undefined);
  assert.equal(story.outcome, "applied");
  assert.equal(story.comparison?.kind, "real");
  assert.ok(story.comparison!.after.paid_before_receipt! < story.comparison!.before.paid_before_receipt!);
});

test("rejecting a recording applies nothing", () => {
  const run = runs.find((r) => r.id === "h19")!;
  const added = afterDecision(run, false, "Too strict");
  assert.deepEqual(added.map((e) => e.type), ["decided", "ended"]);
  assert.equal(tell([...run.events, ...added]).comparison?.kind, "trial");
});

test("the status follows the last event", () => {
  const { events } = runs.find((r) => r.id === "h19")!;
  assert.equal(statusOf(events, false), "waiting");
  assert.equal(statusOf(events.slice(0, 5), false), "running");
  assert.equal(statusOf(events.slice(0, 5), true), "interrupted");
});

test("the map keeps its boxes in place and marks the problem", () => {
  const map = tell(runs.find((r) => r.id === "h19")!.events).detected!.process_map;
  const calm = layout(map, undefined, false);
  const marked = layout(map, "paid_before_receipt", false);
  const place = (l: typeof calm) => l.boxes.map((b) => [b.id, b.x, b.y]);
  assert.deepEqual(place(calm), place(marked));
  assert.deepEqual(marked.lines.filter((l) => l.marked).map((l) => l.id), ["Pay Invoice > Receive Goods"]);
  assert.equal(layout(map, undefined, true).hidden, 0);
  const y = Object.fromEntries(calm.boxes.map((b) => [b.id, b.y]));
  assert.ok(y["Create Order"]! < y["Send Order"]! && y["Send Order"]! < y["Pay Invoice"]!);
});

test("fixes are described in plain words", () => {
  assert.equal(
    changeInWords({ type: "reassign_approvers", amount_band: "low", approvers: ["Approver A", "Approver C"] }),
    "Let Approver A and Approver C approve invoices under 1,000",
  );
});

const inShort = (list: ReturnType<typeof stages>) => list.map((s) => `${s.id} ${s.state}`).join(", ");

test("the agents' route follows a run up to the decision and past it", () => {
  const run = runs.find((r) => r.id === "h19")!;
  const show = (events: Recording["events"]) => inShort(stages(events, statusOf(events, false), true));
  const until = (type: string) => run.events.slice(0, run.events.findIndex((e) => e.type === type) + 1);
  assert.equal(show(until("detected")), "log done, ask now, check todo, critic todo, fix todo, trial todo, you todo, after todo");
  assert.equal(show(until("evidence_rejected")), "log done, ask now, check todo, critic todo, fix todo, trial todo, you todo, after todo");
  assert.equal(show(until("verdict")), "log done, ask done, check done, critic done, fix now, trial todo, you todo, after todo");
  assert.equal(show(run.events), "log done, ask done, check done, critic done, fix done, trial done, you now, after todo");
  assert.ok(!/now|todo|skipped/.test(show([...run.events, ...afterDecision(run, true, "")])));
  assert.match(show([...run.events, ...afterDecision(run, false, "")]), /you done, after skipped$/);
});

test("the agents' route skips the fix when there is nothing to fix", () => {
  const { events } = runs.find((r) => r.id === "h11")!;
  assert.match(inShort(stages(events, statusOf(events, true), true)), /critic done, fix skipped, trial skipped, you skipped, after skipped$/);
  assert.match(inShort(stages(events, statusOf(events, true), false)), /critic done$/); // your own log: no fixes at all
});

test("no recording ends with a stage still in progress, except a decision", () => {
  for (const run of runs) {
    const now = stages(run.events, statusOf(run.events, true), true).filter((s) => s.state === "now");
    assert.deepEqual(now.map((s) => s.id), tell(run.events).pending ? ["you"] : [], run.id);
  }
});

test("the usual route on the map is what more than half of the cases do", () => {
  const map = tell(runs.find((r) => r.id === "h19")!.events).detected!.process_map;
  const usual = layout(map, undefined, true).lines.filter((l) => l.usual);
  assert.ok(usual.length > 0 && usual.every((l) => l.count > map.orders / 2));
  assert.ok(usual.some((l) => l.id === "Create Order > Approve Order"));
});
