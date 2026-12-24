# Process Autopilot

Agents that find, explain and fix problems in a purchase-to-pay process, with a human approving every fix.

The agents read an event log, find a group of orders where something goes wrong, back every number with evidence, and propose one rule change. It is tried on a copy first and applied only after a person approves it.

**Status:** the simulator, mining tools, agent loop and evaluation work from the command line. The API and dashboard are next.

## Results

On 22 held-back scenarios with a known answer, run once after freezing the agents:

| Correct diagnosis | Basic (12) | Hard (10) | Total (22) |
|---|---|---|---|
| **Agents** | 12 | 9 | **21** |
| Fixed rules, no AI | 12 | 7 | 19 |
| One prompt, no tools | 11 | 5 | 16 |

Simple rules are enough for the basic cases. The agents are ahead where someone has to read the invoice notes to tell a real problem from an agreed exception. Details, limits and the one wrong answer are in [docs/results.md](docs/results.md).

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. Everything here works without an API key:

```bash
uv sync
scripts/test.sh                                        # all tests
uv run python -m autopilot.agents run --scenario s01   # one full run, using fixed rules instead of AI
uv run python -m autopilot.evals --system rules        # score those rules
uv run python -m autopilot.mcp_server --scenario s01   # the mining tools over MCP (stdio)
```

To use a language model, create `.env` in the project root. It works with [KI:connect](https://chat.kiconnect.nrw), the AI service for universities in North Rhine-Westphalia, or with free models on OpenRouter. Other addresses are refused.

```
AUTOPILOT_API_KEY=...
AUTOPILOT_BASE_URL=https://chat.kiconnect.nrw/api/v1
AUTOPILOT_MODEL=...      # a name from the "models" command below
```

```bash
uv run python -m autopilot.agents check                      # is it set up? sends nothing
uv run python -m autopilot.agents models                     # which models may this key use?
uv run python -m autopilot.agents run --scenario s01 --ai
uv run python -m autopilot.evals --system agents             # continues where it stopped
```

## What is here

| Part | What it does |
|---|---|
| `src/autopilot/sim` | Simulated ERP. Writes an object-centric event log (OCEL 2.0) and can plant a known problem in it |
| `src/autopilot/mining` | Finds late, duplicate and too-early payments, and compares groups of orders |
| `src/autopilot/mcp_server` | Read-only tools over MCP. Every answer has an evidence ID |
| `src/autopilot/agents` | The loop: investigate, check the evidence, critique, design a fix, wait for approval, apply |
| `src/autopilot/evals` | Scores the agents against known answers and two baselines |

Effects of fixes are simulated, and are a best case: in the simulator, giving someone more work does not slow them down.

All data is made up by the simulator in this repository. See the [design](docs/design.md), the [decision log](docs/decisions.md) and the [test scenarios](docs/scenarios.md).

## Licence

[AGPL-3.0-or-later](LICENSE), because it uses [pm4py](https://github.com/process-intelligence-solutions/pm4py).
