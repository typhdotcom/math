# Adapted from incomplete/nix/lean-anchors.py (Apache-2.0).
import json
import re
from subprocess import run
import tomllib
from pathlib import Path

DECL_RE = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)*(?:(?:public|private|protected|noncomputable|partial|unsafe|scoped)\s+)*"
    r"(theorem|lemma|def|abbrev|inductive|structure|class|instance|opaque|axiom)\s+([^\s:({⦃\[]+)"
)
SCOPE_OPEN_RE = re.compile(
    r"^(?:@\[[^\]]*\]\s*)*(?:(?:noncomputable|public|private|meta)\s+)*(namespace|section|mutual)(?:\s+([^\s]+))?\s*$"
)
SCOPE_END_RE = re.compile(r"^end(?:\s+([^\s]+))?\s*$")


def clean_part(part: str) -> str:
    return part.removeprefix("«").removesuffix("»")


def split_name(name: str) -> list[str]:
    return [clean_part(p) for p in name.split(".") if p]


def strip_comments(src: str) -> str:
    out: list[str] = []
    i, n, block = 0, len(src), 0
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if block > 0:
            if ch == "/" and nxt == "-":
                block += 1
                out.append("  ")
                i += 2
            elif ch == "-" and nxt == "/":
                block -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
        elif ch == "/" and nxt == "-":
            block = 1
            out.append("  ")
            i += 2
        elif ch == "-" and nxt == "-":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == "'" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            if (
                i + 2 < n
                and src[i + 1] != "\\"
                and src[i + 1] != "\n"
                and src[i + 2] == "'"
            ):
                out.append("' '")
                i += 3
            elif i + 3 < n and src[i + 1] == "\\":
                end = src.find("'", i + 3)
                nl = src.find("\n", i + 1)
                if end != -1 and (nl == -1 or end < nl) and end - i <= 7:
                    out.append("'" + " " * (end - i - 1) + "'")
                    i = end + 1
                else:
                    out.append(ch)
                    i += 1
            else:
                out.append(ch)
                i += 1
        elif ch == '"':
            out.append(ch)
            i += 1
            while i < n:
                c = src[i]
                out.append(c if c in '"\n' else " ")
                i += 1
                if c == "\\" and i < n:
                    out.append("\n" if src[i] == "\n" else " ")
                    i += 1
                elif c == '"':
                    break
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def sig_end_line(lines: list[str], start_idx: int, name_end_col: int) -> int:
    depth = 0
    binding = False
    last_nonblank = start_idx
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        col = name_end_col if idx == start_idx else 0
        if idx > start_idx and depth == 0:
            stripped = line.lstrip(" ")
            if not stripped:
                return last_nonblank + 1
            if len(line) == len(stripped) or stripped.startswith("|"):
                return last_nonblank + 1
        if line.strip():
            last_nonblank = idx
        i, n = col, len(line)
        while i < n:
            ch = line[i]
            if ch == '"':
                i += 1
                while i < n:
                    if line[i] == "\\":
                        i += 2
                    elif line[i] == '"':
                        i += 1
                        break
                    else:
                        i += 1
                continue
            if ch in "([{⦃":
                depth += 1
            elif ch in ")]}⦄":
                depth = max(0, depth - 1)
            elif depth == 0:
                # A proposition can start with local instances or definitions.
                if (i == 0 or line[i - 1].isspace()) and line.startswith(
                    ("have ", "haveI ", "let ", "letI "), i
                ):
                    binding = True
                if line.startswith(":=", i):
                    if binding:
                        binding = False
                        i += 2
                        continue
                    return idx + 1
                if (
                    line.startswith("where", i)
                    and (i == 0 or not (line[i - 1].isalnum() or line[i - 1] == "_"))
                    and (
                        i + 5 == n or not (line[i + 5].isalnum() or line[i + 5] == "_")
                    )
                ):
                    return idx + 1
            i += 1
    return last_nonblank + 1


def parse_lean_decls(
    lean_path: Path, *, theorems_only=False
) -> list[tuple[list[str], int, int]]:
    clean = strip_comments(lean_path.read_text(encoding="utf-8"))
    lines = clean.splitlines()
    scopes: list[tuple[str, list[str]]] = []
    decls: list[tuple[list[str], int, int]] = []

    for idx, raw in enumerate(lines):
        s = raw.strip()
        if not s:
            continue
        m_open = SCOPE_OPEN_RE.match(s)
        if m_open:
            kind, arg = m_open.group(1), m_open.group(2)
            parts = split_name(arg) if arg else []
            if kind == "namespace":
                for p in parts:
                    scopes.append(("ns", [p]))
            elif kind == "section":
                scopes.append(("sec", parts))
            else:
                scopes.append(("mut", []))
            continue
        m_end = SCOPE_END_RE.match(s)
        if m_end:
            arg = m_end.group(1)
            if not arg:
                if scopes:
                    scopes.pop()
            else:
                for _ in split_name(arg) if scopes and scopes[-1][0] == "ns" else [arg]:
                    if scopes:
                        scopes.pop()
            continue
        m_decl = DECL_RE.match(raw)
        if m_decl and (not theorems_only or m_decl[1] in {"theorem", "lemma"}):
            raw_name = m_decl.group(2)
            parts = split_name(raw_name)
            if parts and parts[0] == "_root_":
                full_parts = parts[1:]
            else:
                ns_prefix = [p for kind, ps in scopes if kind == "ns" for p in ps]
                full_parts = ns_prefix + parts
            end_ln = sig_end_line(lines, idx, m_decl.end(2))
            decls.append((full_parts, idx + 1, end_ln))
    return decls


def resolve_symbol(
    decls: list[tuple[list[str], int, int]], symbol: str
) -> tuple[tuple[int, int] | None, str | None]:
    want = split_name(symbol)
    if not want:
        return None, "empty Lean symbol"
    exact = [(s, e) for parts, s, e in decls if parts == want]
    if len(exact) == 1:
        return exact[0], None
    k = len(want)
    suffix = [
        (parts, s, e) for parts, s, e in decls if len(parts) >= k and parts[-k:] == want
    ]
    spans = sorted({(s, e) for _, s, e in suffix})
    if len(spans) == 1:
        return spans[0], None
    if not spans:
        return None, f"symbol '{symbol}' not found"
    names = ", ".join(".".join(parts) for parts, _, _ in suffix)
    return None, f"symbol '{symbol}' is ambiguous ({names})"


def libraries(root: Path):
    with (root / "lakefile.toml").open("rb") as f:
        package = tomllib.load(f)
    for lib in package.get("lean_lib", []):
        src = (root / package.get("srcDir", ".") / lib.get("srcDir", ".")).resolve()
        if not src.is_relative_to(root):
            raise ValueError(f"{src}: library outside project")
        for name in lib.get("roots", [lib["name"]]):
            yield src, src.joinpath(*name.split("."))


def modules(root: Path):
    """Inventory conventional Lake library trees, even before the first build."""
    entries = {}
    for src, base in libraries(root):
        for path in [base.with_suffix(".lean"), *base.rglob("*.lean")]:
            if (
                not path.is_file()
                or path.is_symlink()
                or not path.resolve().is_relative_to(src)
            ):
                continue
            name = ".".join(path.relative_to(src).with_suffix("").parts)
            text = path.read_text(encoding="utf-8")
            block = re.search(r"/-!(.*?)-/", text, re.S)
            title = re.search(r"^# (.+)$", block[1].strip(), re.M) if block else None
            entries[name] = {
                "module": name,
                "path": str(path.relative_to(root)),
                "title": title[1].strip() if title else None,
            }
    return [entries[k] for k in sorted(entries)]


class LeanIndex:
    def __init__(self, root: Path, built: bool = False):
        self.root = root
        self.built = built
        self.sources = {}
        self.targets = {}
        self.cited = set()
        self.citations = set()

    def artifact(self, path: Path):
        src = next(
            (
                src
                for src, base in libraries(self.root)
                if path == base.with_suffix(".lean") or path.is_relative_to(base)
            ),
            self.root,
        )
        rel = path.relative_to(src)
        artifact = self.root / ".lake/build/lib/lean" / rel.with_suffix(".ilean")
        return ".".join(rel.with_suffix("").parts), artifact

    @staticmethod
    def compiled(module, artifact):
        data = json.loads(artifact.read_bytes())
        if data.get("module") != module or not isinstance(data.get("decls"), dict):
            raise ValueError(f"unexpected Lean metadata in {artifact}")
        decls = []
        for name, loc in data["decls"].items():
            # Lean's LSP selection range starts at the declaration name, after its docstring.
            if (
                not isinstance(loc, list)
                or len(loc) != 8
                or not isinstance(loc[4], int)
            ):
                raise ValueError(f"unsupported declaration range in {artifact}")
            decls.append((split_name(name), loc[4] + 1, loc[4] + 1))
        return decls

    def resolve(self, path: Path, symbol: str):
        if not path.is_relative_to(self.root):
            return None, "Lean declaration outside project"
        if path not in self.sources:
            self.sources[path] = parse_lean_decls(path)
        span, error = resolve_symbol(self.sources[path], symbol)
        if span and self.built:
            self.targets.setdefault(path, {})[symbol] = span[0]
        if span:
            self.cited.add((path, span[0]))
        return span, error

    def check_built(self):
        if not self.targets:
            return []
        targets = {path: self.artifact(path) for path in self.targets}
        missing = [
            f"missing {artifact.relative_to(self.root)}; run lake build"
            for _, artifact in targets.values()
            if not artifact.is_file()
        ]
        if missing:
            return missing
        # Cached metadata can predate the checkout. Check all linked modules
        # together so Lake traverses the dependency graph once.
        facets = sorted({f"+{name}:ilean" for name, _ in targets.values()})
        result = run(
            ["lake", "--rehash", "--no-build", "build", *facets],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            return [
                "Lake could not confirm current metadata; run lake build\n"
                + (result.stdout + result.stderr).strip()
            ]
        errors = []
        for path, (module, artifact) in targets.items():
            try:
                decls = self.compiled(module, artifact)
            except (OSError, ValueError) as exc:
                errors.append(str(exc))
                continue
            for symbol, line in self.targets[path].items():
                compiled, why = resolve_symbol(decls, symbol)
                if why:
                    errors.append(f"{path}: Lean metadata: {why}")
                elif compiled[0] != line:
                    errors.append(
                        f"{path}: '{symbol}' starts at line {compiled[0]} in Lean metadata, {line} in source"
                    )
        return errors
