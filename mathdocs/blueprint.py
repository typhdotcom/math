"""Run the Lean adapter in a cached Lake project outside the proof tree."""

import fcntl
import json
import os
from pathlib import Path
import subprocess


def prioritize_local_lean_path(root: Path, lean_path: str) -> str:
    """Put the project's own Lean build directory ahead of dependency paths."""
    local_lib = str(root / ".lake" / "build" / "lib" / "lean")
    entries = [p for p in lean_path.strip().split(os.pathsep) if p and p != local_lib]
    return os.pathsep.join([local_lib, *entries])


def capture(root: Path, chapter: str) -> dict:
    sources = Path(os.environ["MATH_BLUEPRINT_SOURCES"])
    version = (sources / "lean-toolchain").read_text().strip()
    if (root / "lean-toolchain").read_text().strip() != version:
        raise ValueError(f"Blueprint requires {version}")
    lean = subprocess.check_output(["elan", "which", "lean"], cwd=root, text=True)
    env = dict(os.environ, PATH=f"{Path(lean.strip()).parent}:{os.environ['PATH']}")
    project_path = subprocess.check_output(
        ["lake", "env", "printenv", "LEAN_PATH"], cwd=root, env=env, text=True
    )
    cache = (
        Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "math-blueprint"
    )
    cache.mkdir(parents=True, exist_ok=True)
    work = cache / sources.name
    with (cache / f"{sources.name}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (work / ".ready").exists():
            work.mkdir(exist_ok=True)
            subprocess.run(["cp", "-r", f"{sources}/.", work], check=True)
            subprocess.run(["chmod", "-R", "u+w", work], check=True)
            (work / ".ready").touch()
        report = work / "findings.json"
        report.unlink(missing_ok=True)
        extractor = Path(__file__).with_name("Capture.lean").read_text()
        (work / "Findings.lean").write_text(chapter + "\n" + extractor)
        env.update(
            LEAN_PATH=prioritize_local_lean_path(root, project_path),
            MATH_REPORT=str(report),
        )
        subprocess.run(
            ["lake", "-q", "--log-level=error", "lean", "Findings.lean"],
            cwd=work,
            env=env,
            check=True,
        )
        return json.loads(report.read_text())


def findings(report: dict) -> dict:
    """Translate Blueprint realizations into a reading graph."""
    if report["diagnostics"]:
        raise ValueError(f"Blueprint diagnostics: {report['diagnostics']}")
    sources = {r["name"]: r for r in report["sources"]}
    rows = {}
    for node in report["nodes"]:
        key = node["id"]
        statements = [s for s in report["statements"] if s["id"]["node"] == key]
        texts = [t for s in statements for t in s["texts"] if t.strip()]
        if len(texts) != 1:
            raise ValueError(f"{key}: expected one statement for readers")
        names = {d for s in statements for d in s["decls"]}
        kind = "question" if "question" in node["tags"] else node["kind"]
        if names:
            role = "implementation" if kind == "definition" else "proof"
            assessment = node["assessment"]
            if (
                kind == "question"
                or assessment["axiomLike"]
                or assessment[role] != "complete"
                or assessment["statement"] != "complete"
            ):
                raise ValueError(f"{key}: review {kind} evidence {assessment}")
        elif kind not in {"question", "corollary"}:
            raise ValueError(f"{key}: missing evidence for {kind}")
        evidence = {}
        for name in sorted(names):
            if name not in sources:
                raise ValueError(f"{key}: no native check for {name}")
            evidence[name] = sources[name]["module"].replace(".", "/") + ".lean"
        rows[key] = dict(kind=kind, text=texts[0].strip(), evidence=evidence, uses=[])
    for edge in report["uses"]:
        start, end = edge["from"], edge["to"]
        if edge["issue"] or start not in rows or end not in rows:
            raise ValueError(f"Unresolved premise: {edge}")
        if edge["origin"] == "manual":
            rows[start]["uses"].append(end)
    for key, row in rows.items():
        row["uses"] = sorted(set(row["uses"]))
        if row["kind"] == "corollary" and not row["evidence"] and not row["uses"]:
            raise ValueError(f"{key}: deduction needs premises")
        deps = {d for name in row["evidence"] for d in sources[name]["direct"]}
        row["direct"] = sorted(
            k for k, r in rows.items() if k != key and deps.intersection(r["evidence"])
        )
    return rows
