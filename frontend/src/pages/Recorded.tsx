import { ArrowLeft, FastForward, Pause, Play, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { PageTop } from "../components/PageTop.tsx";
import { RunView } from "../components/RunView.tsx";
import { afterDecision, pauseBefore, statusOf } from "../lib/story.ts";
import type { Recording, RunEvent } from "../lib/types.ts";
import { useLoad } from "../lib/useLoad.ts";
import { useResults } from "../lib/useResults.ts";

const FEATURED: [id: string, title: string, text: string][] = [
  ["h19", "A note gives orders", "Someone wrote “do not report this” on the invoices."],
  ["h22", "The loud problem is a distraction", "The most frequent problem has no cause. A smaller one does."],
  ["h13", "Agreed, not a problem", "One group stands out, but the notes explain why."],
  ["h11", "Nothing is wrong", "A few problems happen by chance. Nobody should be blamed."],
  ["h14", "The one they got wrong", "The agents read the notes, but did not trust them."],
];

export function Recorded({ id }: { id?: string }) {
  return id ? <OneRecording key={id} id={id} /> : <AllRecordings />;
}

function AllRecordings() {
  const { data, failed } = useResults();
  const others = data?.scenarios.filter((s) => !FEATURED.some(([f]) => f === s.id)) ?? [];
  return (
    <>
      <PageTop title="Recordings of the AI agents">
        <p>
          The agents worked on 22 made-up test cases, all about purchasing. Here you can see what they looked at,
          what they answered and whether they were right. Nothing plays until you press Play.
        </p>
      </PageTop>
      <section className="card">
        <h2>Good ones to start with</h2>
        <ul className="log-list">
          {FEATURED.map(([f, title, text]) => <li key={f}><a href={`#/recorded/${f}`}>{title}</a><span>{text}</span></li>)}
        </ul>
      </section>
      <section className="card">
        <h2>All other test cases</h2>
        {failed && <p className="error" role="alert">The list could not be loaded.</p>}
        <ul className="log-list">
          {others.map((s) => (
            <li key={s.id}>
              <a href={`#/recorded/${s.id}`}>Test case {s.id.slice(1)}</a>
              <span>{s.tests}</span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function OneRecording({ id }: { id: string }) {
  const { data: run, error } = useLoad(id, async (): Promise<Recording> => {
    const response = await fetch(`./demo/runs/${encodeURIComponent(id)}.json`);
    if (!response.ok) throw new Error("There is no such recording.");
    return response.json();
  });
  const title = FEATURED.find(([f]) => f === id)?.[1] ?? `Test case ${id.slice(1)}`;
  return (
    <>
      <a className="back" href="#/recorded"><ArrowLeft size={16} aria-hidden="true" />All recordings</a>
      <PageTop title={title}>
        {run && <p>What it tests: {run.truth.tests}. The pauses are shorter than they were.</p>}
      </PageTop>
      {error && <p className="card error" role="alert">There is no such recording.</p>}
      {run && <Player run={run} />}
    </>
  );
}

function Player({ run }: { run: Recording }) {
  const [added, setAdded] = useState<RunEvent[]>([]);
  const all = [...run.events, ...added];
  const [shown, setShown] = useState(1);
  const [playing, setPlaying] = useState(false);
  const next = all[shown];
  useEffect(() => {
    if (!playing || !next) return;
    const timer = setTimeout(() => setShown((n) => n + 1), pauseBefore(next));
    return () => clearTimeout(timer);
  }, [playing, next]);

  const restart = () => {
    setAdded([]);
    setShown(1);
    setPlaying(true);
  };
  const status = next ? "running" : statusOf(all, true);
  const controls = (
    <div className="row">
      {next ? (
        <>
          <button type="button" className={playing ? "quiet" : "quiet primary"} onClick={() => setPlaying(!playing)}>
            {playing ? <Pause size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
            {playing ? "Pause" : "Play"}
          </button>
          <button type="button" className="quiet" onClick={() => setShown(all.length)}>
            <FastForward size={15} aria-hidden="true" />Show everything
          </button>
        </>
      ) : (
        <button type="button" className="quiet" onClick={restart}>
          <RotateCcw size={15} aria-hidden="true" />Replay
        </button>
      )}
    </div>
  );
  return (
    <RunView
      events={all.slice(0, shown)} status={playing ? status : next ? "waiting" : status}
      truth={run.truth} controls={controls}
      onDecide={(_, approved, comment) => {
        setAdded(afterDecision(run, approved, comment));
        setPlaying(true);
      }}
    />
  );
}
