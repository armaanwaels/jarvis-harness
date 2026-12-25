"""Command line: `python -m harness run --task "..." --model <name>` or `python -m harness resume --log <file>`."""

from __future__ import annotations

import argparse
import os
import sys
import time

from . import loop, policy as policy_mod
from .log import SessionLog
from .models import LocalModel


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="harness")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "resume"):
        p = sub.add_parser(name)
        p.add_argument("--workspace", default=".")
        p.add_argument("--policy", default="policy/private.json")
        p.add_argument("--model-url", default="http://127.0.0.1:11434")
        p.add_argument("--model", required=True)
        if name == "run":
            p.add_argument("--task", required=True)
            p.add_argument("--log-dir", default="logs")
        else:
            p.add_argument("--log", required=True)
    args = parser.parse_args(argv)

    policy = policy_mod.load(args.policy)
    model = LocalModel(args.model_url, args.model)
    workspace = os.path.abspath(args.workspace)
    if args.command == "run":
        log_path = os.path.join(args.log_dir, time.strftime("%Y%m%d-%H%M%S") + ".jsonl")
        result = loop.run(args.task, model, policy, workspace, SessionLog(log_path))
        print(f"log: {log_path}", file=sys.stderr)
    else:
        result = loop.resume(args.log, model, policy, workspace)
    print(f"status: {result.status}  turns: {result.turns}  refusals: {len(result.refusals)}", file=sys.stderr)
    print(result.text)
    return 0 if result.status == "final" else 1


if __name__ == "__main__":
    raise SystemExit(main())
