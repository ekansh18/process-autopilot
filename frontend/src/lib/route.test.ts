import assert from "node:assert/strict";
import test from "node:test";
import { blocks } from "./markdown.ts";
import { logAddress, readRoute } from "./route.ts";
import { cases, conclusionTitle, EXPLAINED, groupTitle, problemName, readable } from "./words.ts";

test("an address keeps the log, the step, the problem and the filter", () => {
  const where = { "cost centre & team": "50% / a=b?", region: "Köln" };
  const address = logAddress("u12/3", "cause", "check_a", where);
  assert.deepEqual(readRoute(address), { page: "log", id: "u12/3", step: "cause", problem: "check_a", where });
  assert.equal(logAddress("s01", "look"), "#/log/s01/look");
  assert.equal(readRoute(logAddress("s01", "rule")).step, "rule");
});

test("unknown, old and damaged addresses still open a page", () => {
  assert.equal(readRoute("").page, "home");
  assert.equal(readRoute("#/nonsense/x").page, "home");
  assert.equal(readRoute("#/log").page, "home");
  assert.equal(readRoute("#/live/s01-ai-1").page, "examples");
  assert.equal(readRoute("#/log/s01/elsewhere").step, "look");
  assert.equal(readRoute("#/recorded/h19").id, "h19");
  for (const where of ["{", "[1]", "null", "%7B", '"x"']) assert.deepEqual(readRoute(`#/log/s01/cause?where=${where}`).where, {});
  assert.deepEqual(readRoute(`#/log/s01/cause?where=${encodeURIComponent('{"a":1,"b":"x"}')}`).where, { b: "x" });
  assert.equal(readRoute("#/log/%E0%A4%A").page, "home");
});

test("the report on the page is the report in the file", () => {
  const text = "# A \\*star\\*\n\n**The problem:** x\\_y 5.\n\n- one\n- two\n\n| Group | Cases |\n|---|---:|\n| a\\|b | 5 |\n| c | 6 |\n";
  assert.deepEqual(blocks(text), [
    { kind: "heading", level: 1, text: "A *star*" },
    { kind: "text", text: "The problem: x_y 5." },
    { kind: "list", items: ["one", "two"] },
    { kind: "table", head: ["Group", "Cases"], rows: [["a|b", "5"], ["c", "6"]] },
  ]);
});

test("groups, counts and problems read like sentences", () => {
  assert.equal(groupTitle({ amount_band: "high", supplier: "Orchard Tools" }), "Amount band: high, Supplier: Orchard Tools");
  assert.equal(groupTitle({}), "All cases");
  assert.equal(readable("45 late_payment cases, mostly amount_band high (E12)"), "45 paid late cases, mostly amount band high (E12)");
  assert.equal(cases(1), "1 case");
  assert.equal(cases(1200), "1,200 cases");
  assert.equal(conclusionTitle({ conclusion: "no_single_cause", problem: undefined, cause: {} }), "No group stands out. This looks like chance");
  for (const problem of Object.keys(EXPLAINED)) assert.notEqual(problemName(problem), problem);
});
