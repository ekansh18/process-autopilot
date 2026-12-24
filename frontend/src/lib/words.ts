// Everything the page says about data, in plain words.
import type { Change, Check, Evidence, Finding, Group, Problem } from "./types.ts";

const PROBLEMS: Record<string, string> = {
  paid_before_receipt: "Paid before the goods arrived",
  duplicate_payment: "Paid twice",
  late_payment: "Paid late",
  off_model: "Did not follow the model",
  repeated_step: "Repeated a step",
  slow_case: "Took over twice the usual time",
};

/** The three problems of the purchasing examples: what happens, and why anyone should care. */
export const EXPLAINED: Record<string, { what: string; why: string; money: string }> = {
  paid_before_receipt: {
    what: "An invoice was paid, and the goods arrived later.",
    why: "If the goods never come, or come damaged, the money is already gone.",
    money: "paid too early",
  },
  duplicate_payment: {
    what: "The same invoice was received and paid twice.",
    why: "The supplier has to send the money back, if anyone notices.",
    money: "paid a second time",
  },
  late_payment: {
    what: "An invoice was paid after its due date.",
    why: "It can cost late fees, lost discounts and the goodwill of the supplier.",
    money: "paid late",
  },
};

/** Attributes of the purchasing examples whose names do not explain themselves. */
export const FIELD_HELP: Record<string, string> = {
  amount_band: "How large the order is: low is under 1,000, mid is 1,000 to 10,000, high is 10,000 or more.",
  channel: "How the invoice came in: by email, through the supplier portal, or by EDI, a direct link between two computers.",
  approver: "The person who approved the invoice before it was paid.",
  priority: "Rush orders were marked as urgent.",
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

/** A person's own check is called what they wrote. */
export const titleOf = (problem: Problem) => problem.title ?? problemName(problem.problem);

/** The kinds of checks a person can add, as the start of a sentence. */
export const CHECK_KINDS: [kind: Check["kind"], text: string][] = [
  ["skipped", "A step happens without another one before it"],
  ["missing", "A step never happens"],
  ["present", "A step happens"],
  ["repeated", "A step happens more than once"],
  ["slow", "It takes too long from one step to another"],
];

/** {product: "Travel"} becomes "Product: Travel". Works for any log. */
export const groupTitle = (group: Group) =>
  Object.entries(group).map(([key, value]) => `${sentence(key)}: ${value}`).join(", ") || "All cases";

export const cases = (count: number) => `${number(count)} ${count === 1 ? "case" : "cases"}`;

export const day = (time: string) =>
  new Date(`${time.slice(0, 10)}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export const sentence = (name: string) => {
  const text = name.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/** The agents sometimes write field names, such as paid_before_receipt. Shows them as words. */
export const readable = (text: string) =>
  text.replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, (name) => (PROBLEMS[name] ?? plain(name.replace(/^check_/, ""))).toLowerCase());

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
  const scope = change.type === "reassign_approvers" ? {} : change.scope;
  const only = Object.keys(scope).every((key) => key === "channel") && scope.channel ? `orders ${groupName(scope)}` : groupName(scope);
  switch (change.type) {
    case "require_goods_receipt":
      return `Pay only after the goods have arrived, for ${only}`;
    case "enable_duplicate_check":
      return `Block invoices that were already received, for ${only}`;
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
  if (finding.conclusion === "no_single_cause") return "No group stands out. This looks like chance";
  const group = `${problemName(finding.problem)}: ${groupName(finding.cause)}`;
  return finding.conclusion === "allowed" ? `Explained by the notes, so not a problem. ${group}` : group;
}

const OUTCOMES: Record<string, string> = {
  applied: "The rule is in force",
  rejected: "Both rules were rejected",
  explained: "Done",
  allowed: "Nothing to change",
  no_single_cause: "Nothing to change",
  inconclusive: "No answer they could back up",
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
