import { useState } from "react";
import { PageTop } from "../components/PageTop.tsx";
import { api } from "../lib/api.ts";
import { logAddress } from "../lib/route.ts";
import type { LogEntry } from "../lib/types.ts";
import { useLoad } from "../lib/useLoad.ts";
import { cases } from "../lib/words.ts";

const FIRST = 3;

export function Examples() {
  const { data, error } = useLoad("logs", api.logs);
  const [all, setAll] = useState(false);
  const purchasing = data?.filter((l) => l.kind === "purchasing") ?? [];
  const claims = data?.filter((l) => l.kind === "claims") ?? [];
  return (
    <>
      <PageTop title="Example logs">
        <p>Made-up data to practise on, without a file of your own.</p>
      </PageTop>
      {error && <p className="card error" role="alert">{error}</p>}
      <section className="card">
        <h2>Purchasing</h2>
        <p>
          One invented company with 8 suppliers and 4 people who approve invoices. Each example is the same company
          with different orders and a different story hidden in them. In some, nothing is wrong.
          The problems to look for are set: paid before the goods arrived, paid twice, and paid late.
        </p>
        <LogList logs={all ? purchasing : purchasing.slice(0, FIRST)} />
        {!all && purchasing.length > FIRST && (
          <div><button type="button" onClick={() => setAll(true)}>Show {purchasing.length - FIRST} more</button></div>
        )}
      </section>
      <section className="card">
        <h2>Insurance</h2>
        <p>
          Claims for cars, homes and travel, from registering to closing. It comes with a
          BPMN model of how it should go, and you can add your own checks, as with your own log.
        </p>
        <LogList logs={claims} />
      </section>
    </>
  );
}

const LogList = ({ logs }: { logs: LogEntry[] }) => (
  <ul className="log-list">
    {logs.map((l) => (
      <li key={l.id}>
        <a href={logAddress(l.id, "look")}>{l.name}</a>
        <span>{cases(l.cases)}</span>
      </li>
    ))}
  </ul>
);
