#!/usr/bin/env python3
"""Contract-compatible fake Dante bridge for development and CI."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path


def read_state(path: Path, device: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("device") != device:
        raise SystemExit(f"device mismatch: {data.get('device')!r} != {device!r}")
    return data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    list_parser = sub.add_parser("list")
    list_parser.add_argument("--device", required=True)
    set_parser = sub.add_parser("set")
    set_parser.add_argument("--device", required=True)
    set_parser.add_argument("--channel", type=int, required=True)
    set_parser.add_argument("--label", required=True)
    args = parser.parse_args()

    state = read_state(args.state, args.device)
    if args.command == "list":
        print(json.dumps(state))
        return 0

    state.setdefault("tx", {})[str(args.channel)] = args.label
    fd, temporary = tempfile.mkstemp(prefix=args.state.name, dir=args.state.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temporary, args.state)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
