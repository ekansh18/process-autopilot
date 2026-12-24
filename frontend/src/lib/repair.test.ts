import assert from "node:assert/strict";
import test from "node:test";
import { limitInWords, tellRepair } from "./repair.ts";
import type { RunEvent } from "./types.ts";

const events = (...list: [string, object][]) => list.map(([type, payload], i) => ({ seq: i + 1, time: "", step: "", type, payload })) as unknown as RunEvent[];

test("the repair agent's steps become one short account", () => {
  const read: [string, object] = ["limits_read", { understood: [{ words: "be fair", limit: null }] }];
  const asked: [string, object] = ["approval_requested", { change_id: "x", rules: [], explanation: "Because." }];
  const waiting = tellRepair(events(read, ["rules_tested", {}], ["rules_tested", {}], asked));
  assert.equal(waiting.tests, 2);
  assert.equal(waiting.pending?.change_id, "x");
  const over = tellRepair(events(read, asked, ["decided", {}], ["applied", {}], ["verified", {}], ["ended", { outcome: "applied", reason: "" }]));
  assert.equal(over.pending, undefined);
  assert.ok(over.applied);
  assert.equal(over.outcome, "applied");
  const twice = tellRepair(events(read, asked, ["decided", {}], read));
  assert.equal(twice.understood.length, 2, "limits from a comment are added");
});

test("limits read like sentences", () => {
  assert.equal(limitInWords({ type: "approver_unavailable", approver: "Approver D" }), "No rule gives work to Approver D");
  assert.equal(limitInWords({ type: "leave_alone", group: { priority: "rush", channel: "portal" } }), "No rule touches these orders: Priority: rush, Channel: portal");
  assert.equal(limitInWords({ type: "most_invoices_held", invoices: 1 }), "At most 1 invoice held for a check by hand");
  assert.equal(limitInWords({ type: "most_added_days", days: 0 }), "Payments don't take longer on average, for all orders");
  assert.equal(limitInWords({ type: "most_added_days", days: 1.5, group: { priority: "rush" } }), "Payments take at most 1.5 days longer on average, for Priority: rush");
});
