export type Group = Record<string, string>;

export interface Finding {
  conclusion: "root_cause" | "allowed" | "no_single_cause";
  problem?: string;
  cause: Group;
  summary: string;
  claims: { statement: string; evidence_ids: string[] }[];
}

export type Change =
  | { type: "require_goods_receipt" | "enable_duplicate_check"; scope: Group }
  | { type: "reassign_approvers"; amount_band: string; approvers: string[] };

interface Shift {
  before: number;
  after: number;
}

/** What a set of rules does in the simulator, over the same six months. */
export interface Effects {
  orders: number;
  problems: Record<string, Shift>;
  days_to_pay: Shift;
  honest_orders_slowed: number;
  invoices_held: number;
  work: Record<string, Shift>;
}

export interface RuleTest {
  id: string;
  rules: Change[];
  by: "you" | "search" | "agent";
  effects: Effects;
}

export interface RuleState {
  choices: { groups: Record<string, string[]>; approvers: Record<string, string[]>; most_rules: number };
  tests: RuleTest[];
  /** The set in force. */
  applied: string | null;
  next_period: Effects | null;
}

/** Counts per problem, plus `orders` and `mean_days_to_pay`. */
export type Measure = Record<string, number>;

export interface Evidence {
  evidence_id: string;
  tool: string;
  args: Record<string, unknown>;
  data: any;
}

export interface Flow {
  from: string;
  to: string;
  count: number;
  median_days: number;
}

export interface ProcessMap {
  orders: number;
  activities: { activity: string; count: number }[];
  flows: Flow[];
  flows_not_shown: number;
}

export interface ProblemCount {
  problem: string;
  orders: number;
  rate: number;
  amount?: number;
}

/** What a person counts as a problem in their own log. */
export type Check =
  | { kind: "missing" | "present" | "repeated"; step: string }
  | { kind: "skipped"; step: string; needs: string; or_needs?: string | null }
  | { kind: "slow"; start: string; end: string; days: number };

export interface LogEntry {
  id: string;
  name: string;
  kind: "upload" | "purchasing" | "claims";
  cases: number;
}

/** `title` and `check` are there for the person's own checks only. */
export interface Problem extends ProblemCount {
  meaning: string;
  title?: string;
  check?: Check;
}

export interface Log {
  id: string;
  name: string;
  kind: LogEntry["kind"];
  description: {
    orders: number;
    events: number;
    first_event: string;
    last_event: string;
    activities: Record<string, number>;
    dimensions: Record<string, string[]>;
    model?: { cases_that_follow_it: number; steps_only_in_the_log: string[]; steps_only_in_the_model: string[] };
  };
  problems: Problem[];
  process_map: ProcessMap;
  warnings: string[];
  not_used: Group;
  object_types: string[];
  /** Attributes that can be compared. The chosen ones are the keys of `description.dimensions`. */
  comparable: string[];
  can_investigate: boolean;
  can_add_checks: boolean;
  cases_with_note: number;
}

interface Page<Row> {
  total: number;
  page: number;
  pages: number;
  rows: Row[];
}

export interface CaseRow {
  case: string;
  started: string;
  days: number | null;
  amount: number | null;
  attributes: Record<string, string | null>;
  note: string | null;
  problems: string[];
}

export type CasePage = Page<CaseRow>;
export type StepPage = Page<{ case: string; activity: string; time: string }>;

export interface Timeline {
  order: string;
  events: { time: string; activity: string; approver?: string }[];
  events_not_shown?: number;
}

/** One group against all other cases. */
export interface Facts {
  group: Group;
  orders: number;
  violations: number;
  rate: number;
  others: number;
  others_violations: number;
  others_rate: number;
  share_of_violations: number;
  could_be_chance: boolean;
  small_sample: boolean;
  fewer_if_like_others: number;
}

export interface Standout {
  problem: string;
  orders: number;
  violations: number;
  groups_compared: number;
  found: Facts[];
}

export interface GroupFacts extends Facts {
  notes: { orders: number; orders_with_note: number; notes: { note: string; orders: number }[]; notes_not_shown: number };
}

export interface Comparison {
  orders: number;
  violations: number;
  rate: number;
  groups: (Record<string, unknown> & {
    orders: number;
    violations: number;
    rate: number;
    could_be_chance: boolean;
    small_sample: boolean;
  })[];
  groups_not_shown: number;
}

interface Payloads {
  detected: { orders: number; problems: ProblemCount[]; process_map: ProcessMap; model: string };
  evidence: Evidence;
  tool_failed: { tool: string; args: Record<string, unknown> };
  finding: { finding: Finding };
  evidence_confirmed: object;
  evidence_rejected: { problems: string[] };
  verdict: { agrees: boolean; reason: string; missing_check?: string };
  designed: { change: Change; rationale: string };
  tried: { trial: { before: Measure; after: Measure } };
  approval_requested: { change: Change; change_id: string; rationale: string };
  decided: { change_id: string; approved: boolean; comment: string };
  applied: { change_id: string };
  verified: { this_period: Measure; next_period: Measure };
  ended: { outcome: string; reason: string };
  failed: { reason: string };
}

export type RunEvent = {
  [T in keyof Payloads]: { seq: number; time: string; step: string; type: T; payload: Payloads[T] };
}[keyof Payloads];

export type EventOf<T extends keyof Payloads> = Extract<RunEvent, { type: T }>;

export type Status = "running" | "waiting" | "finished" | "failed" | "interrupted";

export interface Truth {
  id: string;
  level: "basic" | "hard";
  tests: string;
  conclusion: Finding["conclusion"];
  problem: string | null;
  cause: Group;
}

export interface Recording {
  id: string;
  model: string;
  truth: Truth;
  correct: boolean;
  events: RunEvent[];
  after_approval?: { this_period: Measure; next_period: Measure };
}

export interface Score {
  correct: boolean;
  false_alarm: boolean | null;
  fix_works: boolean | null;
  seconds: number;
  requests: number;
}

export interface Results {
  model: string;
  scenarios: (Truth & { systems: Record<"agents" | "rules" | "single-prompt", Score> })[];
}
