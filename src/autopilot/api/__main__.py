"""Start the dashboard on this computer: python -m autopilot.api"""

import argparse
from pathlib import Path

import uvicorn

from autopilot.api.app import FRONTEND, RUNS, create_app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--runs", type=Path, default=RUNS, help="where runs are stored")
    args = parser.parse_args()
    port = args.port
    if FRONTEND.is_dir():
        print(f"Dashboard: http://localhost:{port}")
    else:
        print("The dashboard is not built yet. Run: cd frontend && npm ci && npm run build")
    # Only reachable from this computer.
    uvicorn.run(create_app(args.runs), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
