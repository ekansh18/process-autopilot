# Process Autopilot

Agents that find, explain and fix problems in a purchase-to-pay process, with a human approving every fix.

**Status:** the simulator, mining tools, agent loop and evaluation work offline. Results with a real language model, the API and the dashboard are still to come.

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
| `src/autopilot/mcp_server` | Six read-only tools over MCP. Every answer has an evidence ID |
| `src/autopilot/agents` | The loop: investigate, check the evidence, critique, design a fix, wait for approval, apply |
| `src/autopilot/evals` | Scores the agents against known answers and two baselines |

Effects of fixes are simulated, and are a best case: in the simulator, giving someone more work does not slow them down.

All data is simulated. Design notes are in `docs/`.

## Licence

AGPL-3.0-or-later, because it uses [pm4py](https://github.com/process-intelligence-solutions/pm4py).
