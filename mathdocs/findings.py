"""Place findings in reader-facing pages and check their evidence offline."""

import hashlib
import json
import re

from .anchors import Page, make_parser
from .headlines import theorems

SOURCE = "docs/Blueprint.lean"
INDEX = "docs/findings.json"


def placements(pages):
    blocks = {}
    for path, page in pages.items():
        start = None
        for t in page.tokens:
            if t.type != "html_block" or t.level:
                continue
            marker = t.content.strip()
            if start is not None and marker in {
                "<!-- subjects -->",
                "<!-- /subjects -->",
            }:
                raise ValueError(f"{path}: subjects block overlaps finding {key}")
            if marker.startswith("<!-- finding:"):
                match = re.fullmatch(r"<!-- finding:([\w.-]+) -->", marker)
                if not match or start is not None or match[1] in blocks:
                    raise ValueError(f"{path}: invalid or duplicate {marker}")
                key, start = match[1], t.map[1]
            elif marker == "<!-- /finding -->":
                if start is None:
                    raise ValueError(f"{path}: unmatched {marker}")
                blocks[key] = (path, start, t.map[0])
                start = None
        if start is not None:
            raise ValueError(f"{path}: unclosed finding {key}")
    return blocks


def prepare_findings(root, pages, changes, *, fresh=None, write=False):
    """Stage the published paragraphs before deriving navigation from them."""
    source, index = root / SOURCE, root / INDEX
    blocks = placements(pages)
    if not (blocks or source.exists() or index.exists() or fresh is not None):
        return {}, []
    if source.is_symlink() or index.is_symlink() or not source.is_file():
        return {}, [f"Expected local {SOURCE} and {INDEX}"]
    old = index.read_bytes() if index.exists() else None
    errors = []
    if fresh is None:
        if old is None:
            return {}, [f"Missing {INDEX}, run blueprint --update"]
        saved = json.loads(old)
        if not isinstance(saved, dict) or not isinstance(saved.get("findings"), dict):
            return {}, [f"Invalid {INDEX}"]
        rows = saved["findings"]
        if any(
            not isinstance(r, dict) or not isinstance(r.get("evidence"), dict)
            for r in rows.values()
        ):
            return {}, [f"Invalid {INDEX} evidence"]
    else:
        rows = {
            k: {a: v for a, v in row.items() if a != "text"} for k, row in fresh.items()
        }

    for k in sorted(rows.keys() - blocks.keys()):
        errors.append(f"{k}: no placement in README.md or docs/")
    for k in sorted(blocks.keys() - rows.keys()):
        errors.append(f"{k}: no matching finding")
    if errors:
        return {}, errors

    edits = {}
    prose = {}
    evidence = set()
    for k, (path, start, end) in blocks.items():
        row = rows[k]
        for name, file in row["evidence"].items():
            if not isinstance(file, str):
                return {}, [f"Invalid {INDEX} evidence for {name}"]
            evidence.add((name, file))
        current = "".join(pages[path].text.splitlines(keepends=True)[start:end]).strip()
        text = fresh[k]["text"] if fresh is not None else current
        tokens = make_parser().parse(text)
        if [t.type for t in tokens] != [
            "paragraph_open",
            "inline",
            "paragraph_close",
        ] or any(
            t.type in {"html_inline", "link_open", "image"} for t in tokens[1].children
        ):
            errors.append(
                f"{k}: expected one paragraph, keep links outside the finding"
            )
        prose[k] = " ".join(text.split())
        if " ".join(current.split()) != prose[k]:
            if write:
                edits.setdefault(path, []).append((start, end, text))
            else:
                errors.append(f"{path}: stale finding {k}, run blueprint --update")
    challenge = root / "comparator/Challenge.lean"
    if challenge.is_file():
        for name in theorems(challenge):
            if (name, "comparator/Solution.lean") not in evidence:
                errors.append(f"{name}: no finding backed by the comparator solution")
    chapter = source.read_bytes()

    def snapshot():
        payload = json.dumps([rows, prose], sort_keys=True).encode()
        digest = hashlib.sha256(chapter + payload).hexdigest()
        return {"digest": digest, "findings": dict(sorted(rows.items()))}

    # Verify the original evidence and prose before accepting a layout-only move.
    if fresh is None and saved != snapshot():
        return {}, [f"Stale {INDEX} or rendered prose, run blueprint --update"]
    for k, (path, _, _) in blocks.items():
        rows[k]["page"] = str(path.relative_to(root))
    expected = snapshot()
    if old is None or json.loads(old) != expected:
        if write:
            changes[index] = (
                old,
                json.dumps(expected, indent=2, ensure_ascii=False) + "\n",
            )
        else:
            command = "math-docs update" if fresh is None else "blueprint --update"
            errors.append(f"Stale {INDEX}, run {command}")
    for path, replacements in edits.items():
        lines = pages[path].text.splitlines(keepends=True)
        for start, end, text in sorted(replacements, reverse=True):
            lines[start:end] = ["\n" + text + "\n\n"]
        pages[path] = Page.parse(path, "".join(lines))
    return rows, errors


def check_evidence(root, rows, citations):
    errors = []
    for key, row in rows.items():
        page = root / row["page"]
        for name, file in row["evidence"].items():
            if (page, root / file, name) not in citations:
                errors.append(f"{page}: cite {file} with lean:{name} for {key}")
    return errors
