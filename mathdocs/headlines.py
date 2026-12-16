import json
from pathlib import Path

from .lean import LeanIndex, parse_lean_decls


def theorems(path: Path) -> dict[str, int]:
    return {
        ".".join(parts): line
        for parts, line, _ in parse_lean_decls(path, theorems_only=True)
    }


def check_headlines(index: LeanIndex, write: bool, changes: dict) -> list[str]:
    folder = index.root / "comparator"
    challenge = folder / "Challenge.lean"
    config = folder / "config.json"
    audit = folder / "axiom-audit.lean"
    if not any(
        p.exists() for p in (challenge, config, audit, folder / "Solution.lean")
    ):
        return []
    if folder.is_symlink():
        return [f"{folder}: expected a local directory"]
    for path in (challenge, folder / "Solution.lean", folder / "formalization.yaml"):
        if not path.is_file() or path.is_symlink():
            return [f"{path}: expected a regular file"]
    names = theorems(challenge)
    if not names:
        return [f"{challenge}: no theorem declarations found"]
    solutions = theorems(folder / "Solution.lean")
    errors = []
    for name, line in names.items():
        if name not in solutions:
            errors.append(f"{name}: missing from comparator/Solution.lean")
        if (challenge, line) not in index.cited:
            errors.append(
                f"{name}: link to the challenge declaration from README.md or docs/"
            )
    for name in solutions.keys() - names.keys():
        errors.append(f"{name}: missing from comparator/Challenge.lean")
    if errors:
        return errors

    settings = {
        "challenge_module": "comparator.Challenge",
        "solution_module": "comparator.Solution",
        "enable_nanoda": True,
        "permitted_axioms": ["propext", "Quot.sound", "Classical.choice"],
    }
    for path in (config, audit):
        if path.is_symlink():
            return [f"{path}: expected a regular file"]
        original = path.read_bytes() if path.exists() else None
        if path == config:
            if original is not None:
                data = json.loads(original)
                if not isinstance(data, dict):
                    return [f"{config}: expected a JSON object"]
                current = data.pop("theorem_names", None)
                if data != settings:
                    return [f"{config}: unexpected comparator settings"]
                if current == list(names):
                    continue
            replacement = (
                json.dumps(
                    {**settings, "theorem_names": list(names)},
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n"
            )
        else:
            replacement = "import comparator.Solution\n\n" + "".join(
                f"#print axioms {name}\n" for name in names
            )
            if original == replacement.encode():
                continue
            if original is not None and any(
                line
                and line != "import comparator.Solution"
                and not line.startswith("#print axioms ")
                for line in original.decode().splitlines()
            ):
                return [f"{audit}: contains custom code, refusing to replace it"]
        if write:
            changes[path] = (original, replacement)
        else:
            errors.append(f"{path}: run math-docs update")
    return errors
