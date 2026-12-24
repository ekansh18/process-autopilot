import assert from "node:assert/strict";
import test from "node:test";
import { effectRows, firstRule, isComplete, newRule, overloaded } from "./rules.ts";
import type { Effects } from "./types.ts";
import { changeInWords } from "./words.ts";

const APPROVERS = { low: ["A", "B"], high: ["B", "C", "D"] };

test("the first rule follows from the problem and its group", () => {
  const where = { supplier: "X", channel: "email" };
  assert.deepEqual(firstRule("duplicate_payment", where, APPROVERS), { type: "enable_duplicate_check", scope: where });
  assert.deepEqual(firstRule("paid_before_receipt", where, APPROVERS), { type: "require_goods_receipt", scope: where });
  assert.deepEqual(firstRule("late_payment", { approver: "B", amount_band: "high" }, APPROVERS),
    { type: "reassign_approvers", amount_band: "high", approvers: ["C", "D"] });
  assert.deepEqual(firstRule(undefined, {}, APPROVERS), { type: "require_goods_receipt", scope: {} });
});

test("a rule without any approver can't be tested", () => {
  assert.equal(isComplete({ type: "reassign_approvers", amount_band: "low", approvers: [] }), false);
  assert.equal(isComplete(newRule("reassign_approvers", APPROVERS)), true);
});

test("a test is shown with its problem first and with who gets too much work", () => {
  const effects: Effects = {
    orders: 1500,
    problems: { paid_before_receipt: { before: 12, after: 12 }, late_payment: { before: 81, after: 59 } },
    days_to_pay: { before: 23.61, after: 23.5 },
    honest_orders_slowed: 143,
    invoices_held: 0,
    work: { A: { before: 400, after: 500 }, D: { before: 99, after: 146 } },
  };
  assert.deepEqual(overloaded(effects), [{ name: "D", more: 47 }]);
  const rows = effectRows(effects, "late_payment");
  assert.deepEqual(rows[0], { name: "Paid late", value: "81 → 59" });
  assert.deepEqual(rows.map((r) => r.value).slice(2), ["−0.1", "143", "0", "D (+47%)"]);
});

test("a rule reads like a sentence", () => {
  const rule = (scope: Record<string, string>) => changeInWords({ type: "enable_duplicate_check", scope });
  assert.equal(rule({ channel: "email" }), "Block invoices that were already received, for orders by email");
  assert.equal(rule({ supplier: "X", channel: "email" }), "Block invoices that were already received, for X, by email");
  assert.equal(rule({}), "Block invoices that were already received, for all orders");
});
