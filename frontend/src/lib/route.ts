// The address of a page. It holds what is being looked at, so Back, reload and links work.
import type { Group } from "./types.ts";

export const PAGES = ["home", "own", "examples", "recorded", "results", "log"] as const;
export const STEPS = ["look", "problem", "cause", "report", "rule"] as const;

export type Page = (typeof PAGES)[number];
export type StepName = (typeof STEPS)[number];

export interface Route {
  page: Page;
  id?: string;
  step: StepName;
  problem?: string;
  where: Group;
}

const isOne = <T extends string>(list: readonly T[], text: string | undefined): text is T =>
  (list as readonly (string | undefined)[]).includes(text);

export function readRoute(hash: string): Route {
  const [path = "", query = ""] = hash.replace(/^#\/?/, "").split("?");
  let [page, id, step] = path.split("/").map(safeDecode);
  if (page === "live") [page, id, step] = ["examples", undefined, undefined]; // an old address
  const params = new URLSearchParams(query);
  const known = isOne(PAGES, page) && (page !== "log" || id) ? page : "home";
  return {
    page: known,
    id: id || undefined,
    step: isOne(STEPS, step) ? step : "look",
    problem: params.get("problem") || undefined,
    where: readGroup(params.get("where")),
  };
}

export function logAddress(id: string, step: StepName, problem?: string, where: Group = {}): string {
  const params = new URLSearchParams();
  if (problem) params.set("problem", problem);
  if (Object.keys(where).length) params.set("where", JSON.stringify(where));
  const query = params.toString();
  return `#/log/${encodeURIComponent(id)}/${step}${query && `?${query}`}`;
}

function readGroup(text: string | null): Group {
  try {
    const value: unknown = JSON.parse(text ?? "{}");
    if (value && typeof value === "object" && !Array.isArray(value)) {
      return Object.fromEntries(Object.entries(value).filter((e): e is [string, string] => typeof e[1] === "string"));
    }
  } catch {
    // Someone changed the address by hand. Show everything instead.
  }
  return {};
}

function safeDecode(text: string): string {
  try {
    return decodeURIComponent(text);
  } catch {
    return "";
  }
}
