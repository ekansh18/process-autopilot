// What the repair agent did, told from its events.
import type { Change, Group, RunEvent } from "./types.ts";
import { groupTitle, number } from "./words.ts";

export type Limit =
  | { type: "approver_unavailable"; approver: string }
  | { type: "leave_alone"; group: Group }
  | { type: "most_invoices_held"; invoices: number }
  | { type: "most_added_days"; days: number; group?: Group };

/** The person's words, and how they were understood. No limit means code can't check it. */
export interface Understood {
  words: string;
  limit: Limit | null;
}

/** What the search by code found. `found` is the test of the best set. */
export interface Found {
  understood: Understood[];
  found: string | null;
  tested: number;
}

export interface Repair {
  understood: Understood[];
  tests: number;
  /** Rules that wait for a decision. */
  pending?: { change_id: string; rules: Change[]; explanation: string };
  applied: boolean;
  outcome?: string;
  reason?: string;
  failed?: string;
}

/** Repair events have their own contents, so they are read here and nowhere else. */
export function tellRepair(events: RunEvent[]): Repair {
  const told: Repair = { understood: [], tests: 0, applied: false };
  for (const { type, payload } of events as { type: string; payload: any }[]) {
    if (type === "limits_read") told.understood = [...told.understood, ...payload.understood];
    if (type === "rules_tested") told.tests += 1;
    if (type === "approval_requested") told.pending = payload;
    if (type === "decided") told.pending = undefined;
    if (type === "applied") told.applied = true;
    if (type === "failed") told.failed = payload.reason;
    if (type === "ended") {
      told.outcome = payload.outcome;
      told.reason = payload.reason;
    }
  }
  return told;
}

const plural = (count: number, word: string) => (count === 1 ? word : `${word}s`);
const about = (group: Group = {}) => (Object.keys(group).length ? groupTitle(group) : "all orders");

export function limitInWords(limit: Limit): string {
  switch (limit.type) {
    case "approver_unavailable":
      return `No rule gives work to ${limit.approver}`;
    case "leave_alone":
      return `No rule touches these orders: ${about(limit.group)}`;
    case "most_invoices_held":
      return `At most ${number(limit.invoices)} ${plural(limit.invoices, "invoice")} held for a check by hand`;
    case "most_added_days":
      return limit.days === 0
        ? `Payments don't take longer on average, for ${about(limit.group)}`
        : `Payments take at most ${limit.days} ${plural(limit.days, "day")} longer on average, for ${about(limit.group)}`;
  }
}
