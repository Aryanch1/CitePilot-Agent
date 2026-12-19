"""CitePilot Agent command line. Author: Aryanmouli Cherupalli.

Usage:
  python cli.py "sample sources"
  python cli.py "ask what does solar cost per watt?"
  python cli.py            (interactive session, type quit to leave)

State lives in citepilot-state.json beside this file. Set the
CITEPILOT_STORE environment variable to point it somewhere else.
Set GEMINI_API_KEY for live Gemini synthesis; without it the agent runs
in clearly labelled offline demo mode and every local tool still works.
"""

import os
import sys

from agent import APP_NAME, CitePilot


def run_once(agent: CitePilot, command: str) -> str:
    result = agent.handle(command)
    line = "[%s] tool=%s verified=%s" % (result["mode"], result["tool"], result["verified"])
    return "%s\n%s\n%s" % (result["plan"], line, result["reply"])


def main(argv: list[str]) -> int:
    store = os.environ.get("CITEPILOT_STORE") or None
    agent = CitePilot(store_path=store)
    if argv:
        print(run_once(agent, " ".join(argv)))
        return 0
    print("%s (%s). Plain words work. Type help, or quit to leave." % (APP_NAME, agent.mode))
    while True:
        try:
            command = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if command.lower() in {"quit", "exit"}:
            return 0
        if command:
            print(run_once(agent, command))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
