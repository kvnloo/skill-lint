"""Command line: skill-lint <dir> [--config FILE] [limits] [--json]."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .config import load_config
from .lint import lint_tree


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="skill-lint", description="Lint agent skill directories (SKILL.md).")
    p.add_argument("root", nargs="?", default=".", help="directory containing skills (default: .)")
    p.add_argument("--config", help="TOML file (default: <root>/skill-lint.toml if present)")
    p.add_argument("--max-lines", type=int)
    p.add_argument("--max-chars", type=int)
    p.add_argument("--max-description", type=int)
    p.add_argument("--description-prefix")
    p.add_argument("--description-period", action="store_true", default=None)
    p.add_argument("--no-overlap", action="store_true")
    p.add_argument("--privacy-pattern", action="append", default=[], metavar="NAME=REGEX",
                   help="extra privacy pattern; repeatable")
    p.add_argument("--no-default-privacy", action="store_true", help="disable the built-in privacy patterns")
    p.add_argument("--allow-root", action="append", default=[], help="extra root symlinks may resolve into")
    p.add_argument("--json", action="store_true", help="emit issues as JSON")
    p.add_argument("--version", action="version", version=f"skill-lint {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root)
    if not root.is_dir():
        print(f"skill-lint: not a directory: {root}", file=sys.stderr)
        return 2
    try:
        cfg = load_config(args.config, root)
        over = {k: v for k, v in {
            "max_lines": args.max_lines, "max_chars": args.max_chars, "max_description": args.max_description,
            "description_prefix": args.description_prefix, "description_period": args.description_period,
        }.items() if v is not None}
        if args.no_overlap:
            over["overlap"] = False
        if args.no_default_privacy:
            over["privacy_defaults"] = False
        extra = dict(pair.split("=", 1) for pair in args.privacy_pattern if "=" in pair)
        if len(extra) != len(args.privacy_pattern):
            raise ValueError("--privacy-pattern needs NAME=REGEX")
        if extra:
            over["privacy_patterns"] = {**cfg.privacy_patterns, **extra}
        if args.allow_root:
            over["allowed_roots"] = cfg.allowed_roots + tuple(args.allow_root)
        cfg = replace(cfg, **over)
        cfg.privacy()
    except Exception as e:  # bad config or regex is a usage error, not a lint failure
        print(f"skill-lint: {e}", file=sys.stderr)
        return 2
    issues = lint_tree(root, cfg)
    if args.json:
        print(json.dumps([i.__dict__ for i in issues], indent=1))
    else:
        for i in issues:
            print(i)
        print(f"{len(issues)} issue(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
