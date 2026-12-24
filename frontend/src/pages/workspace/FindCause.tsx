import { useState } from "react";
import type { ServerStatus } from "../../lib/api.ts";
import { api } from "../../lib/api.ts";
import { AskAgents } from "../../components/AskAgents.tsx";
import { RateBars } from "../../components/Bars.tsx";
import { CaseTable } from "../../components/CaseTable.tsx";
import { GroupFilter } from "../../components/GroupFilter.tsx";
import { Toggle } from "../../components/ProcessMap.tsx";
import type { Facts, Group, Log, Problem } from "../../lib/types.ts";
import { useLoad } from "../../lib/useLoad.ts";
import { cases, groupTitle, number, percent, plain, titleOf } from "../../lib/words.ts";
import type { StepProps } from "../Workspace.tsx";
import { Meaning } from "./DefineProblem.tsx";
import { GroupMap } from "./LookAround.tsx";

export function FindCause({ log, problem, where, go, server }: StepProps & { server: ServerStatus }) {
  if (!log.can_investigate) {
    return <section className="card"><p>This log has no attribute that cases can be compared by, such as a region or a department. So there are no groups to look for.</p></section>;
  }
  return (
    <>
      <section className="card">
        <label className="which">
          Which problem?
          <select value={problem?.problem ?? ""} onChange={(e) => go({ problem: e.target.value, where: {} })}>
            <option value="" disabled>Choose a problem</option>
            {log.problems.map((p) => <option key={p.problem} value={p.problem}>{titleOf(p)} ({cases(p.orders)})</option>)}
          </select>
        </label>
        {problem && <Meaning problem={problem} />}
      </section>
      {problem && problem.orders === 0 && <section className="card"><p>No case has this problem, so there is nothing to look for.</p></section>}
      {problem && problem.orders > 0 && (
        <Search key={problem.problem} log={log} problem={problem} where={where} go={go} server={server} />
      )}
    </>
  );
}

function Search({ log, problem, where, go, server }: { log: Log; problem: Problem; where: Group; go: StepProps["go"]; server: ServerStatus }) {
  const attributes = Object.keys(log.description.dimensions);
  const { data, error } = useLoad(`${problem.problem} ${attributes}`, () => api.standout(log.id, problem.problem));
  const same = (g: Group) => groupTitle(g) === groupTitle(where);
  return (
    <>
      <section className="card">
        <h2>Groups that stand out</h2>
        {error && <p className="error" role="alert">{error}</p>}
        {!data && !error && <p className="hint">Comparing the groups</p>}
        {data && !data.found.length && (
          <p>
            <strong>No group stands out. This looks like chance.</strong> {data.groups_compared
              ? `${number(data.groups_compared)} groups were compared, by ${attributes.map(plain).join(", ")}, one and two at a time.`
              : "There was no group large enough to compare."}
          </p>
        )}
        {data && data.found.length > 0 && (
          <>
            <ul className="found">
              {data.found.map((g) => (
                <li key={groupTitle(g.group)} className={same(g.group) ? "chosen" : undefined}>
                  <h3>{groupTitle(g.group)}</h3>
                  <p><strong>{percent(g.rate)}</strong> of its {cases(g.orders)} have the problem. Among all others it is {percent(g.others_rate)}.</p>
                  <button type="button" aria-pressed={same(g.group)} onClick={() => go({ where: g.group })}>Look inside</button>
                </li>
              ))}
            </ul>
            <p className="hint">
              {number(data.groups_compared)} groups were compared. A group is listed only if chance is very unlikely
              to explain how often it has the problem.
            </p>
          </>
        )}
      </section>
      <Inside log={log} problem={problem} where={where} go={go} />
      <AskAgents
        log={log} problem={problem} server={server} unclear={!!data && !data.found.length}
        onGroup={(chosen, group) => go({ problem: chosen, where: group })}
        onRule={(chosen, group) => go({ step: "rule", problem: chosen, where: group })}
      />
    </>
  );
}

type View = "compare" | "map" | "cases" | "notes";

/** One group from all sides. Every view follows the filter. */
function Inside({ log, problem, where, go }: { log: Log; problem: Problem; where: Group; go: StepProps["go"] }) {
  const [view, setView] = useState<View>("compare");
  const everything = !Object.keys(where).length;
  const { data: facts, error, busy } = useLoad(JSON.stringify(where), () => api.group(log.id, problem.problem, where));
  const options: [View, string][] = [["compare", "Compare"], ["map", "Process map"], ["cases", "Affected cases"]];
  if (log.cases_with_note > 0) options.push(["notes", "Notes"]);
  return (
    <section className="card" aria-labelledby="inside-title">
      <h2 id="inside-title">{everything ? "All cases" : groupTitle(where)}</h2>
      <GroupFilter log={log} where={where} onChange={(w) => go({ where: w })} />
      {error && <p className="error" role="alert">{error}</p>}
      {facts && <div aria-busy={busy}>{everything ? <p>{number(facts.violations)} of {cases(facts.orders)} have this problem ({percent(facts.rate)}).</p> : <GroupSize facts={facts} />}</div>}
      <div><Toggle<View> label="Show" value={view} options={options} onChange={setView} /></div>
      {view === "compare" && <Compare log={log} problem={problem} where={where} go={go} />}
      {view === "map" && <GroupMap log={log} where={where} problem={problem.problem} />}
      {view === "cases" && <CaseTable log={log} where={where} problem={problem.problem} />}
      {view === "notes" && facts && (
        facts.notes.notes.length ? (
          <div className="stack">
            <p>{number(facts.notes.orders_with_note)} of {number(facts.notes.orders)} affected cases have a note.</p>
            <ul className="notes">{facts.notes.notes.map((n) => <li key={n.note}><q>{n.note}</q><span>{n.orders}×</span></li>)}</ul>
            {facts.notes.notes_not_shown > 0 && <p className="hint">{number(facts.notes.notes_not_shown)} more notes are not shown.</p>}
          </div>
        ) : <p>None of the affected cases here has a note.</p>
      )}
      {!everything && (
        <div className="row">
          <button type="button" className="primary" onClick={() => go({ step: "report" })}>Write a report on this group</button>
          {log.kind === "purchasing" && <button type="button" onClick={() => go({ step: "rule" })}>Test a rule for this group</button>}
        </div>
      )}
    </section>
  );
}

/** How a group compares with everyone else, in sentences. */
export function GroupSize({ facts: f }: { facts: Facts }) {
  if (!f.orders) return <p>There is no such case.</p>;
  return (
    <div className="stack">
      <p>
        <strong>{number(f.violations)} of {cases(f.orders)}</strong> in this group have the problem ({percent(f.rate)}).
        Among all others it is {number(f.others_violations)} of {number(f.others)} ({percent(f.others_rate)}).
        The group holds {percent(f.share_of_violations)} of all affected cases.
      </p>
      {f.small_sample ? <p>The group is small, so this can easily be chance.</p>
        : f.could_be_chance ? <p>Chance could explain this difference.</p>
        : f.fewer_if_like_others > 0 && (
          <p>If this group were like the others, about <strong>{number(f.fewer_if_like_others)} fewer cases</strong> would have the problem. This is an estimate, not a forecast.</p>
        )}
    </div>
  );
}

function Compare({ log, problem, where, go }: { log: Log; problem: Problem; where: Group; go: StepProps["go"] }) {
  const open = Object.keys(log.description.dimensions).filter((a) => !(a in where));
  const [picked, setPicked] = useState<string>();
  const by = picked && open.includes(picked) ? picked : open[0];
  const { data, error, busy } = useLoad(`${by} ${JSON.stringify(where)}`, async () =>
    by ? { by, ...(await api.compare(log.id, problem.problem, by, where)) } : undefined);
  if (!by) return <p>The filter already uses every attribute.</p>;
  return (
    <div className="stack" aria-busy={busy}>
      <label className="which">
        Compare by
        <select value={by} onChange={(e) => setPicked(e.target.value)}>
          {open.map((a) => <option key={a} value={a}>{plain(a)}</option>)}
        </select>
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {data && data.by === by && (
        <>
          <RateBars
            average={data.rate}
            bars={data.groups.map((g) => ({
              label: String(g[by]), rate: g.rate, affected: g.violations, orders: g.orders,
              standsOut: !g.could_be_chance && !g.small_sample,
            }))}
            onPick={(value) => go({ where: { ...where, [by]: value } })}
          />
          <p className="hint">
            Choose a name to look only at those cases.{data.groups_not_shown > 0 && ` ${data.groups_not_shown} more groups are not shown.`}
          </p>
        </>
      )}
    </div>
  );
}
