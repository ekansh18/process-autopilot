"""Serve one simulated log over stdio: python -m autopilot.mcp_server --scenario s01"""

import argparse

from autopilot.mcp_server.server import build_server
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.sim.erp import simulate
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=sorted(DEV_SCENARIOS), default="s01")
    scenario = DEV_SCENARIOS[parser.parse_args().scenario]
    ocel = simulate(scenario.seed, fault=scenario.fault, background=scenario.background)
    build_server(Toolbox(ocel, Policy())).run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
