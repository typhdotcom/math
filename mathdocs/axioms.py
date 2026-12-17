"""Execute a Lean axiom-audit file under --trust=0 and enforce comparator/config.json."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

DEPENDS_RE = re.compile(r"^'(.+)' depends on axioms: \[([^\]]+)\]$")
NO_AXIOMS_RE = re.compile(r"^'(.+)' does not depend on any axioms$")


def load_config(config_path: Path) -> tuple[list[str], set[str]]:
    if not config_path.is_file():
        raise ValueError(f"{config_path}: expected a regular file")
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{config_path}: expected a JSON object")
    theorem_names = data.get("theorem_names")
    if (
        not isinstance(theorem_names, list)
        or not theorem_names
        or not all(isinstance(n, str) and n.strip() for n in theorem_names)
    ):
        raise ValueError(f"{config_path}: expected non-empty string list theorem_names")
    permitted = data.get("permitted_axioms")
    if not isinstance(permitted, list) or not all(
        isinstance(a, str) and a.strip() for a in permitted
    ):
        raise ValueError(f"{config_path}: expected string list permitted_axioms")
    return theorem_names, set(permitted)


def unwrap_axiom_lines(output: str) -> list[str]:
    """Rejoin Lean's line-wrapped `#print axioms` records."""
    records: list[str] = []
    for raw in output.splitlines():
        if not raw.strip():
            continue
        if raw[0].isspace() and records:
            prev = records[-1]
            sep = "" if prev.endswith("[") else " "
            records[-1] = prev + sep + raw.strip()
        else:
            records.append(raw.strip())
    normalized = []
    for rec in records:
        rec = re.sub(r"\[\s+", "[", rec)
        rec = re.sub(r"\s+\]", "]", rec)
        rec = re.sub(r"\s*,\s*", ", ", rec)
        normalized.append(rec)
    return normalized


def parse_axiom_output(output: str) -> tuple[dict[str, list[str]], list[str]]:
    decls: dict[str, list[str]] = {}
    errors: list[str] = []
    for record in unwrap_axiom_lines(output):
        m_dep = DEPENDS_RE.match(record)
        if m_dep:
            name = m_dep.group(1)
            axioms = [a.strip() for a in m_dep.group(2).split(",")]
            if not axioms or any(not a for a in axioms):
                errors.append(f"unexpected axiom audit output: {record}")
                continue
            decls[name] = axioms
            continue
        m_none = NO_AXIOMS_RE.match(record)
        if m_none:
            decls[m_none.group(1)] = []
            continue
        errors.append(f"unexpected axiom audit output: {record}")
    return decls, errors


def check_axiom_output(
    output: str,
    theorem_names: list[str],
    permitted_axioms: set[str],
    *,
    require_theorems: bool = True,
) -> list[str]:
    decls, errors = parse_axiom_output(output)
    if not decls and not errors:
        errors.append("axiom audit produced no '#print axioms' output")
    for decl, axioms in decls.items():
        forbidden = [a for a in axioms if a not in permitted_axioms]
        if forbidden:
            errors.append(f"{decl}: unpermitted axiom(s): {', '.join(forbidden)}")
    if require_theorems:
        for name in theorem_names:
            if name not in decls:
                errors.append(f"{name}: missing from axiom audit output")
    return errors


def _lean_env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    if (root / "lean-toolchain").is_file() and shutil.which(
        "elan", path=env.get("PATH")
    ):
        lean = subprocess.check_output(
            ["elan", "which", "lean"], cwd=root, env=env, text=True
        ).strip()
        if lean:
            env["PATH"] = f"{Path(lean).parent}:{env.get('PATH', '')}"
    return env


def audit_axioms(
    root: Path,
    audit_file: Path | None = None,
    config_path: Path | None = None,
    *,
    require_theorems: bool = True,
) -> tuple[str, list[str]]:
    audit = (
        root / "comparator" / "axiom-audit.lean"
        if audit_file is None
        else (audit_file if audit_file.is_absolute() else root / audit_file)
    )
    config = (
        root / "comparator" / "config.json"
        if config_path is None
        else (config_path if config_path.is_absolute() else root / config_path)
    )
    if not audit.is_file():
        raise ValueError(f"{audit}: expected a regular file")
    theorem_names, permitted_axioms = load_config(config)
    env = _lean_env(root)
    proc = subprocess.run(
        ["lake", "env", "lean", "--trust=0", str(audit)],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        details = [f"{audit}: lean --trust=0 exited with code {proc.returncode}"]
        if proc.stderr.strip():
            details.append(proc.stderr.strip())
        if proc.stdout.strip():
            details.append(proc.stdout.strip())
        return proc.stdout, details
    errors: list[str] = []
    if proc.stderr.strip():
        errors.append(f"unexpected stderr from lean: {proc.stderr.strip()}")
    errors.extend(
        check_axiom_output(
            proc.stdout,
            theorem_names,
            permitted_axioms,
            require_theorems=require_theorems,
        )
    )
    return proc.stdout, errors
