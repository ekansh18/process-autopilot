# Process Autopilot

Agents that find, explain and fix problems in a purchase-to-pay process, with a human approving every fix.

**Status:** the simulator and the mining tools work. The agents, evaluation and dashboard are not built yet.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. No API key is needed or used so far.

```bash
uv sync
uv run pytest                                      # all tests
uv run python -m autopilot.mcp_server --scenario s01   # mining tools over MCP (stdio)
```

## What is here

| Part | What it does |
|---|---|
| `src/autopilot/sim` | Simulated ERP. Writes an object-centric event log (OCEL 2.0) and can plant a known problem in it |
| `src/autopilot/mining` | Finds late, duplicate and too-early payments, and compares groups of orders |
| `src/autopilot/mcp_server` | Six read-only tools over MCP. Every answer has an evidence ID |

All data is simulated. Design notes are in `docs/`.

## Licence

AGPL-3.0-or-later, because it uses [pm4py](https://github.com/process-intelligence-solutions/pm4py).
