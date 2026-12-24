// Rules a person tests in the purchasing examples: a first suggestion, and what a test showed.
import type { Change, Effects, Group } from "./types.ts";
import { plain, problemName } from "./words.ts";

export const RULE_KINDS: [type: Change["type"], text: string][] = [
  ["require_goods_receipt", "Pay only after the goods have arrived"],
  ["enable_duplicate_check", "Block invoices that were already received"],
  ["reassign_approvers", "Change who approves invoices"],
];

export const newRule = (type: Change["type"], approvers: Record<string, string[]>, scope: Group = {}): Change =>
  type === "reassign_approvers"
    ? { type, amount_band: "high", approvers: approvers.high ?? [] }
    : { type, scope };

/** The rule that follows directly from a problem and its group. A starting point, not the best one. */
export function firstRule(problem: string | undefined, where: Group, approvers: Record<string, string[]>): Change {
  if (problem === "duplicate_payment") return newRule("enable_duplicate_check", approvers, where);
  if (problem !== "late_payment") return newRule("require_goods_receipt", approvers, problem ? where : {});
  const band = where.amount_band ?? "high";
  const all = approvers[band] ?? [];
  const others = all.filter((name) => name !== where.approver);
  return { type: "reassign_approvers", amount_band: band, approvers: others.length ? others : all };
}

/** A rule is complete when at least one approver is left. */
export const isComplete = (rule: Change) => rule.type !== "reassign_approvers" || rule.approvers.length > 0;

const signed = (value: number, digits = 0) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(digits)}`;

/** Approvers who get clearly more work, the most overloaded first. */
export const overloaded = (effects: Effects) =>
  Object.entries(effects.work)
    .filter(([, w]) => w.after > 1.25 * w.before)
    .sort(([, a], [, b]) => b.after / b.before - a.after / a.before)
    .map(([name, w]) => ({ name, more: Math.round((100 * w.after) / w.before - 100) }));

/** The columns of the table of tests, the chosen problem first. */
export function effectRows(effects: Effects, problem?: string): { name: string; value: string }[] {
  const problems = Object.keys(effects.problems).sort((a, b) => Number(b === problem) - Number(a === problem));
  const days = effects.days_to_pay;
  return [
    ...problems.map((p) => ({
      name: problemName(p),
      value: `${effects.problems[p]!.before} → ${effects.problems[p]!.after}`,
    })),
    { name: "Average days to pay", value: signed(days.after - days.before, 1) },
    { name: "Orders without a problem that are now paid later", value: String(effects.honest_orders_slowed) },
    { name: "Invoices held for a check by hand", value: String(effects.invoices_held) },
    {
      name: "Too much work for",
      value: overloaded(effects).map((o) => `${plain(o.name)} (+${o.more}%)`).join(", ") || "Nobody",
    },
  ];
}
