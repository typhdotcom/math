from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

from .anchors import Page, process_md
from .findings import check_evidence, prepare_findings
from .headlines import check_headlines
from .lean import LeanIndex
from .subjects import prepare_subjects


def read_pages(root: Path) -> dict[Path, Page]:
    home = root / "README.md"
    if not home.is_file() or home.is_symlink():
        raise ValueError(f"{home}: expected a regular file")
    pages = {home: Page.read(home)}
    docs = root / "docs"
    if docs.is_symlink():
        raise ValueError(f"{docs}: expected a local directory")
    for path in sorted(docs.rglob("*.md")):
        if path.name in {"AGENTS.md", "CLAUDE.md", "REVIEW.md"} or any(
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
    errors.extend(prepare_subjects(index, pages, rows, write))
    errors.extend(
        f"{row['path']}: unreachable from README.md"
        for row in catalogue(root, pages)
        if not row["reachable"]
    )
    for path, page in pages.items():
        replacement, problems = process_md(page, index, write)
        errors.extend(problems)
        before = original_pages[path].text
        after = replacement if replacement is not None else page.text
        if before != after:
            changes[path] = (before.encode(), after)
    errors.extend(check_evidence(root, rows, index.citations))
    errors.extend(check_headlines(index, write, changes))
    if errors:
        return errors
    # A renamed subject can leave a broken link in the previous reading list.
    # Check the proposed README in the same directory so relative links resolve.
    command = ["lychee", "--offline", "--no-progress", "--include-fragments"]
    home = root / "README.md"
    if home in changes:
        with NamedTemporaryFile(dir=root, suffix=".md") as tmp:
            tmp.write(changes[home][1].encode())
            tmp.flush()
            result = subprocess.run(
                [*command, tmp.name, *[p for p in pages if p != home]], cwd=root
            )
    else:
        result = subprocess.run([*command, *pages], cwd=root)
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
