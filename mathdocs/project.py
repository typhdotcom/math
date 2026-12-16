from pathlib import Path
import subprocess
from urllib.parse import unquote, urlsplit

from .anchors import Page, process_md
from .lean import LeanIndex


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


def catalogue(root: Path, pages: dict[Path, Page]) -> list[dict]:
    edges = {}
    for path, page in pages.items():
        edges[path] = set()
        for href in page.links():
            url = urlsplit(href)
            if not url.path or url.scheme or url.netloc or url.path.startswith("/"):
                continue
            target = (path.parent / unquote(url.path)).resolve()
            if target.is_dir():
                target /= "README.md"
            if target in pages:
                edges[path].add(target)

    reached = set()
    pending = [root / "README.md"]
    while pending:
        path = pending.pop()
        if path not in reached:
            reached.add(path)
            pending.extend(edges[path])
    return [
        {
            "path": str(path.relative_to(root)),
            "title": page.title,
            "links": sorted(str(p.relative_to(root)) for p in edges[path]),
            "reachable": path in reached,
        }
        for path, page in pages.items()
    ]


def validate(root: Path, *, write: bool, built: bool) -> list[str]:
    pages = read_pages(root)
    errors = [
        f"{row['path']}: unreachable from README.md"
        for row in catalogue(root, pages)
        if not row["reachable"]
    ]
    index = LeanIndex(root, built)
    changes = {}
    for path, page in pages.items():
        replacement, problems = process_md(page, index, write)
        errors.extend(problems)
        if replacement is not None:
            changes[path] = replacement

    if errors:
        return errors
    result = subprocess.run(
        ["lychee", "--offline", "--no-progress", "--include-fragments", *pages],
        cwd=root,
    )
    if result.returncode:
        return ["offline link check failed"]

    # Resolve the whole project before touching any page.
    for path in changes:
        if path.is_symlink() or path.read_bytes() != pages[path].text.encode():
            return [f"{path}: changed during validation, retry"]
    for path, replacement in changes.items():
        path.write_bytes(replacement.encode("utf-8"))
        print(f"Updated {path.relative_to(root)}")
    return []
