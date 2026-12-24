import { useEffect, useState } from "react";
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
        <a className="brand" href="#/recorded"><img src="./icon.svg" alt="" width="26" height="26" />Process Autopilot</a>
        <nav aria-label="Pages">
          {PAGES.map(([p, name]) => <a key={p} href={`#/${p}`} aria-current={p === page ? "page" : undefined}>{name}</a>)}
        </nav>
      </header>
      <main>
        {page === "recorded" && <Recorded id={id ?? "h19"} />}
        {page === "results" && <Results />}
        {(page === "live" || page === "own") && server === null && <NoServer />}
        {page === "live" && server && <Live id={id} server={server} />}
        {page === "own" && server && <OwnLog server={server} />}
      </main>
      <footer>All orders, suppliers and notes on the recorded and live pages are made up by a simulator.</footer>
    </>
  );
}

const NoServer = () => (
  <div className="intro">
    <h1>This part runs on your own computer</h1>
    <p>Live runs and uploads need the server. Get the project, then start it with:</p>
    <pre>uv run python -m autopilot.api</pre>
    <p><a href="#/recorded">Watch a recorded run instead</a></p>
  </div>
);
