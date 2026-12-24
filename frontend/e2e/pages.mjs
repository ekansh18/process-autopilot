// Opens the built dashboard in a real browser and clicks through it.
//   node e2e/pages.mjs [folder for screenshots]
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL("..", import.meta.url));
process.env.PLAYWRIGHT_BROWSERS_PATH ??= join(here, ".browsers");
const { chromium } = await import("playwright");

const shots = process.argv[2];
const runs = mkdtempSync(join(tmpdir(), "autopilot-"));
const PORT = 8123;
const server = spawn(
  "uv", ["run", "--no-sync", "python", "-m", "autopilot.api", "--port", PORT, "--runs", runs],
  { cwd: join(here, ".."), stdio: "ignore", env: { ...process.env, AUTOPILOT_BASE_URL: "https://example.invalid", AUTOPILOT_ALLOW_OTHER_SERVICES: "no" } },
);
// A plain file server, like the public demo will have.
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
const files = createServer(async (request, response) => {
  const path = normalize(new URL(request.url, "http://x").pathname).replace(/^\/demo-site/, "");
  try {
    const body = await readFile(join(here, "dist", path === "/" ? "index.html" : path));
    response.writeHead(200, { "Content-Type": TYPES[extname(path)] ?? (path === "/" ? "text/html" : "application/octet-stream") }).end(body);
  } catch {
    response.writeHead(404).end();
  }
}).listen(PORT + 1);

const app = `http://localhost:${PORT}/`;
const still = `http://localhost:${PORT + 1}/demo-site/`;
const wide = { viewport: { width: 1440, height: 900 } };
// The separate graphics process does not start in some headless setups, and is not needed.
const browser = await chromium.launch({ args: ["--disable-gpu", "--in-process-gpu"] });

async function open(url, options = wide) {
  const page = await (await browser.newContext(options)).newPage();
  page.setDefaultTimeout(20_000);
  page.problems = [];
  page.on("pageerror", (e) => page.problems.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/status of (404|422)/.test(m.text()) && page.problems.push(m.text()));
  await page.goto(url);
  return page;
}
const shoot = async (page, name) => {
  if (!shots) return;
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(shots, `${name}.png`), fullPage: true });
};
const heading = (page, name) => page.getByRole("heading", { name, exact: true }).first().waitFor();
const click = (page, name) => page.getByRole("button", { name, exact: true }).click();
const linesOnMap = (page) => page.locator(".react-flow__edge").count();

const tests = {
  async "a recording without a server: evidence, approve, right answer"() {
    const page = await open(still);
    await click(page, "Skip ahead");
    await heading(page, "Your decision");
    await shoot(page, "decision");
    await page.locator(".claims .chip").nth(1).click();
    await page.getByRole("dialog").getByText("More than chance explains").first().waitFor();
    await shoot(page, "evidence");
    await page.keyboard.press("Escape");
    await click(page, "Approve this fix");
    await page.getByText("The agents were right.").waitFor();
    await heading(page, "After the fix");
    assert.ok((await linesOnMap(page)) > 8);
    await shoot(page, "approved");
    return page;
  },
  async "rejecting a recording changes nothing"() {
    const page = await open(still + "#/recorded/h14", { ...wide, reducedMotion: "reduce" });
    await click(page, "Reject");
    await page.getByText("Nothing was changed.").waitFor();
    await page.getByText("The agents were wrong.").waitFor();
    await heading(page, "Tried on a copy");
    return page;
  },
  async "without a server, live pages say so"() {
    const page = await open(still + "#/live");
    await heading(page, "This part runs on your own computer");
    return page;
  },
  async "the results lead to every recording"() {
    const page = await open(still + "#/results");
    await heading(page, "The agents found the right answer in 21 of 22 unseen cases");
    assert.equal(await page.locator(".matrix a").count(), 22);
    await shoot(page, "results");
    await page.getByRole("link", { name: "h16" }).click();
    await page.getByText("Scenario h16").waitFor();
    return page;
  },
  async "a live run in the dark: reject, approve, right answer"() {
    const page = await open(app + "#/live", { ...wide, colorScheme: "dark" });
    assert.ok(await page.getByRole("radio", { name: /AI agents/ }).isDisabled());
    await click(page, "Start");
    await heading(page, "Your decision");
    assert.ok((await linesOnMap(page)) > 8);
    await shoot(page, "live-dark");
    await page.getByLabel("Comment for the agents (optional)").fill("Is there another way?");
    await click(page, "Reject");
    await page.getByText("Is there another way?").waitFor();
    await click(page, "Approve this fix");
    await page.getByText("Fix applied", { exact: true }).first().waitFor();
    await click(page, "Show the right answer");
    await page.getByText("The agents were right.").waitFor();
    await page.reload();
    await page.getByText("Checked on the next period").waitFor();
    return page;
  },
  async "an own log: choose columns, investigate, remove"() {
    const page = await open(app + "#/own");
    await page.locator("input[type=file]").first().setInputFiles(join(here, "../examples/claims.csv"));
    await click(page, "Read the log");
    await page.getByLabel("Case (which order, claim or ticket)").selectOption("claim");
    await page.getByLabel("Time (when)").selectOption("finished");
    await click(page, "Read the log");
    await heading(page, "What was read");
    await click(page, "Remove this log");
    await click(page, "Use an example");
    await page.getByText("1,067 of 1,200 cases follow it.").waitFor();
    await shoot(page, "own-log");
    await click(page, "Find the cause");
    await heading(page, "Did not follow the model: Travel, by app");
    await shoot(page, "own-run");
    return page;
  },
  async "a file that is not a log gets an explanation"() {
    const page = await open(app + "#/own");
    await page.locator("input[type=file]").first().setInputFiles({ name: "x.xes", mimeType: "text/xml", buffer: Buffer.from("hello") });
    await click(page, "Read the log");
    await page.getByRole("alert").getByText("could not be read").waitFor();
    return page;
  },
  async "nothing is cut off on a phone"() {
    const page = await open(still, { viewport: { width: 375, height: 812 }, reducedMotion: "reduce" });
    for (const hash of ["#/recorded/h19", "#/results", "#/live"]) {
      await page.goto(still + hash);
      await page.waitForTimeout(300);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), hash);
    }
    await page.goto(still + "#/recorded/h19");
    await shoot(page, "phone");
    return page;
  },
};

let failed = 0;
try {
  for (let i = 0; ; i++) {
    if (await fetch(app + "api/status").then((r) => r.ok, () => false)) break;
    if (i > 100) throw new Error("The server did not start.");
    await new Promise((r) => setTimeout(r, 300));
  }
  // The own-log tests share one server memory, so they run after each other.
  const names = Object.keys(tests);
  const own = names.filter((n) => /own log|not a log/.test(n));
  const run = async (name) => {
    try {
      const page = await tests[name]();
      assert.deepEqual(page.problems, []);
      console.log("ok   ", name);
    } catch (error) {
      failed++;
      console.log("FAIL ", name, "\n", error.message.split("\n").slice(0, 8).join("\n"));
    }
  };
  await Promise.all([
    ...names.filter((n) => !own.includes(n)).map(run),
    (async () => { for (const name of own.reverse()) await run(name); })(),
  ]);
} finally {
  await browser.close();
  files.close();
  server.kill();
  rmSync(runs, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
