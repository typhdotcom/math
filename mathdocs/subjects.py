"""Derive the README's reading list from the findings it introduces."""

import re
from textwrap import fill
from urllib.parse import quote

from .anchors import Page, process_md

OPEN = "<!-- subjects -->"
CLOSE = "<!-- /subjects -->"


def subjects(rows):
    """Include comparator subjects and the immediate neighbors of the opening."""
    selected = {}
    for key, row in rows.items():
        page = row["page"]
        for name, file in row["evidence"].items():
            if file == "comparator/Solution.lean":
                selected.setdefault(page, set()).add(name)
        for field in ("direct", "uses"):
            targets = row.get(field)
            if not isinstance(targets, list) or any(
                not isinstance(t, str) or t not in rows for t in targets
            ):
                raise ValueError(f"{key}: invalid {field} in findings index")
            for target in targets:
                other = rows[target]["page"]
                if page == "README.md":
                    selected.setdefault(other, set())
                if other == "README.md":
                    selected.setdefault(page, set())
    selected.pop("README.md", None)
    return selected


def region(home):
    start = end = None
    for token in home.tokens:
        if token.type != "html_block" or token.level:
            continue
        marker = token.content.strip()
        if marker == OPEN and start is None:
            start = token.map[1]
        elif marker == CLOSE and start is not None and end is None:
            end = token.map[0]
        elif marker in (OPEN, CLOSE):
            raise ValueError("README.md: expected one subjects block")
        elif start is not None and end is None and marker.startswith("<!-- finding:"):
            raise ValueError("README.md: finding inside subjects block")
    if start is not None and end is None:
        raise ValueError(f"README.md: missing {CLOSE}")
    return start, end


def escape(text):
    return re.sub(r"([\\`*_\[\]<>~])", r"\\\1", text)


def prepare_subjects(index, pages, rows, write):
    home = pages[index.root / "README.md"]
    start, end = region(home)
    selected = subjects(rows)
    if start is None:
        if selected:
            return [f"README.md: place {OPEN} and {CLOSE} on separate lines"]
        return []

    items = []
    for path, names in sorted(selected.items()):
        page = pages[index.root / path]
        if not page.title or not page.lead:
            return [f"{path}: expected a title and opening paragraph for README.md"]
        title = escape(page.title)
        lead = fill(
            escape(page.lead),
            width=76,
            initial_indent="  ",
            subsequent_indent="  ",
            break_long_words=False,
            break_on_hyphens=False,
        )
        items.append(f"- **[{title}]({quote(path)})**\\\n{lead}")
        for i, name in enumerate(sorted(names), 1):
            label = "Challenge statement" + (f" {i}" if len(names) > 1 else "")
            items.append(f'  [{label}](comparator/Challenge.lean "lean:{name}")')

    body = "\n".join(items)
    if body:
        linked, errors = process_md(Page.parse(home.path, body), index, True)
        if errors:
            return errors
        body = linked or body
    lines = home.text.splitlines(keepends=True)
    if "".join(lines[start:end]).strip() == body:
        return []
    if not write:
        return ["README.md: stale subjects, run math-docs update"]
    lines[start:end] = ["\n" + body + "\n\n" if body else "\n"]
    pages[home.path] = Page.parse(home.path, "".join(lines))
    return []
