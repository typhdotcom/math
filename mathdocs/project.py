from contextlib import ExitStack
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import quote, unquote, urlsplit

from .anchors import Page, process_md
from .findings import check_evidence, prepare_findings
from .headlines import check_headlines
from .lean import LeanIndex


IGNORED_MD_NAMES = {"AGENTS.md", "CLAUDE.md", "REVIEW.md"}
IGNORED_TOP_DIRS = {"deps", "target", "node_modules", "result"}


def stray_markdown(root: Path) -> list[str]:
    """Report Markdown files outside README.md and docs/."""
    strays = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        if rel.parts[0] in IGNORED_TOP_DIRS:
            continue
        if path.name in IGNORED_MD_NAMES:
            continue
        if rel == Path("README.md") or rel.parts[0] == "docs":
            continue
        strays.append(
            f"{rel}: unmanaged Markdown outside README.md and docs/; "
            "consolidate into docs/ or remove"
        )
    return strays


def read_pages(root: Path) -> dict[Path, Page]:
    home = root / "README.md"
    if not home.is_file() or home.is_symlink():
        raise ValueError(f"{home}: expected a regular file")
    pages = {home: Page.read(home)}
    docs = root / "docs"
    if docs.is_symlink():
        raise ValueError(f"{docs}: expected a local directory")
    for path in sorted(docs.rglob("*.md")):
        if path.name in IGNORED_MD_NAMES or any(
            part.startswith(".") for part in path.relative_to(docs).parts
        ):
            continue
        if path.is_symlink():
            raise ValueError(f"{path}: expected a regular file")
        if path.is_file():
            pages[path] = Page.read(path)
    return pages


def page_targets(page: Page):
    for href in page.links():
        url = urlsplit(href)
        if not url.path or url.scheme or url.netloc or url.path.startswith("/"):
            continue
        target = (page.path.parent / unquote(url.path)).resolve()
        yield target / "README.md" if target.is_dir() else target


def catalogue(root: Path, pages: dict[Path, Page], *, workspace=False) -> list[dict]:
    owners = {
        path: path.relative_to(root).parts[0] if workspace else "." for path in pages
    }
    edges = {
        path: {p for p in page_targets(page) if p in pages}
        for path, page in pages.items()
    }

    reached = set()
    pending = [root / owner / "README.md" for owner in set(owners.values())]
    while pending:
        path = pending.pop()
        if path not in reached:
            reached.add(path)
            # A citation from another project cannot repair a missing local route.
            pending.extend(p for p in edges[path] if owners[p] == owners[path])
    return [
        {
            **({"project": owners[path], "lead": page.lead} if workspace else {}),
            "path": str(path.relative_to(root)),
            "title": page.title,
            "links": sorted(str(p.relative_to(root)) for p in edges[path]),
            "reachable": path in reached,
        }
        for path, page in pages.items()
    ]


def workspace_catalogue(root: Path) -> tuple[list[dict], list[str]]:
    pages = {}
    errors = []
    for project in sorted(root.iterdir()):
        if project.name.startswith(".") or project.is_symlink() or not project.is_dir():
            continue
        if any(
            (project / name).is_file() for name in ("lakefile.toml", "lakefile.lean")
        ):
            try:
                pages.update(read_pages(project))
            except (OSError, ValueError) as exc:
                errors.append(f"{project.name}: {exc}")
    return catalogue(root, pages, workspace=True), errors


def validate(root: Path, *, write: bool, built: bool, fresh=None) -> list[str]:
    original_pages = read_pages(root)
    pages = original_pages.copy()
    changes = {}
    index = LeanIndex(root, built)
    rows, errors = prepare_findings(root, pages, changes, fresh=fresh, write=write)
    if errors:
        return errors
    errors.extend(stray_markdown(root))
    errors.extend(
        f"{row['path']}: unreachable from README.md"
        for row in catalogue(root, pages)
        if not row["reachable"]
    )
    errors.extend(
        f"{path.relative_to(root)}: missing opening overview paragraph before first subheading"
        for path, page in pages.items()
        if not page.lead
    )
    for path, page in pages.items():
        replacement, problems = process_md(page, index, write)
        errors.extend(problems)
        before = original_pages[path].text
        after = replacement if replacement is not None else page.text
        if before != after:
            changes[path] = (before.encode(), after)
    errors.extend(index.check_built())
    errors.extend(check_evidence(root, rows, index.citations))
    errors.extend(check_headlines(index, write, changes))
    if errors:
        return errors
    # Check outgoing and incoming links against the same proposed files.
    # Sibling copies preserve relative links, including on the first publish.
    command = ["lychee", "--offline", "--no-progress", "--include-fragments"]
    with ExitStack() as stack:
        staged = {}
        for path, (_, replacement) in changes.items():
            tmp = stack.enter_context(
                NamedTemporaryFile(dir=path.parent, suffix=path.suffix)
            )
            tmp.write(replacement.encode())
            tmp.flush()
            staged[path] = tmp.name
            # Lychee leaves URL path punctuation such as parentheses unescaped.
            uri = quote(str(path), safe="/!$&'()*+,;=:@[]^|")
            source = re.escape("file://" + uri)
            target = Path(tmp.name).as_uri()
            command.extend(["--remap", f"^{source}([?#].*)?$ {target}$1"])
        command.extend(staged.get(p, p) for p in pages)
        result = subprocess.run(command, cwd=root)
    if result.returncode:
        return ["offline link check failed"]

    # Resolve the whole project before touching any page.
    for path, (original, _) in changes.items():
        if (
            path.is_symlink()
            or (path.read_bytes() if path.exists() else None) != original
        ):
            return [f"{path}: changed during validation, retry"]
    for path, (_, replacement) in changes.items():
        path.write_bytes(replacement.encode("utf-8"))
        print(f"Updated {path.relative_to(root)}")
    return []
