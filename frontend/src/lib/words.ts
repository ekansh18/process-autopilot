// Everything the page says about data, in plain words.
import type { Change, Evidence, Finding, Group } from "./types.ts";

const PROBLEMS: Record<string, string> = {
  paid_before_receipt: "Paid before goods arrived",
  duplicate_payment: "Paid twice",
  late_payment: "Paid late",
  off_model: "Did not follow the model",
  repeated_step: "Repeated a step",
  slow_case: "Took over twice the usual time",
};

const TOOLS: Record<string, string> = {
  describe_log: "What is in the log?",
  get_policy: "Which rules are in force?",
  list_deviations: "How often does each problem happen?",
  get_process_map: "Which step follows which?",
};

const BANDS: Record<string, string> = {
  low: "under 1,000",
  mid: "1,000 to 10,000",
  high: "10,000 or more",
};

export const problemName = (problem: string | null | undefined) =>
  problem ? (PROBLEMS[problem] ?? sentence(problem)) : "No problem";

export const sentence = (name: string) => {
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** {supplier: "X", priority: "rush"} becomes "X, rush priority". */
export function groupName(group: Group): string {
  const parts = Object.entries(group).map(([key, value]) => {
    if (key === "amount_band" && value in BANDS) return `${value} amounts`;
    if (key === "priority") return `${value} priority`;
    if (key === "channel") return `by ${value === "edi" ? "EDI" : value}`;
    return value;
  });
  return parts.join(", ") || "all orders";
}

export function changeInWords(change: Change): string {
  switch (change.type) {
    case "require_goods_receipt":
      return `Pay only after the goods have arrived, for ${groupName(change.scope)}`;
    case "enable_duplicate_check":
      return `Block invoices that were already received, for ${groupName(change.scope)}`;
    case "reassign_approvers":
      return `Let ${list(change.approvers)} approve invoices ${BANDS[change.amount_band]}`;
  }
}

export function question(evidence: Pick<Evidence, "tool" | "args">): string {
  const { tool, args } = evidence;
  const where = (args.where ?? {}) as Group;
  const inside = Object.keys(where).length ? ` within ${groupName(where)}` : "";
  const problem = problemName(args.problem as string).toLowerCase();
  switch (tool) {
    case "compare_groups":
      return `${sentence(problem)}: compare ${list((args.dimensions as string[]).map(plain))}${inside}`;
    case "narrow_down":
      return `${sentence(problem)}: what stands out inside ${groupName(where)}?`;
    case "read_notes":
      return `${sentence(problem)}: what do the notes say${inside}?`;
    case "get_case_timeline":
      return `What happened to ${args.order_id}?`;
    default:
      return (TOOLS[tool] ?? sentence(tool)) + (inside && ` (${inside.trim()})`);
  }
}

export function conclusionTitle(finding: Pick<Finding, "conclusion" | "problem" | "cause">): string {
  if (finding.conclusion === "no_single_cause") return "No single cause";
  const group = `${problemName(finding.problem)}: ${groupName(finding.cause)}`;
  return finding.conclusion === "allowed" ? `Agreed, not a problem. ${group}` : group;
}

const OUTCOMES: Record<string, string> = {
  applied: "Fix applied",
  rejected: "Both proposals were rejected",
  explained: "Explained",
  allowed: "Nothing to fix",
  no_single_cause: "Nothing to fix",
  inconclusive: "No conclusion",
  stopped: "Rejected",
};

export const outcomeName = (outcome: string) => OUTCOMES[outcome] ?? sentence(outcome);

export const percent = (rate: number) =>
  `${(rate * 100).toFixed(rate > 0 && rate < 0.1 ? 1 : 0)}%`;

export const number = (value: number) => value.toLocaleString("en-US");

export const plain = (name: string) => name.replaceAll("_", " ");

function list(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}
