import type { Found } from "./repair.ts";
import type {
  CasePage, Change, Check, Comparison, Group, GroupFacts, Log, LogEntry, ProcessMap, RuleState, RunEvent, Standout, Status, StepPage,
  Timeline, Truth,
} from "./types.ts";

export interface ServerStatus {
  ai: boolean;
  model: string | null;
  /** The address data is sent to, for example chat.kiconnect.nrw. */
  service: string | null;
  reason: string | null;
}

export interface RunSummary {
  id: string;
  source: string;
  engine: "ai" | "rules" | "repair";
  problem: string | null;
  status: Status;
  outcome: string | null;
  started: string | null;
}

/** `columns` is set when a person has to say which column is which. */
export class ApiError extends Error {
  status: number;
  columns?: string[];
  guess?: Record<string, string | null>;

  constructor(status: number, body: { detail?: unknown; columns?: string[]; guess?: Record<string, string | null> }) {
    super(typeof body.detail === "string" ? body.detail : "The server did not accept this request.");
    this.status = status;
    this.columns = body.columns;
    this.guess = body.guess;
  }
}

const NO_ANSWER = "The server does not answer. Is it still running?";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(0, { detail: NO_ANSWER });
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok || body === null) throw new ApiError(response.status, body ?? {});
  return body;
}

const post = (body: object, method = "POST"): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** Where a log lives on the server, with the question asked about it. */
export function logPath(id: string, what = "", ask: { where?: Group } & Record<string, unknown> = {}): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(ask)) {
    if (value === undefined) continue;
    params.set(name, typeof value === "object" ? JSON.stringify(value) : String(value));
  }
  const query = params.toString();
  return `/logs/${encodeURIComponent(id)}${what && `/${what}`}${query && `?${query}`}`;
}

/** For links that download a file. */
export const fileAddress = (id: string, what: string, ask = {}) => `/api${logPath(id, what, ask)}`;

export const api = {
  status: () => call<ServerStatus>("/status"),
  answer: (id: string) => call<Truth>(`/scenarios/${encodeURIComponent(id)}/answer`),
  runs: () => call<RunSummary[]>("/runs"),
  start: (source: string, engine: "ai" | "rules", problem?: string) =>
    call<RunSummary>("/runs", post({ source, engine, problem })),
  decide: (id: string, change_id: string, approved: boolean, comment: string) =>
    call<RunSummary>(`/runs/${id}/decision`, post({ change_id, approved, comment })),

  logs: () => call<LogEntry[]>("/logs"),
  upload: (form: FormData) => call<Log>("/logs", { method: "POST", body: form }),
  forget: (id: string) => call<void>(logPath(id), { method: "DELETE" }),
  log: (id: string) => call<Log>(logPath(id)),
  compareBy: (id: string, compare_by: string[]) => call<Log>(logPath(id, "attributes"), post({ compare_by }, "PUT")),
  preview: (id: string, check: Check) =>
    call<{ title: string; orders: number; of: number }>(logPath(id, "checks/preview"), post({ check })),
  addCheck: (id: string, check: Check) => call<{ problem: string; log: Log }>(logPath(id, "checks"), post({ check })),
  removeCheck: (id: string, problem: string) =>
    call<Log>(logPath(id, `checks/${encodeURIComponent(problem)}`), { method: "DELETE" }),
  cases: (id: string, where: Group, page: number, problem?: string) =>
    call<CasePage>(logPath(id, "cases", { where, page, problem })),
  oneCase: (id: string, name: string) => call<Timeline>(logPath(id, "case", { case: name })),
  steps: (id: string, page: number) => call<StepPage>(logPath(id, "steps", { page })),
  standout: (id: string, problem: string) => call<Standout>(logPath(id, "standout", { problem })),
  compare: (id: string, problem: string, by: string, where: Group) =>
    call<Comparison>(logPath(id, "compare", { problem, by, where })),
  group: (id: string, problem: string, where: Group) => call<GroupFacts>(logPath(id, "group", { problem, where })),
  map: (id: string, where: Group) => call<ProcessMap>(logPath(id, "map", { where })),
  rules: (id: string) => call<RuleState>(logPath(id, "rules")),
  testRules: (id: string, rules: Change[]) => call<RuleState & { id: string }>(logPath(id, "rules/tests"), post({ rules })),
  applyRules: (id: string, set: string) => call<RuleState>(logPath(id, "rules/apply"), post({ id: set })),
  searchRules: (id: string, problem: string, group: Group, limits: string) =>
    call<RuleState & Found>(logPath(id, "rules/search"), post({ problem, group, limits })),
  repair: (id: string, problem: string, group: Group, limits: string) =>
    call<RunSummary>(logPath(id, "rules/repair"), post({ problem, group, limits })),
  undoRules: (id: string) => call<RuleState>(logPath(id, "rules/undo"), post({})),
  restartRules: (id: string) => call<RuleState>(logPath(id, "rules/restart"), post({})),
  report: async (id: string, problem: string, where: Group) => {
    const response = await fetch(fileAddress(id, "report.md", { problem, where })).catch(() => undefined);
    if (response?.ok) return response.text();
    throw new ApiError(response?.status ?? 0, (await response?.json().catch(() => null)) ?? { detail: NO_ANSWER });
  },
};

/** Follows a run. Returns a function that stops following. */
export function follow(id: string, onEvent: (e: RunEvent) => void, onOver: () => void): () => void {
  const source = new EventSource(`/api/runs/${id}/events`); // reconnects and continues by itself
  source.onmessage = (message) => onEvent(JSON.parse(message.data));
  source.addEventListener("over", () => {
    source.close();
    onOver();
  });
  source.onerror = () => {
    if (source.readyState === EventSource.CLOSED) onOver();
  };
  return () => source.close();
}
