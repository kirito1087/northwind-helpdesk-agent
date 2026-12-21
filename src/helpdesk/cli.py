"""Text interface. This is also the fallback for voice, on any machine.

    python -m helpdesk.cli                    # interactive
    python -m helpdesk.cli --ask "how many days of annual leave do I get?"
    python -m helpdesk.cli --json --ask "..."  # machine readable
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from .agent import AgentResult, HelpdeskAgent
from .config import load_settings

_COLOUR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

BOLD = "\033[1m" if _COLOUR else ""
DIM = "\033[2m" if _COLOUR else ""
GREEN = "\033[32m" if _COLOUR else ""
YELLOW = "\033[33m" if _COLOUR else ""
RESET = "\033[0m" if _COLOUR else ""


def render(result: AgentResult) -> str:
    lines = [f"{BOLD}{result.answer}{RESET}"]
    if result.citations:
        lines.append(f"{DIM}sources:{RESET} " + "; ".join(c["citation"] for c in result.citations))
    badge = []
    badge.append(f"intent={result.intent}")
    badge.append(f"confidence={result.confidence:.2f}")
    badge.append(f"verified={'yes' if result.verified else 'no'}")
    badge.append(f"llm={result.llm.get('name', '?')}")
    badge.append(f"db={result.db}")
    if result.escalate:
        badge.append(f"{YELLOW}escalate=yes{RESET}")
    if result.flags:
        badge.append("flags=" + ",".join(result.flags))
    lines.append(f"{DIM}" + "  ".join(badge) + f"{RESET}")
    return "\n".join(lines)


async def main_async(args: argparse.Namespace) -> int:
    settings = load_settings(user_email=args.user)
    async with HelpdeskAgent(settings) as agent:
        health = await agent.health()
        if not args.json:
            print(f"{DIM}llm={health['llm']['name']} (real_model={health['llm']['is_real_model']}) "
                  f"db={health['db']} tools={len(health['tools'])} "
                  f"chunks={health['policy_chunks']}{RESET}")
        if args.ask:
            result = await agent.ask(args.ask, user_email=args.user)
            print(json.dumps(result.as_dict(), indent=2) if args.json else render(result))
            return 0
        print(f"{DIM}Ask an HR or IT question. 'exit' to quit.{RESET}")
        while True:
            try:
                question = input(f"{GREEN}you>{RESET} ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if question.lower() in {"exit", "quit", "q"}:
                return 0
            if not question:
                continue
            result = await agent.ask(question, user_email=args.user)
            print(json.dumps(result.as_dict(), indent=2) if args.json else render(result))
            print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Northwind HR/IT helpdesk agent")
    parser.add_argument("--ask", help="one question, then exit")
    parser.add_argument("--user", help="employee email to answer as")
    parser.add_argument("--json", action="store_true", help="emit the full result as JSON")
    args = parser.parse_args(argv)
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
