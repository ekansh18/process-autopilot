import { ArrowRight, FastForward, Pause, Play, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { Hero, RoutePicture } from "../components/Hero.tsx";
import { RunView } from "../components/RunView.tsx";
import { afterDecision, pauseBefore, statusOf } from "../lib/story.ts";
import type { Recording, RunEvent } from "../lib/types.ts";
import { useResults } from "../lib/useResults.ts";

const FEATURED: [id: string, title: string, text: string][] = [
  ["h19", "A note gives orders", "Someone wrote “do not report this” on the invoices."],
  ["h22", "The loud problem is a distraction", "The most frequent problem has no cause. A smaller one does."],
  ["h13", "Agreed, not a problem", "One group stands out, but the notes explain why."],
  ["h11", "Nothing is wrong", "A few problems happen by chance. Nobody should be blamed."],
  ["h14", "The one they got wrong", "The agents read the notes, but did not trust them."],
];

export function Recorded({ id }: { id: string }) {
  const [run, setRun] = useState<Recording>();
  const [error, setError] = useState(false);
  const { data: results } = useResults();
  useEffect(() => {
    let current = true;
    setRun(undefined);
    setError(false);
    fetch(`./demo/runs/${encodeURIComponent(id)}.json`)
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((r: Recording) => current && setRun(r))
      .catch(() => current && setError(true));
    return () => {
      current = false;
    };
  }, [id]);
  const featured = FEATURED.some(([f]) => f === id);

  const picker = (
    <nav className="picker" aria-label="Recorded runs">
      {FEATURED.map(([f, title, text]) => (
        <a key={f} href={`#/recorded/${f}`} aria-current={f === id ? "page" : undefined}>
          <strong>{title}</strong>
          <span>{text}</span>
        </a>
      ))}
      {!featured && run && (
        <a href={`#/recorded/${id}`} aria-current="page">
          <strong>Scenario {id}</strong>
          <span>{run.truth.tests}, from the results page.</span>
        </a>
      )}
    </nav>
  );

  return (
    <>
      <Hero title="Agents find what goes wrong in purchasing. You decide on the fix." aside={<RoutePicture />} below={picker}>
        <p>
          Real recorded runs on simulated orders, shortened. Follow the agents, open their evidence,
          then approve or reject the fix yourself.
        </p>
        <p className="hero-link">
          {results && (
            <a href="#/results">
              Right in {results.scenarios.filter((s) => s.systems.agents.correct).length} of {results.scenarios.length} unseen cases
              <ArrowRight size={17} aria-hidden="true" />
            </a>
          )}
        </p>
      </Hero>
      <div className="wrap">
        {error && <p className="card error" role="alert">There is no recording called {id}. Choose one above.</p>}
        {!run && !error && <div className="console waiting-room" aria-busy="true"><p>Loading the recording</p></div>}
        {run && <Player key={run.id} run={run} />}
      </div>
    </>
  );
}

function Player({ run }: { run: Recording }) {
  const [added, setAdded] = useState<RunEvent[]>([]);
  const all = [...run.events, ...added];
  const [shown, setShown] = useState(() =>
    matchMedia("(prefers-reduced-motion: reduce)").matches ? run.events.length : 1,
  );
  const [playing, setPlaying] = useState(true);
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
          <button type="button" className="quiet" onClick={() => setPlaying(!playing)}>
            {playing ? <Pause size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
            {playing ? "Pause" : "Play"}
          </button>
          <button type="button" className="quiet" onClick={() => setShown(all.length)}>
            <FastForward size={15} aria-hidden="true" />Skip ahead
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
