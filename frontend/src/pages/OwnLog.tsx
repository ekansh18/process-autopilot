import { FileSpreadsheet, FileUp, Play, Trash2, Workflow } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import exampleModel from "../../../examples/claims.bpmn?url";
import exampleLog from "../../../examples/claims.csv?url";
import { EnginePicker } from "../components/EnginePicker.tsx";
import { Hero } from "../components/Hero.tsx";
import { ProcessMap } from "../components/ProcessMap.tsx";
import { RunView } from "../components/RunView.tsx";
import { api, ApiError, type ImportedLog, type ServerStatus } from "../lib/api.ts";
import { useRun } from "../lib/useRun.ts";
import { number, percent, plain, problemName } from "../lib/words.ts";

const LOGS = ".xes,.gz,.csv,.json,.jsonocel,.xmlocel,.xml,.sqlite";
const ROLES = { case: "Case (which order, claim or ticket)", activity: "Step (what happened)", time: "Time (when)" };

export function OwnLog({ server }: { server: ServerStatus }) {
  const [log, setLog] = useState<ImportedLog>();
  useEffect(() => {
    api.logs().then((logs) => setLog(logs.at(-1)), () => undefined); // after reloading the page
  }, []);
  return log ? (
    <Investigate key={log.id} log={log} server={server} onRemove={() => setLog(undefined)} />
  ) : (
    <Upload onDone={setLog} />
  );
}

function Upload({ onDone }: { onDone: (log: ImportedLog) => void }) {
  const [file, setFile] = useState<File>();
  const [model, setModel] = useState<File>();
  const [asked, setAsked] = useState<ApiError>();
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const send = async (log: File, bpmn: File | undefined, columns: Record<string, string>) => {
    setBusy(true);
    setError(undefined);
    const form = new FormData();
    form.append("file", log);
    if (bpmn) form.append("model", bpmn);
    for (const [role, column] of Object.entries(columns)) if (column) form.append(role, column);
    try {
      onDone(await api.upload(form));
    } catch (e) {
      if (e instanceof ApiError && e.columns) {
        setAsked(e);
        setChosen(Object.fromEntries(Object.keys(ROLES).map((r) => [r, e.guess?.[r] ?? ""])));
      } else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const example = async () => {
    const load = async (url: string, name: string) => new File([await (await fetch(url)).blob()], name);
    const files = await Promise.all([load(exampleLog, "claims.csv"), load(exampleModel, "claims.bpmn")]);
    await send(files[0]!, files[1], { case: "claim", activity: "step", time: "finished" });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (file) void send(file, model, chosen);
  };

  return (
    <>
      <Hero title="Investigate your own process">
        <p>
          Bring an event log, and a BPMN model if you have one. The agents look for the group of cases behind
          a problem and explain it. They change nothing.
        </p>
      </Hero>
      <div className="wrap">
        <form className="card upload" onSubmit={submit}>
          <div className="drops">
            <Drop
              icon={<FileSpreadsheet size={26} aria-hidden="true" />}
              title="Event log" text="XES, CSV, JSON, or OCEL 2.0 (JSON, XML, SQLite). Up to 50 MB."
              accept={LOGS} file={file} onPick={(f) => { setFile(f); setAsked(undefined); setChosen({}); }}
            />
            <Drop
              icon={<Workflow size={26} aria-hidden="true" />}
              title="BPMN model (optional)" text="Every case is checked against it."
              accept=".bpmn,.xml" file={model} onPick={setModel}
            />
          </div>
          {asked?.columns && (
            <fieldset className="columns">
              <legend>{asked.message}</legend>
              {Object.entries(ROLES).map(([role, text]) => (
                <label key={role}>
                  {text}
                  <select required value={chosen[role]} onChange={(e) => setChosen({ ...chosen, [role]: e.target.value })}>
                    <option value="">Choose a column</option>
                    {asked.columns!.map((c) => <option key={c}>{c}</option>)}
                  </select>
                </label>
              ))}
            </fieldset>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          <div className="row">
            <button className="primary" disabled={!file || busy}><FileUp size={16} aria-hidden="true" />{busy ? "Reading" : "Read the log"}</button>
            <button type="button" disabled={busy} onClick={() => void example().catch(() => setError("The example could not be loaded."))}>Use an example</button>
          </div>
          <p className="hint">Files stay on this computer, in memory, until you stop the program.</p>
        </form>
      </div>
    </>
  );
}

function Drop(props: { icon: ReactNode; title: string; text: string; accept: string; file?: File; onPick: (f: File | undefined) => void }) {
  const [over, setOver] = useState(false);
  return (
    <label
      className={["drop", over && "over", props.file && "filled"].filter(Boolean).join(" ")}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); props.onPick(e.dataTransfer.files[0]); }}
    >
      {props.icon}
      <strong>{props.title}</strong>
      <span>{props.file ? props.file.name : props.text}</span>
      <em>{props.file ? "Choose another file" : "Choose a file or drop it here"}</em>
      <input type="file" accept={props.accept} onChange={(e) => props.onPick(e.target.files?.[0])} />
    </label>
  );
}

function Investigate({ log, server, onRemove }: { log: ImportedLog; server: ServerStatus; onRemove: () => void }) {
  const [engine, setEngine] = useState<"ai" | "rules">("rules");
  const [runId, setRunId] = useState<string>();
  const [error, setError] = useState<string>();
  const { events, status } = useRun(runId);
  const { description: d } = log;
  const start = () => {
    setError(undefined);
    api.start(log.id, engine).then((r) => setRunId(r.id), (e: Error) => setError(e.message));
  };
  const unused = Object.entries(log.not_used);
  return (
    <>
      <Hero title={log.name}>
        <p>{number(d.orders)} cases, {number(d.events)} steps, {d.first_event.slice(0, 10)} to {d.last_event.slice(0, 10)}</p>
        <button type="button" className="on-blue" onClick={() => api.forget(log.id).then(onRemove, onRemove)}><Trash2 size={16} aria-hidden="true" />Remove this log</button>
      </Hero>
      <div className="wrap">
        {log.can_investigate && (
          <form className="card starter" onSubmit={(e) => { e.preventDefault(); start(); }}>
            <EnginePicker engine={engine} onChange={setEngine} server={server} />
            <button className="primary" disabled={!!runId && status === "running"}><Play size={16} aria-hidden="true" />Find the cause</button>
            {engine === "ai" && (
              <p className="hint wide">This sends counts, attribute values and notes from your log to the AI service in your settings. Check that you may share them.</p>
            )}
          </form>
        )}
        {error && <p className="card error" role="alert">{error}</p>}
        {runId ? <RunView key={runId} events={events} status={status} /> : (
          <div className="console">
            <div className="run">
              <div className="run-main"><ProcessMap map={log.process_map} /></div>
              <section className="run-agents prose facts">
                <h2>What was read</h2>
                <h3>Problems</h3>
                <ul>{log.problems.map((p) => <li key={p.problem}>{problemName(p.problem)}: {number(p.orders)} cases ({percent(p.rate)})</li>)}</ul>
                {d.model && (
                  <>
                    <h3>BPMN model</h3>
                    <ul>
                      <li>{number(d.model.cases_that_follow_it)} of {number(d.orders)} cases follow it.</li>
                      {d.model.steps_only_in_the_log.length > 0 && <li>Only in the log: {d.model.steps_only_in_the_log.join(", ")}</li>}
                      {d.model.steps_only_in_the_model.length > 0 && <li>Only in the model: {d.model.steps_only_in_the_model.join(", ")}</li>}
                    </ul>
                  </>
                )}
                <h3>Compared by</h3>
                <p>{Object.keys(d.dimensions).map(plain).join(", ") || "Nothing"}</p>
                {unused.length > 0 && (
                  <details><summary>{unused.length} attributes are not used</summary><ul>{unused.map(([name, why]) => <li key={name}>{name}: {why}</li>)}</ul></details>
                )}
                {log.warnings.map((w) => <p key={w} className="hint">{w}</p>)}
              </section>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
