import { Play } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EnginePicker } from "../components/EnginePicker.tsx";
import { Hero } from "../components/Hero.tsx";
import { RunView } from "../components/RunView.tsx";
import { api, type RunSummary, type ServerStatus } from "../lib/api.ts";
import type { Truth } from "../lib/types.ts";
import { useRun } from "../lib/useRun.ts";
import { outcomeName } from "../lib/words.ts";

const STATUS = { running: "Running", waiting: "Needs your decision", failed: "Stopped", interrupted: "Cut off", finished: "" };

export function Live({ id, server }: { id?: string; server: ServerStatus }) {
  const [scenarios, setScenarios] = useState<{ id: string; level: string }[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [scenario, setScenario] = useState("s01");
  const [engine, setEngine] = useState<"ai" | "rules">("rules");
  const [error, setError] = useState<string>();
  const { events, status } = useRun(id);
  const [truth, setTruth] = useState<Truth>();
  const source = id?.split("-")[0];

  const refresh = useCallback(() => {
    api.runs().then((all) => setRuns(all.filter((r) => r.source.startsWith("s"))), (e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    api.scenarios().then(setScenarios, (e: Error) => setError(e.message));
  }, []);
  useEffect(refresh, [refresh, id, status]);
  useEffect(() => setTruth(undefined), [id]);

  const start = async () => {
    setError(undefined);
    try {
      location.hash = `#/live/${(await api.start(scenario, engine)).id}`;
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <Hero title="Run the agents now">
        <p>Each practice scenario is a different simulated company log. Its hidden answer is shown only when you ask for it.</p>
      </Hero>
      <div className="wrap">
        <form className="card starter" onSubmit={(e) => { e.preventDefault(); void start(); }}>
          <label>
            Scenario
            <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
              {scenarios.map((s) => <option key={s.id} value={s.id}>{s.id} ({s.level})</option>)}
            </select>
          </label>
          <EnginePicker engine={engine} onChange={setEngine} server={server} />
          <button className="primary"><Play size={16} aria-hidden="true" />Start</button>
        </form>
        {error && <p className="card error" role="alert">{error}</p>}
        {id && (
          <RunView
            key={id} events={events} status={status} truth={truth}
            onDecide={(change, approved, comment) => api.decide(id, change, approved, comment).then(() => undefined)}
            controls={
              status === "finished" && !truth ? (
                <button type="button" className="quiet" onClick={() => api.answer(source!).then(setTruth, (e: Error) => setError(e.message))}>
                  Show the right answer
                </button>
              ) : status === "interrupted" ? <span className="hint">This run was cut off. Start a new one.</span> : undefined
            }
          />
        )}
        {runs.length > 0 && (
          <section className="card">
            <h2>Runs on this computer</h2>
            <ul className="run-list">
              {runs.slice(0, 12).map((r) => (r.id === id && events.length ? { ...r, status } : r)).map((r) => (
                <li key={r.id}>
                  <a href={`#/live/${r.id}`} aria-current={r.id === id ? "page" : undefined}>
                    <strong>{r.source}</strong>
                    <span>{r.engine === "ai" ? "AI" : "Rules"}</span>
                    <span className={r.status === "waiting" ? "needs" : undefined}>{r.outcome ? outcomeName(r.outcome) : STATUS[r.status]}</span>
                    <time>{r.started && new Date(r.started).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</time>
                  </a>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}
