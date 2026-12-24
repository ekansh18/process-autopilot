import { FileSpreadsheet, FileUp, Trash2, Workflow } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { PageTop } from "../components/PageTop.tsx";
import { api, ApiError, fileAddress } from "../lib/api.ts";
import { logAddress } from "../lib/route.ts";
import { useLoad } from "../lib/useLoad.ts";
import { cases } from "../lib/words.ts";

const LOGS = ".xes,.gz,.csv,.json,.jsonocel,.xmlocel,.xml,.sqlite";
const ROLES = { case: "Case (which order, claim or ticket)", activity: "Step (what happened)", time: "Time (when)" };

export function OwnLog() {
  const [removed, setRemoved] = useState(0);
  const [error, setError] = useState<string>();
  const { data } = useLoad(`logs ${removed}`, api.logs);
  const mine = data?.filter((l) => l.kind === "upload") ?? [];
  const remove = (id: string) =>
    api.forget(id).then(() => setRemoved(removed + 1), (e: Error) => setError(e.message));
  return (
    <>
      <PageTop title="Your own log">
        <p>Any process works: orders, claims, tickets, applications. Each row needs a case, a step and a time.</p>
      </PageTop>
      <Upload />
      {error && <p className="card error" role="alert">{error}</p>}
      {mine.length > 0 && (
        <section className="card">
          <h2>Logs you added</h2>
          <ul className="log-list">
            {mine.map((l) => (
              <li key={l.id}>
                <a href={logAddress(l.id, "look")}>{l.name}</a>
                <span>{cases(l.cases)}</span>
                <button type="button" className="quiet" onClick={() => void remove(l.id)} aria-label={`Remove ${l.name}`}>
                  <Trash2 size={15} aria-hidden="true" />Remove
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function Upload() {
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
      location.hash = logAddress((await api.upload(form)).id, "look");
    } catch (e) {
      if (e instanceof ApiError && e.columns) {
        setAsked(e);
        setChosen(Object.fromEntries(Object.keys(ROLES).map((r) => [r, e.guess?.[r] ?? ""])));
      } else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (file) void send(file, model, chosen);
  };

  return (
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
        <button className="primary" disabled={!file || busy}><FileUp size={16} aria-hidden="true" />{busy ? "Reading the file" : "Open this log"}</button>
      </div>
      <p className="hint">
        The file stays on this computer, in memory, until you stop the program. If you want to see what a
        log looks like, download <a href={fileAddress("claims", "download")}>a small example</a>.
      </p>
    </form>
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
