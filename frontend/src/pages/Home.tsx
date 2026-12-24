import { PageTop } from "../components/PageTop.tsx";

const CHOICES = [
  {
    title: "Use your own log",
    text: "A CSV, XES, JSON or OCEL file from any process. It stays on this computer.",
    href: "#/own", action: "Add a log", main: true,
  },
  {
    title: "Practise on an example",
    text: "Made-up purchasing and insurance logs. Some have a problem to find, in others nothing is wrong.",
    href: "#/examples", action: "Open examples",
  },
  {
    title: "Watch the AI agents",
    text: "Recordings of the agents working on test cases. They play when you press Play.",
    href: "#/recorded", action: "See recordings",
  },
];

/** Explains what can be done here. Nothing loads or plays on this page. */
export const Home = () => (
  <>
    <PageTop title="Find out which cases go wrong, and what they have in common.">
      <p>Add an event log, say what counts as a problem, and see which group is behind it.</p>
    </PageTop>
    <ul className="choices">
      {CHOICES.map((c) => (
        <li key={c.href}>
          <div>
            <h2>{c.title}</h2>
            <p>{c.text}</p>
          </div>
          <a className={c.main ? "button primary" : "button"} href={c.href}>{c.action}</a>
        </li>
      ))}
    </ul>
    <section className="split">
      <div>
        <h2>What you do with a log</h2>
        <ol>
          <li><strong>Look around.</strong> See the process as a map, and open single cases.</li>
          <li><strong>Say what a problem is.</strong> For example: paid without approval, or more than 10 days until the answer.</li>
          <li><strong>Find the cause.</strong> See which group of cases has the problem far more often than the others.</li>
          <li><strong>Take it with you.</strong> Download a short report and the list of affected cases.</li>
        </ol>
      </div>
      <div>
        <h2>Who does what</h2>
        <dl>
          <dt>You</dt><dd>decide what a problem is and what to do about it.</dd>
          <dt>Code</dt><dd>counts, compares the groups and checks the numbers.</dd>
          <dt>AI agents</dt><dd>read notes, explain, and look for rules, only if you ask them.</dd>
        </dl>
        <p className="hint">An event log is a table of steps: which case, what happened, and when. Most business systems can export one.</p>
      </div>
    </section>
  </>
);
