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
