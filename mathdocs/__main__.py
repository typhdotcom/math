import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from .axioms import audit_axioms
from .lean import modules
from .project import catalogue, read_pages, validate, workspace_catalogue


def check_snapshot(snapshot: Path, rows: list[dict]) -> int:
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    if not isinstance(saved, list) or not all(
        isinstance(row, dict) and isinstance(row.get("path"), str) for row in saved
    ):
        raise ValueError(f"{snapshot}: expected catalogue --json output")
    before = {row["path"]: row for row in saved}
    if len(before) != len(saved):
        raise ValueError(f"{snapshot}: duplicate paths")
    after = {row["path"]: row for row in rows}
    for path in sorted(before.keys() | after.keys()):
        if path not in before:
            print(f"added {path}")
        elif path not in after:
            print(f"removed {path}")
        elif before[path] != after[path]:
            print(f"changed {path}")
    return int(before != after)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="math-docs",
        description="Navigate and check a math project's documentation.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    if "MATH_BLUEPRINT_SOURCES" in os.environ:
        bp = commands.add_parser("blueprint", help="check or publish findings")
        bp.add_argument("root", type=Path, nargs="?", default=Path.cwd())
        bp.add_argument("--update", action="store_true", help="publish the chapter")
    workspace = commands.add_parser(
        "catalogue", help="browse the Lean projects in a workspace"
    )
    workspace.add_argument(
        "root",
        type=Path,
        nargs="?",
        default=Path.cwd(),
        help="directory containing projects",
    )
    output = workspace.add_mutually_exclusive_group()
    output.add_argument(
        "--json", action="store_true", help="emit machine-readable records"
    )
    output.add_argument(
        "--check",
        type=Path,
        metavar="FILE",
        help="report changes since a saved JSON catalogue",
    )
    for name, help_text in [
        ("list", "list maintained pages and their routes from README.md"),
        ("modules", "list Lean library modules and their documentation titles"),
        ("check", "check findings, routes, local links and Lean signature links"),
        (
            "update",
            "refresh findings, comparator config and Lean links after validating",
        ),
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
    axioms_cmd = commands.add_parser(
        "axioms",
        help="run comparator/axiom-audit.lean under --trust=0 and enforce comparator/config.json",
    )
    axioms_cmd.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=Path.cwd(),
        help="project directory (default: current directory)",
    )
    axioms_cmd.add_argument(
        "--audit-file",
        type=Path,
        default=None,
        help="Lean file to run under --trust=0 (default: comparator/axiom-audit.lean)",
    )
    axioms_cmd.add_argument(
        "--config",
        type=Path,
        default=None,
        help="comparator config JSON (default: comparator/config.json)",
    )
    axioms_cmd.add_argument(
        "--no-require-theorems",
        action="store_true",
        help="check permitted_axioms without requiring every theorem_names entry to appear",
    )
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        if args.command == "axioms":
            stdout, errors = audit_axioms(
                root,
                audit_file=args.audit_file,
                config_path=args.config,
                require_theorems=not args.no_require_theorems,
            )
            if stdout.strip() and not errors:
                print(stdout, end="" if stdout.endswith("\n") else "\n")
            for error in errors:
                print(error, file=sys.stderr)
            return int(bool(errors))
        if args.command in {"check", "update", "blueprint"}:
            if args.command == "blueprint":
                from .blueprint import capture, findings
                from .findings import SOURCE

                chapter = root / SOURCE
                if chapter.is_symlink() or chapter.parent.is_symlink():
                    raise ValueError(f"Expected local {SOURCE}")
                original = chapter.read_text()
                fresh = findings(capture(root, original))
                if original != chapter.read_text():
                    raise ValueError(f"{SOURCE} changed during capture, retry")
                errors = validate(root, write=args.update, built=True, fresh=fresh)
            else:
                errors = validate(
                    root, write=args.command == "update", built=args.built
                )
            for error in errors:
                print(error, file=sys.stderr)
            return int(bool(errors))

        errors = []
        if args.command == "catalogue":
            rows, errors = workspace_catalogue(root)
            for error in errors:
                print(error, file=sys.stderr)
            if errors and (args.json or args.check):
                return 1
            if args.check:
                return check_snapshot(args.check, rows)
        elif args.command == "modules":
            rows = modules(root)
        else:
            rows = catalogue(root, read_pages(root))
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for row in rows:
                mark = "" if row.get("reachable", True) else " [unreachable]"
                title = row["title"] or ""
                if title.casefold() == row.get("project", "").casefold():
                    title = ""
                print(f"{row['path']}{mark}  {title}".rstrip())
                if row.get("lead"):
                    print(f"  {row['lead']}")
        return int(bool(errors))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"math-docs: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
