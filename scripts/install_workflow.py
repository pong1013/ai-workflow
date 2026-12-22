#!/usr/bin/env python3
"""Bootstrap a reviewed complete Workflow version without an existing update Skill."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ai-workflow/scripts"))
from workflow_version import (  # noqa: E402
    InstallationError, apply_install, installation_status, preview_install,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--legacy-source", type=Path)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash")
    args = parser.parse_args()
    if args.status:
        if args.source or args.legacy_source or args.apply or args.plan_hash:
            parser.error("--status cannot be combined with installation options")
        result = installation_status(args.codex_home)
    else:
        if not args.source or bool(args.plan_hash) != args.apply:
            parser.error("installation requires --source; --apply requires --plan-hash")
        if args.apply:
            result = apply_install(args.source, args.codex_home, args.plan_hash, args.legacy_source)
        else:
            result = preview_install(args.source, args.codex_home, args.legacy_source)
    print(json.dumps(result, indent=2))
    if result["status"] == "blocked":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (InstallationError, OSError, ValueError) as error:
        raise SystemExit(f"Workflow installation failed: {error}") from None
