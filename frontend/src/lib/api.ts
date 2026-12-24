import type { Group, ProblemCount, ProcessMap, RunEvent, Status, Truth } from "./types.ts";

export interface ServerStatus {
  ai: boolean;
  model: string | null;
  reason: string | null;
}

export interface RunSummary {
  id: string;
  source: string;
  engine: "ai" | "rules";
  status: Status;
  outcome: string | null;
  started: string | null;
}

export interface ImportedLog {
  id: string;
  name: string;
  description: {
    orders: number;
    events: number;
    first_event: string;
    last_event: string;
    dimensions: Record<string, string[]>;
    model?: { cases_that_follow_it: number; steps_only_in_the_log: string[]; steps_only_in_the_model: string[] };
  };
  problems: ProblemCount[];
  process_map: ProcessMap;
  warnings: string[];
  not_used: Group;
  object_types: string[];
  can_investigate: boolean;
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

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(0, { detail: "The server does not answer. Is it still running?" });
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok || body === null) throw new ApiError(response.status, body ?? {});
  return body;
}

const post = (body: object): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  status: () => call<ServerStatus>("/status"),
  scenarios: () => call<{ id: string; level: string }[]>("/scenarios"),
  answer: (id: string) => call<Truth>(`/scenarios/${id}/answer`),
  runs: () => call<RunSummary[]>("/runs"),
  start: (source: string, engine: "ai" | "rules") => call<RunSummary>("/runs", post({ source, engine })),
  decide: (id: string, change_id: string, approved: boolean, comment: string) =>
    call<RunSummary>(`/runs/${id}/decision`, post({ change_id, approved, comment })),
  logs: () => call<ImportedLog[]>("/logs"),
  upload: (form: FormData) => call<ImportedLog>("/logs", { method: "POST", body: form }),
  forget: (id: string) => call<void>(`/logs/${id}`, { method: "DELETE" }),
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
