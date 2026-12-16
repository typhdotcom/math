"""Place findings in reader-facing pages and check their evidence offline."""

import hashlib
import json
import re

from .anchors import make_parser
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


def check_findings(root, pages, citations, changes, *, fresh=None, write=False):
    source, index = root / SOURCE, root / INDEX
    blocks = placements(pages)
    if not (blocks or source.exists() or index.exists() or fresh is not None):
        return []
    if source.is_symlink() or index.is_symlink() or not source.is_file():
        return [f"Expected local {SOURCE} and {INDEX}"]
    old = index.read_bytes() if index.exists() else None
    errors = []
    if fresh is None:
        if old is None:
            return [f"Missing {INDEX}, run blueprint --update"]
        saved = json.loads(old)
        if not isinstance(saved, dict) or not isinstance(saved.get("findings"), dict):
            return [f"Invalid {INDEX}"]
        rows = saved["findings"]
        if any(
            not isinstance(r, dict) or not isinstance(r.get("evidence"), dict)
            for r in rows.values()
        ):
            return [f"Invalid {INDEX} evidence"]
    else:
        rows = {
            k: {a: v for a, v in row.items() if a != "text"} for k, row in fresh.items()
        }

    for k in sorted(rows.keys() - blocks.keys()):
        errors.append(f"{k}: no placement in README.md or docs/")
    for k in sorted(blocks.keys() - rows.keys()):
        errors.append(f"{k}: no matching finding")
    if errors:
        return errors

    edits = {}
    prose = {}
    evidence = set()
    for k, (path, start, end) in blocks.items():
        row = rows[k]
        if fresh is not None:
            row["page"] = str(path.relative_to(root))
        elif row.get("page") != str(path.relative_to(root)):
            errors.append(f"{k}: moved to {path}, run blueprint --update")
        for name, file in row["evidence"].items():
            if not isinstance(file, str):
                return [f"Invalid {INDEX} evidence for {name}"]
            if (path, root / file, name) not in citations:
                errors.append(f"{path}: cite {file} with lean:{name} for {k}")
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
    payload = json.dumps([rows, prose], sort_keys=True).encode()
    digest = hashlib.sha256(source.read_bytes() + payload).hexdigest()
    expected = {"digest": digest, "findings": dict(sorted(rows.items()))}
    if old is None or json.loads(old) != expected:
        if write:
            changes[index] = (
                old,
                json.dumps(expected, indent=2, ensure_ascii=False) + "\n",
            )
        else:
            errors.append(f"Stale {INDEX} or rendered prose, run blueprint --update")
    for path, replacements in edits.items():
        # Link updates change only URLs, so the original line ranges still apply.
        text = changes[path][1] if path in changes else pages[path].text
        lines = text.splitlines(keepends=True)
        for start, end, text in sorted(replacements, reverse=True):
            lines[start:end] = ["\n" + text + "\n\n"]
        changes[path] = (pages[path].text.encode(), "".join(lines))
    return errors
