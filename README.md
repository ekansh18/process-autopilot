# Process Autopilot

Agents that find, explain and fix problems in a purchase-to-pay process, with a human approving every fix.

The agents read an event log, find a group of orders where something goes wrong, back every number with evidence, and propose one rule change. It is tried on a copy first and applied only after a person approves it.

![The dashboard: process map on the left, what the agents did on the right, and a decision waiting for a person](docs/images/dashboard.png)

## Results

On 22 held-back scenarios with a known answer, run once after freezing the agents:

| Correct diagnosis | Basic (12) | Hard (10) | Total (22) |
|---|---|---|---|
| **Agents** | 12 | 9 | **21** |
| Fixed rules, no AI | 12 | 7 | 19 |
| One prompt, no tools | 11 | 5 | 16 |

Simple rules are enough for the basic cases. The agents are ahead where someone has to read the invoice notes to tell a real problem from an agreed exception. Details, limits and the one wrong answer are in [docs/results.md](docs/results.md).

## Run it

Needs [uv](https://docs.astral.sh/uv/), Python 3.12 and [Node.js](https://nodejs.org) 22.18 or newer. No API key is needed to start:

```bash
uv sync
cd frontend && npm ci && npm run build && cd ..
uv run python -m autopilot.api          # then open http://localhost:8000
```

| Page | What you can do | Needs a key |
|---|---|---|
| Recorded runs | Replay real agent runs, open their evidence, approve or reject the fix | No |
| Results | See all 22 scored cases, and open each one | No |
| Live | Run the agents on a practice scenario | Only for AI. Fixed rules work without |
| Your own log | Investigate your own process | Only for AI. Fixed rules work without |

This is one server: FastAPI answers under `/api` and also serves the built page. The server is reachable only from your own computer. It has no login, so do not put it on the internet as it is.

To work on the code, run the two parts separately. The page then updates as you edit it, and passes its requests on to the backend:

```bash
uv run python -m autopilot.api          # backend, port 8000
cd frontend && npm run dev              # frontend, in a second terminal: http://localhost:5173
```

## Use your own process data

Open **Your own log** and choose a file, or start with **Use an example**.

| File | Formats |
|---|---|
| Event log | XES (`.xes`, `.xes.gz`), CSV, JSON (a list of events), OCEL 2.0 (`.json`, `.xml`, `.sqlite`) |
| Process model, optional | BPMN 2.0 (`.bpmn`) |

- **CSV and JSON** need one row per step, with a case, a step name and a time. If the columns have unusual names, the page asks which is which. All other columns that stay the same within a case can be compared.
- **What is checked:** repeated steps, cases that took more than twice the median time, and, with a BPMN model, cases that did not follow it. An OCEL log with the same structure as the simulator's gets the purchase-to-pay checks instead.
- **What the agents do:** find the group of cases behind a problem and explain it with evidence. They do not propose or apply fixes, because there is no system behind a file to test them on.
- **Privacy:** files stay in memory and are gone when you stop the program. If you choose AI, attribute values, counts and notes from your log are sent to the AI service you set up. Fixed rules send nothing.
- **Limits:** 50 MB, 500,000 events, 7 attributes. The published score is about purchase-to-pay data, not other processes.

[`examples/`](examples) has a made-up insurance process as CSV, XES and BPMN.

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
uv run python -m autopilot.mcp_server --scenario s01        # the mining tools over MCP (stdio)
scripts/test.sh                                             # all Python tests
cd frontend && npm test                                     # the dashboard's logic
```

## What is here

| Part | What it does |
|---|---|
| `src/autopilot/sim` | Simulated ERP. Writes an object-centric event log (OCEL 2.0) and can plant a known problem in it |
| `src/autopilot/mining` | Finds late, duplicate and too-early payments, and compares groups of orders |
| `src/autopilot/mcp_server` | Read-only tools over MCP. Every answer has an evidence ID |
| `src/autopilot/agents` | The loop: investigate, check the evidence, critique, design a fix, wait for approval, apply |
| `src/autopilot/evals` | Scores the agents against known answers and two baselines |
| `src/autopilot/imports` | Reads event logs and BPMN models that users bring |
| `src/autopilot/api` | FastAPI server: runs, live events, decisions and uploads |
| `frontend` | The dashboard, in React and TypeScript |

Effects of fixes are simulated, and are a best case: in the simulator, giving someone more work does not slow them down.

All data is made up by code in this repository. See the [design](docs/design.md), the [decision log](docs/decisions.md) and the [test scenarios](docs/scenarios.md).

## Licence

[AGPL-3.0-or-later](LICENSE), because it uses [pm4py](https://github.com/process-intelligence-solutions/pm4py).
