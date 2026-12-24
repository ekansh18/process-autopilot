import { Check as Tick, FlaskConical, Plus, RotateCcw, Trash2, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AskForRules } from "../../components/AskForRules.tsx";
import { api, type ServerStatus } from "../../lib/api.ts";
import { effectRows, firstRule, isComplete, newRule, RULE_KINDS } from "../../lib/rules.ts";
import type { Change, RuleState, RuleTest, Truth } from "../../lib/types.ts";
import { useLoad } from "../../lib/useLoad.ts";
import { changeInWords, conclusionTitle, groupTitle, plain, sentence, titleOf } from "../../lib/words.ts";
import type { StepProps } from "../Workspace.tsx";

type Props = StepProps & { server: ServerStatus };

export function TestRule(props: Props) {
  if (props.log.kind !== "purchasing") {
    return (
      <section className="card">
        <p>
          A rule can't be tested on this log. A log only shows what happened, and there is no system behind it to try something on.
          The <a href="#/examples">purchasing examples</a> come from a simulated company, so there you can.
        </p>
      </section>
    );
  }
  return <Bench {...props} />;
}

function Bench(props: Props) {
  const { log } = props;
  const loaded = useLoad(log.id, () => api.rules(log.id));
  const [changed, setChanged] = useState<RuleState>();
  const state = changed ?? loaded.data;
  if (loaded.error) return <p className="card error" role="alert">{loaded.error}</p>;
  if (!state) return <p className="card hint">Opening the tests</p>;
  return <Tests {...props} state={state} onState={setChanged} />;
}

function Tests({ log, problem, where, go, server, state, onState }: Props & { state: RuleState; onState: (s: RuleState) => void }) {
  const { choices, tests, applied } = state;
  const [rules, setRules] = useState<Change[]>(() => [firstRule(problem?.problem, where, choices.approvers)]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [asked, setAsked] = useState<RuleTest>();
  const question = useRef<HTMLDivElement>(null);
  useEffect(() => question.current?.scrollIntoView({ block: "nearest" }), [asked?.id]);
  const act = async (work: () => Promise<RuleState>) => {
    setBusy(true);
    setError(undefined);
    try {
      onState(await work());
      setAsked(undefined);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const inForce = tests.find((t) => t.id === applied);
  return (
    <>
      <section className="card">
        <h2>Write rules and test them</h2>
        <p>
          {problem
            ? <>The first rule below follows directly from what you looked at: {titleOf(problem).toLowerCase()}, {groupTitle(where).toLowerCase() === "all cases" ? "all orders" : groupTitle(where)}. It is a starting point, not necessarily the best one.</>
            : <>Start with any rule. To start from a problem, <button type="button" className="link" onClick={() => go({ step: "cause" })}>find the cause</button> first.</>}
          {" "}A test runs the same six months again with your rules. Nothing changes until you apply them.
        </p>
        <ol className="rules">
          {rules.map((rule, i) => (
            <RuleForm
              key={i} rule={rule} choices={choices}
              onChange={(next) => setRules(rules.map((r, j) => (j === i ? next : r)))}
              onRemove={rules.length > 1 ? () => setRules(rules.filter((_, j) => j !== i)) : undefined}
            />
          ))}
        </ol>
        <div className="row">
          <button type="button" className="primary" disabled={busy || !rules.every(isComplete)} onClick={() => void act(() => api.testRules(log.id, rules))}>
            <FlaskConical size={16} aria-hidden="true" />{busy ? "Testing" : rules.length > 1 ? "Test these rules together" : "Test this rule"}
          </button>
          {rules.length < choices.most_rules && (
            <button type="button" onClick={() => setRules([...rules, newRule("require_goods_receipt", choices.approvers)])}>
              <Plus size={16} aria-hidden="true" />Add another rule
            </button>
          )}
        </div>
        <details>
          <summary>What a rule can cost</summary>
          <ul className="plain">
            <li>Waiting for the goods receipt: some receipts are entered late, so other orders in the group are paid later too.</li>
            <li>Checking for duplicates: some correct invoices look like duplicates and are held until a person has checked them.</li>
            <li>Changing approvers: someone who gets over 25% more work can't keep up, and falls further behind every day.</li>
          </ul>
          <p className="hint">How strong these effects are is an assumption of the simulation.</p>
        </details>
      </section>
      {error && <p className="card error" role="alert">{error}</p>}
      <AskForRules
        log={log} problem={problem} where={where} server={server}
        onTests={() => void api.rules(log.id).then(onState, () => undefined)}
        onState={onState} onChoose={(id) => setAsked(tests.find((t) => t.id === id))}
      />
      {tests.length > 0 && (
        <section className="card">
          <h2>All tests</h2>
          <div className="scroll">
            <table className="tests">
              <thead>
                <tr>
                  <th>Without → with the rules</th>
                  {tests.map((t, i) => <th key={t.id}>Test {i + 1}{t.by !== "you" && <small>{t.by === "agent" ? "By the AI agent" : "By the search"}</small>}{t.id === applied && <small>In force</small>}</th>)}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Rules</th>
                  {tests.map((t) => <td key={t.id}><RuleList rules={t.rules} /></td>)}
                </tr>
                {effectRows(tests[0]!.effects, problem?.problem).map(({ name }, row) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    {tests.map((t) => <td key={t.id}>{effectRows(t.effects, problem?.problem)[row]!.value}</td>)}
                  </tr>
                ))}
                <tr>
                  <th scope="row"><span className="unseen">What next</span></th>
                  {tests.map((t, i) => (
                    <td key={t.id}>
                      <div className="stack">
                        <button type="button" onClick={() => setRules(t.rules)} aria-label={`Change the rules of test ${i + 1}`}>Change</button>
                        {t.id !== applied && <button type="button" disabled={busy} onClick={() => setAsked(t)} aria-label={`Apply the rules of test ${i + 1}`}>Apply</button>}
                      </div>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          {asked && (
            <div ref={question} className="decision" role="group" aria-label="Your decision">
              <h3>Put this in force?</h3>
              <RuleList rules={asked.rules} />
              <div className="row">
                <button type="button" className="primary" disabled={busy} onClick={() => void act(() => api.applyRules(log.id, asked.id))}><Tick size={16} aria-hidden="true" />Yes, apply</button>
                <button type="button" onClick={() => setAsked(undefined)}>Cancel</button>
              </div>
            </div>
          )}
        </section>
      )}
      {inForce && state.next_period && (
        <section className="card">
          <h2>The next six months, with and without your rules</h2>
          <RuleList rules={inForce.rules} />
          <p className="hint">New orders that no test has seen. The left number is what would have happened without the rules.</p>
          <dl className="effects">
            {effectRows(state.next_period, problem?.problem).map((r) => <div key={r.name}><dt>{r.name}</dt><dd>{r.value}</dd></div>)}
          </dl>
          <div><button type="button" disabled={busy} onClick={() => void act(() => api.undoRules(log.id))}><Undo2 size={16} aria-hidden="true" />Undo</button></div>
        </section>
      )}
      <section className="card">
        <Hidden id={log.id} />
        {tests.length > 0 && (
          <div>
            <button type="button" className="quiet" disabled={busy} onClick={() => void act(() => api.restartRules(log.id))}>
              <RotateCcw size={15} aria-hidden="true" />Start again: clear all tests and rules
            </button>
          </div>
        )}
      </section>
    </>
  );
}

const RuleList = ({ rules }: { rules: Change[] }) => (
  <ul className="plain">{rules.map((r) => <li key={JSON.stringify(r)}>{changeInWords(r)}</li>)}</ul>
);

function RuleForm({ rule, choices, onChange, onRemove }: {
  rule: Change; choices: RuleState["choices"]; onChange: (rule: Change) => void; onRemove?: () => void;
}) {
  return (
    <li>
      <div className="rule-head">
        <select aria-label="Kind of rule" value={rule.type} onChange={(e) => onChange(newRule(e.target.value as Change["type"], choices.approvers))}>
          {RULE_KINDS.map(([type, text]) => <option key={type} value={type}>{text}</option>)}
        </select>
        {onRemove && <button type="button" className="quiet" onClick={onRemove} aria-label={`Remove: ${changeInWords(rule)}`}><Trash2 size={15} aria-hidden="true" />Remove</button>}
      </div>
      {rule.type === "reassign_approvers" ? (
        <>
          <label>
            Size of the order
            <select value={rule.amount_band} onChange={(e) => onChange({ ...rule, amount_band: e.target.value, approvers: choices.approvers[e.target.value] ?? [] })}>
              {Object.keys(choices.approvers).map((band) => <option key={band}>{band}</option>)}
            </select>
          </label>
          <fieldset>
            <legend>Who may approve them</legend>
            {(choices.groups.approver ?? []).map((name) => (
              <label key={name}>
                <input
                  type="checkbox" checked={rule.approvers.includes(name)}
                  onChange={(e) => onChange({ ...rule, approvers: e.target.checked ? [...rule.approvers, name].sort() : rule.approvers.filter((a) => a !== name) })}
                />
                {name}{choices.approvers[rule.amount_band]?.includes(name) && <small> (today)</small>}
              </label>
            ))}
          </fieldset>
        </>
      ) : (
        <div className="scope">
          {Object.entries(choices.groups).map(([name, values]) => (
            <label key={name}>
              {sentence(plain(name))}
              <select
                value={rule.scope[name] ?? ""}
                onChange={(e) => {
                  const { [name]: _, ...rest } = rule.scope;
                  onChange({ ...rule, scope: e.target.value ? { ...rest, [name]: e.target.value } : rest });
                }}
              >
                <option value="">All</option>
                {values.map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
          ))}
        </div>
      )}
    </li>
  );
}

/** What was planted in this example. Shown only when asked for, because it spoils the search. */
function Hidden({ id }: { id: string }) {
  const [truth, setTruth] = useState<Truth>();
  const [error, setError] = useState<string>();
  if (truth) return <p>Hidden in this example: <strong>{conclusionTitle({ ...truth, problem: truth.problem ?? undefined })}</strong>.</p>;
  return (
    <div>
      <button type="button" onClick={() => api.answer(id).then(setTruth, (e: Error) => setError(e.message))}>Show what is hidden in this example</button>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
