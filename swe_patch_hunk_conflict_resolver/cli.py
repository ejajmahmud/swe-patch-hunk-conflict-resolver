"""CLI entrypoint for swe-patch-hunk-conflict-resolver."""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from .core import PatchConflictError, resolve_agent_patches


def _build_demo_patches() -> Dict[str, Dict[str, str]]:
    clean_disjoint = {
        "coder_imports": (
            "--- a/service.py\n"
            "+++ b/service.py\n"
            "@@ -1,3 +1,4 @@\n"
            " import logging\n"
            "+import time\n"
            " \n"
            " def start():\n"
        ),
        "coder_timeout": (
            "--- a/service.py\n"
            "+++ b/service.py\n"
            "@@ -8,3 +8,3 @@\n"
            " def fetch():\n"
            "-    return call()\n"
            "+    return call(timeout=5)\n"
            " # end\n"
        ),
    }
    overlapping = {
        "agent_alpha": (
            "--- a/auth.py\n"
            "+++ b/auth.py\n"
            "@@ -10,3 +10,3 @@\n"
            " def verify(tok):\n"
            "-    return tok == 'dev'\n"
            "+    return hmac_check(tok)\n"
            " # auth\n"
        ),
        "agent_beta": (
            "--- a/auth.py\n"
            "+++ b/auth.py\n"
            "@@ -10,3 +10,3 @@\n"
            " def verify(tok):\n"
            "-    return tok == 'dev'\n"
            "+    return jwt_decode(tok)\n"
            " # auth\n"
        ),
    }
    return {"disjoint_rebase": clean_disjoint, "semantic_clash": overlapping}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="swe-patch-hunk-conflict-resolver",
        description="Detect and resolve overlapping unified-diff hunks from parallel coding agents.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in multi-agent patch merge demos")
    parser.add_argument("--input", type=str, help="Path to JSON file mapping agent_id -> unified diff")
    parser.add_argument(
        "--strategy",
        choices=("fail-on-overlap", "prefer-first", "prefer-minimal"),
        default="fail-on-overlap",
        help="Resolution strategy when overlapping semantic hunks occur",
    )
    args = parser.parse_args(argv)

    if args.demo:
        demos = _build_demo_patches()
        out = {
            name: resolve_agent_patches(diffs, strategy=args.strategy).to_dict()
            for name, diffs in demos.items()
        }
        print(json.dumps({"demo": True, "scenarios": out}, indent=2))
        return 0

    if not args.input:
        parser.error("Provide --input <patches.json> or --demo")

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not all(isinstance(v, str) for v in payload.values()):
            raise PatchConflictError("Input JSON must map agent_id strings to unified-diff strings")
        result = resolve_agent_patches(payload, strategy=args.strategy)
    except (OSError, json.JSONDecodeError, PatchConflictError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result.to_dict(), indent=2))
    return 0 if result.clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
