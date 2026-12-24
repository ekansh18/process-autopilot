import { useEffect, useState } from "react";
import { Hero } from "./components/Hero.tsx";
import { ThemeButton } from "./components/ThemeButton.tsx";
import { api, type ServerStatus } from "./lib/api.ts";
import { Live } from "./pages/Live.tsx";
import { OwnLog } from "./pages/OwnLog.tsx";
import { Recorded } from "./pages/Recorded.tsx";
import { Results } from "./pages/Results.tsx";

const PAGES = [["recorded", "Recorded runs"], ["results", "Results"], ["live", "Live"], ["own", "Your own log"]] as const;

function useRoute(): [page: string, id: string | undefined] {
  const read = () => location.hash.replace(/^#\/?/, "").split("/");
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const update = () => setParts(read());
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return [PAGES.some(([p]) => p === parts[0]) ? parts[0]! : "recorded", parts[1] || undefined];
}

export function App() {
  const [page, id] = useRoute();
  // null: there is no server, for example on the public demo page
  const [server, setServer] = useState<ServerStatus | null>();
  useEffect(() => {
    api.status().then(setServer, () => setServer(null));
  }, []);
  return (
    <>
      <header className="site-top">
        <a className="brand" href="#/recorded"><Logo />Process Autopilot</a>
        <nav aria-label="Pages">
          {PAGES.map(([p, name]) => <a key={p} href={`#/${p}`} aria-current={p === page ? "page" : undefined}>{name}</a>)}
        </nav>
        <ThemeButton />
      </header>
      <main>
        {page === "recorded" && <Recorded id={id ?? "h19"} />}
        {page === "results" && <Results />}
        {(page === "live" || page === "own") && server === null && <NoServer />}
        {page === "live" && server && <Live id={id} server={server} />}
        {page === "own" && server && <OwnLog server={server} />}
      </main>
      <footer><p>All orders, suppliers and notes on the recorded and live pages are made up by a simulator.</p></footer>
    </>
  );
}

const NoServer = () => (
  <>
    <Hero title="This part runs on your own computer">
      <p>Live runs and uploads need the server, which is not running here.</p>
    </Hero>
    <div className="wrap">
      <section className="card">
        <h2>Start the server</h2>
        <p>Get the project, open a terminal in its folder and run:</p>
        <pre>uv run python -m autopilot.api</pre>
        <p><a href="#/recorded">Watch a recorded run instead</a></p>
      </section>
    </div>
  </>
);

/** The mark from icon.svg, without its tile, for the blue band. */
const Logo = () => (
  <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
    <path d="M7 9h7a4 4 0 0 1 4 4v6a4 4 0 0 0 4 4h3" fill="none" stroke="#fff" strokeWidth="3" />
    <circle cx="7" cy="9" r="4" fill="#fff" />
    <circle cx="25" cy="23" r="4" fill="#ffcf33" />
  </svg>
);
