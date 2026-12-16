import argparse
import json
from pathlib import Path
import sys

from .lean import modules
from .project import catalogue, read_pages, validate


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="math-docs",
        description="Navigate and check a math project's documentation.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("list", "list maintained pages and their routes from README.md"),
        ("modules", "list Lean library modules and their documentation titles"),
        ("check", "check routes, local links and Lean signature links"),
        ("update", "refresh Lean signature links after validating all pages"),
    ]:
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument(
            "root",
            nargs="?",
            type=Path,
            default=Path.cwd(),
            help="project directory (default: current directory)",
        )
        if name in {"list", "modules"}:
            sub.add_argument(
                "--json", action="store_true", help="emit machine-readable records"
            )
        else:
            sub.add_argument(
                "--built",
                action="store_true",
                help="cross-check Lean declarations against Lake's .ilean files",
            )
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        if args.command in {"check", "update"}:
            errors = validate(root, write=args.command == "update", built=args.built)
            for error in errors:
                print(error, file=sys.stderr)
            return int(bool(errors))

        rows = (
            modules(root)
            if args.command == "modules"
            else catalogue(root, read_pages(root))
        )
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for row in rows:
                mark = "" if row.get("reachable", True) else " [unreachable]"
                print(f"{row['path']}{mark}  {row['title'] or ''}".rstrip())
        return 0
    except (OSError, ValueError) as exc:
        print(f"math-docs: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
