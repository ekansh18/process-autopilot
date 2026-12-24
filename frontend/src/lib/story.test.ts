import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { layout } from "./map.ts";
import { afterDecision, statusOf, tell } from "./story.ts";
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
