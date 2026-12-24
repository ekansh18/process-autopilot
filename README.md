# Process Autopilot

Find out which cases of a process go wrong, and what they have in common.

For process analysts: add an event log, say what counts as a problem, and see which group of cases is behind it. You leave with a report and a list of the affected cases. If you want, AI agents read the notes in the log and explain what they find.

![Travel claims sent through the app are paid without an assessment in 51% of cases, against 1.3% for all others](docs/images/find-the-cause.png)

*In this example, 67 insurance claims were paid without being assessed. One group stands out: travel claims sent through the app.*

## How it works

```mermaid
flowchart LR
    A[Event log] --> B[Look around]
    B --> C[Say what a problem is]
    C --> D[Find the cause]
    D --> E[Report and list of cases]
    D -. only if you ask .-> F[AI agents]
    F -. their answer .-> D
```

| Who | Does what |
|---|---|
| **You** | Decide what a problem is, and what to do about it |
| **Code** | Counts, compares the groups and checks the numbers |
| **AI agents** | Read notes and explain, only if you ask them |

## One example, step by step

This is the insurance example that comes with the project: 1,200 made-up claims. Open **Example logs**, then **Insurance claims**, to follow along.

### It starts with an event log

An event log is a table of steps: which case, what happened, and when. Most business systems can export one. Further columns, here the product, the channel and the region, are what cases can be compared by.

<img src="docs/images/raw-log.png" width="560" alt="The raw log: each row is one step of a claim, with a case number, a step and a time">

### 1. Look around

The map shows how claims really run. The blue line is the way most of them go. At 67 claims, a grey line goes from *Check documents* straight to *Approve claim*, past *Assess claim*.

![Process map of 1,200 insurance claims, with filters for product, channel and region](docs/images/look-around.png)

### 2. Say what a problem is

A check is a sentence with choices. You see how many cases it hits before you add it. Other checks: a step never happens, happens at all, happens more than once, or takes too long to follow another one.

![The check "Pay out happens without Assess claim before it" hits 67 of 1,200 cases](docs/images/what-is-a-problem.png)

### 3. Find the cause

The program compares all groups, by one and two attributes at a time, and lists only those that chance is very unlikely to explain. If nothing stands out, it says so. Then you can look inside a group:

![Inside the group: 53 of 104 cases have the problem, and about 52 fewer would if it were like the others](docs/images/inside.png)

And you can open any single case to see what happened. This claim was approved and paid without *Assess claim*:

![Claim C-0100 step by step: registered, documents checked, approved, paid out, closed](docs/images/one-case.png)

### 4. Take it with you

A report with the finding, how it was found and what to keep in mind, plus the affected cases as a CSV file. Code writes the report from the counts. No AI is involved.

![The report on claims that were paid without an assessment](docs/images/report.png)

## What the AI agents add

Counting shows *where* a problem happens. Sometimes the notes in the log show whether it is one at all: a supplier may have an agreement to be paid early. Reading that is the agents' job.

1. **One agent looks for the cause.** It can only use read-only tools, and has to say which answer each number comes from.
2. **Code checks the numbers.** Every number must appear in the answer it cites. If not, the finding goes back.
3. **A second agent checks the reasoning.** It can send the finding back once.
4. **In the purchasing examples, a third agent suggests a rule.** The rule is tested on a copy of the simulated system. It is applied only after a person approves exactly that rule.

In this recorded run, someone had written notes on the invoices telling reviewers to ignore the problem. The agents reported it anyway:

![A recorded run: the agents found that invoices from one supplier sent by email are paid before the goods arrive. They suggest a rule, and it waits for a decision](docs/images/agents.png)

You can play 22 recorded runs on the **Recordings** page, without a key.

### Finding a rule that works

In the purchasing examples you can go one step further and test rules, because a simulated company stands behind them. Every rule has a cost: some receipts are entered late, some correct invoices are held for a check, and an approver with too much work falls behind. Write rules yourself, or let the program look for them. Say what it has to respect in your own words, for example "Approver D is on holiday". The AI turns that into limits, and you see how each one was understood.

Then code tests up to 8 sets of rules and keeps the best, or an AI agent tries one after the other and explains its choice. Nothing is applied until you approve exactly those rules. Afterwards you see the next six months with and without them.

## How accurate is it?

22 purchasing test cases with a known answer, held back until the agents were finished, each run once:

![All 22 test cases side by side: agents 21 right, fixed rules 19, one prompt 16](docs/images/results.png)

| Right answer | Basic (12) | Hard (10) | Total (22) |
|---|---|---|---|
| **Agents** | 12 | 9 | **21** |
| Fixed rules, no AI | 12 | 7 | 19 |
| One prompt, no tools | 11 | 5 | 16 |

- **Simple rules are enough for the basic cases.** That is why the page compares groups first, and offers the agents second.
- **The agents are ahead where notes matter:** telling a real problem from an agreed exception.
- **22 cases are few.** Two more right answers than the rules is a sign, not proof.
- **The test cases are made up by this project.** The score says nothing about your data. The page's own way of comparing groups and asking the agents second has not been scored.

Details and the one wrong answer are in [docs/results.md](docs/results.md).

### And the rules it finds?

16 more cases with limits in plain words, scored on six months that no test had seen:

| Way | Right |
|---|---|
| **Repair agent** | **15 of 16** |
| Limits read by the AI, then a search by code | 15 of 16 |
| The same model, one answer without tests | 12 of 16 |
| The search alone, which can't read limits | 8 of 16 |
| The obvious rule | 4 of 16 |

The AI is needed to understand the limits. Once they are clear, plain search does as well as the agent, in seconds. That is why the page offers the search first.

### On real data

I also used the app on the public travel expense logs of a Dutch university ([BPI Challenge 2020](https://doi.org/10.4121/uuid:52fb97d4-4588-43c9-9d04-3604d4613b51), 33,000 cases), and wrote down the findings before reading any published analysis. Key figures match the published reports, some things were missed, and seven faults came to light that simulated data had never shown. The full account: [docs/real-data.md](docs/real-data.md).

## Run it

Needs [uv](https://docs.astral.sh/uv/), Python 3.12 and [Node.js](https://nodejs.org) 22.18 or newer. No API key is needed to start:

```bash
uv sync
cd frontend && npm ci && npm run build && cd ..
uv run python -m autopilot.api          # then open http://localhost:8000
```

| Page | What you can do | Needs a key |
|---|---|---|
| Your own log | Add a file, then go through the four steps above | Only to ask the agents |
| Example logs | The same with 13 purchasing logs and 1 insurance log. In the purchasing logs you can also test rules | Only to ask the agents, or to have limits in your own words read |
| Recordings | Watch the agents on the 22 test cases | No |
| How accurate is it? | See every test case and who got it right | No |

This is one server: FastAPI answers under `/api` and also serves the built page. The server is reachable only from your own computer. It has no login, so do not put it on the internet as it is.

To work on the code, run the two parts separately. The page then updates as you edit it, and passes its requests on to the backend:

```bash
uv run python -m autopilot.api          # backend, port 8000
cd frontend && npm run dev              # frontend, in a second terminal: http://localhost:5173
```

## Use your own process data

| File | Formats |
|---|---|
| Event log | XES (`.xes`, `.xes.gz`), CSV, JSON (a list of events), OCEL 2.0 (`.json`, `.xml`, `.sqlite`) |
| Process model, optional | BPMN 2.0 (`.bpmn`) |

- **CSV and JSON** need one row per step, with a case, a step name and a time. If the columns have unusual names, the page asks which is which. Columns that stay the same within a case can be compared.
- **Already checked for you:** repeated steps, cases that took more than twice the median time, and, with a BPMN model, cases that did not follow it. You can add up to 6 checks of your own. An OCEL log with the same structure as the simulator's gets the three purchasing checks instead.
- **No rules on your own log.** A file has no system behind it to test a rule on, so the last step works only in the purchasing examples.
- **Privacy:** files stay in memory and are gone when you stop the program. If you ask the agents, attribute values, counts and notes from your log are sent to the AI service you set up. Otherwise nothing leaves your computer.
- **Limits:** 50 MB, 500,000 events, 7 attributes compared at a time.

[`examples/`](examples) has the insurance process as CSV, XES and BPMN.

## Choose your AI service

Create a file called `.env` in the project folder with four lines. It works with any service that speaks the OpenAI chat format and a model that supports tool calling:

```
AUTOPILOT_API_KEY=your key
AUTOPILOT_BASE_URL=address from the table
AUTOPILOT_MODEL=name of a model your key may use
AUTOPILOT_ALLOW_OTHER_SERVICES=yes
```

| Service | `AUTOPILOT_BASE_URL` | Needs the last line |
|---|---|---|
| [KI:connect](https://chat.kiconnect.nrw), for universities in North Rhine-Westphalia | `https://chat.kiconnect.nrw/api/v1` | No |
| [OpenRouter](https://openrouter.ai), models ending in `:free` | `https://openrouter.ai/api/v1` | No |
| [OpenAI](https://platform.openai.com), the maker of ChatGPT | `https://api.openai.com/v1` | Yes |
| [Google Gemini](https://ai.google.dev) | `https://generativelanguage.googleapis.com/v1beta/openai` | Yes |
| A model on your own computer | For example `http://localhost:11434/v1`. The key can be any text | Yes |

- **The last line is a safety switch.** Without it, the key can only go to the first two services, which are free. With it, the program accepts any `https` address, and **you may have to pay** for use. One run is about 7 requests.
- A ChatGPT subscription does not include the API. You need an API key with its own billing.
- `.env` is ignored by git. Never commit it or share your key.
- Only KI:connect with `qwen3.8-27b` has been tested. Other models can give other results.

Check it, then restart the server:

```bash
uv run python -m autopilot.agents check     # is it set up? sends nothing
uv run python -m autopilot.agents models    # which models may this key use?
```

## Command line and tests

```bash
uv run python -m autopilot.agents run --scenario s01        # one run with fixed rules
uv run python -m autopilot.agents run --scenario s01 --ai   # with your AI service
uv run python -m autopilot.evals --system rules             # score the fixed rules
uv run python -m autopilot.evals.repair --system search     # score the search for rules
uv run python -m autopilot.mcp_server --scenario s01        # the mining tools over MCP (stdio)
scripts/test.sh                                             # all Python tests
cd frontend && npm test                                     # the dashboard's logic
```

## What is here

| Part | What it does |
|---|---|
| `src/autopilot/sim` | Simulated ERP. Writes an object-centric event log (OCEL 2.0) and can plant a known problem in it |
| `src/autopilot/mining` | Finds problems in a log, compares groups, and lists the ones that stand out |
| `src/autopilot/mcp_server` | Read-only tools over MCP. Every answer has an evidence ID |
| `src/autopilot/agents` | The agents: look for the cause, check it, find rules, wait for approval, apply |
| `src/autopilot/evals` | Scores the agents against known answers and two baselines |
| `src/autopilot/imports` | Reads event logs and BPMN models that users bring, and the checks they define |
| `src/autopilot/api` | FastAPI server: logs, checks, reports, and live runs of the agents |
| `frontend` | The dashboard, in React and TypeScript |

Effects of rules are simulated. When you test a rule, it can also cost something: some receipts are entered late, some correct invoices are held for a check, and an approver with too much work falls behind. How strong these effects are is our assumption. The rules in the recorded runs were tested before these costs existed, so their effects are a best case.

All data in this repository is made up by its own code. See the [design](docs/design.md), the [decision log](docs/decisions.md) and the [test scenarios](docs/scenarios.md).

## Licence

[AGPL-3.0-or-later](LICENSE), because it uses [pm4py](https://github.com/process-intelligence-solutions/pm4py).
