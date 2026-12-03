from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config
from .io_adapters import AdapterError
from .service import apply_plan, create_plan, plan_as_dict, render_plan


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdante-label-sync",
        description="Synchronize desk labels to M-DANTE transmit channel labels.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", default="config.toml", help="TOML configuration path")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="Validate configuration and input files")
    validate.add_argument("--connect", action="store_true", help="Also query the Dante backend")

    plan = sub.add_parser("plan", help="Show changes without writing")
    plan.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    apply = sub.add_parser("apply", help="Apply planned changes")
    apply.add_argument("--write", action="store_true", help="Required safety switch")
    apply.add_argument(
        "--confirm-device",
        required=True,
        help="Must exactly match backend.device in the configuration",
    )

    watch = sub.add_parser("watch", help="Continuously reconcile labels")
    watch.add_argument("--write", action="store_true", help="Required safety switch")
    watch.add_argument("--confirm-device", required=True)
    watch.add_argument("--interval", type=float, default=10.0, help="Polling interval in seconds")
    watch.add_argument("--once", action="store_true", help="Run one reconciliation cycle")
    return parser


def _verify_write(config_device: str, write: bool, confirmation: str) -> None:
    if not write:
        raise ConfigError("Refusing to write without --write")
    if confirmation != config_device:
        raise ConfigError(
            "--confirm-device must exactly match backend.device; "
            f"expected {config_device!r}"
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        config = load_config(Path(args.config))
        if args.command == "validate":
            if args.connect:
                plan, _ = create_plan(config)
                print(f"Configuration and backend are valid for {plan.device}.")
            else:
                # Loading validates all structural settings. File existence is explicit here.
                for candidate in (config.source.path, config.mapping.path):
                    if candidate is not None and not candidate.exists():
                        raise ConfigError(f"Input file not found: {candidate}")
                print("Configuration is valid. Use --connect to query the backend.")
            return 0

        if args.command == "plan":
            plan, _ = create_plan(config)
            if args.json:
                print(json.dumps(plan_as_dict(plan), indent=2))
            else:
                render_plan(plan, sys.stdout)
            return 0

        if args.command == "apply":
            _verify_write(config.backend.device, args.write, args.confirm_device)
            plan, backend = create_plan(config)
            render_plan(plan, sys.stdout)
            if plan.changes:
                apply_plan(config, plan, backend)
            print(f"Applied {len(plan.changes)} change(s) to {plan.device}.")
            return 0

        if args.command == "watch":
            _verify_write(config.backend.device, args.write, args.confirm_device)
            if args.interval < 1:
                raise ConfigError("--interval must be at least 1 second")
            while True:
                plan, backend = create_plan(config)
                if plan.changes:
                    render_plan(plan, sys.stdout)
                    apply_plan(config, plan, backend)
                    print(f"Applied {len(plan.changes)} change(s) to {plan.device}.")
                if args.once:
                    return 0
                time.sleep(args.interval)

        raise AssertionError("unreachable")
    except (ConfigError, AdapterError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
