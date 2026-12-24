import { useEffect, useState } from "react";
import { PageTop } from "./components/PageTop.tsx";
import { ThemeButton } from "./components/ThemeButton.tsx";
import { api, type ServerStatus } from "./lib/api.ts";
import { readRoute, type Page, type Route } from "./lib/route.ts";
import { Examples } from "./pages/Examples.tsx";
import { Home } from "./pages/Home.tsx";
import { OwnLog } from "./pages/OwnLog.tsx";
import { Recorded } from "./pages/Recorded.tsx";
import { Results } from "./pages/Results.tsx";
import { Workspace } from "./pages/Workspace.tsx";

const MENU: [Page, string][] = [
  ["own", "Your own log"],
  ["examples", "Example logs"],
  ["recorded", "Recordings"],
  ["results", "How accurate is it?"],
];

function useRoute(): Route {
  const [route, setRoute] = useState(() => readRoute(location.hash));
  useEffect(() => {
    const update = () => setRoute(readRoute(location.hash));
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return route;
}

export function App() {
  const route = useRoute();
  const { page, id } = route;
  // null: there is no server, for example on a page that only shows the recordings
  const [server, setServer] = useState<ServerStatus | null>();
  useEffect(() => {
    api.status().then(setServer, () => setServer(null));
  }, []);
  useEffect(() => scrollTo(0, 0), [page, id, route.step]);
  const needsServer = page === "own" || page === "examples" || page === "log";
  return (
    <>
      <header className="site-top">
        <a className="brand" href="#/"><Logo />Process Autopilot</a>
        <nav aria-label="Pages">
          {MENU.map(([p, name]) => <a key={p} href={`#/${p}`} aria-current={p === page ? "page" : undefined}>{name}</a>)}
        </nav>
        <ThemeButton />
      </header>
      <main>
        {page === "home" && <Home />}
        {page === "recorded" && <Recorded id={id} />}
        {page === "results" && <Results />}
        {needsServer && server === null && <NoServer />}
        {needsServer && server && (
          <>
            {page === "own" && <OwnLog />}
            {page === "examples" && <Examples />}
            {page === "log" && id && <Workspace key={id} id={id} route={route} server={server} />}
          </>
        )}
      </main>
    </>
  );
}

const NoServer = () => (
  <>
    <PageTop title="The server is not running">
      <p>Opening a log needs the server, which runs on your own computer.</p>
    </PageTop>
    <section className="card">
      <h2>Start it</h2>
      <p>Get the project, open a terminal in its folder and run:</p>
      <pre>uv run python -m autopilot.api</pre>
      <p>Then reload this page. The <a href="#/recorded">recordings</a> work without it.</p>
    </section>
  </>
);

/** The mark from icon.svg, without its tile. */
const Logo = () => (
  <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">
    <path d="M7 9h7a4 4 0 0 1 4 4v6a4 4 0 0 0 4 4h3" fill="none" stroke="var(--fix)" strokeWidth="3" />
    <circle cx="7" cy="9" r="4" fill="var(--fix)" />
    <circle cx="25" cy="23" r="4" fill="var(--alarm)" />
  </svg>
);
