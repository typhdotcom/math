# Adapted from incomplete/nix/lean-anchors.py (Apache-2.0).
from dataclasses import dataclass
from html.parser import HTMLParser
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.rules_inline.link import link as link_rule

from .lean import LeanIndex

TITLE_PREFIX = "lean:"
USAGE_HINT = 'use single-line [`symbol`](path.lean) or [text](path.lean "lean:symbol")'
MANAGED_URL_RE = re.compile(r"^([^\s#?%&\\<>()]+\.lean)(?:#[A-Za-z0-9-]*)?$")
SYMBOL_RE = re.compile(r"^[^\s`/]+$")
NEWLINE_RE = re.compile(r"\r\n?|\n")


def lean_target(href: str):
    if not href or href.startswith("#"):
        return None
    parts = urlsplit(href)
    if parts.scheme or parts.netloc or not unquote(parts.path).endswith(".lean"):
        return None
    return parts


def located_link(state, silent: bool) -> bool:
    start, first = state.pos, len(state.tokens)
    if not link_rule(state, silent):
        return False
    if not silent:
        end, src = state.pos, state.src
        opener = next(t for t in state.tokens[first:] if t.type == "link_open")
        dest = None
        p = state.md.helpers.parseLinkLabel(state, start, True) + 1
        if end > p and src[p] == "(":
            p += 1
            while p < end and src[p] in " \t\n":
                p += 1
            res = state.md.helpers.parseLinkDestination(src, p, end)
            if res.ok:
                dest = (p, res.pos)
        opener.meta["span"] = (start, end)
        opener.meta["dest"] = dest
    return True


def make_parser() -> MarkdownIt:
    md = MarkdownIt("commonmark").enable(["table", "strikethrough"])
    md.inline.ruler.at("link", located_link)
    return md


def align(content: str, line: str, base: int, cursor: int) -> list[int] | None:
    # Inline content is its source line minus container prefixes and cell
    # delimiters; table cells also drop the backslash of `\|`.
    for start in range(cursor, len(line) - len(content) + 1):
        out, j = [], start
        for ch in content:
            if j < len(line) and line[j] == ch:
                out.append(base + j)
                j += 1
            elif ch == "|" and line.startswith("\\|", j):
                out.append(base + j + 1)
                j += 2
            else:
                break
        else:
            return out
    return None


class AnchorHrefs(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag == "a":
            self.hrefs.extend(v or "" for k, v in attrs if k == "href")

    handle_startendtag = handle_starttag


@dataclass
class Page:
    path: Path
    text: str
    tokens: list
    references: dict

    @classmethod
    def read(cls, path: Path):
        return cls.parse(path, path.read_bytes().decode("utf-8"))

    @classmethod
    def parse(cls, path: Path, text: str):
        env = {}
        tokens = make_parser().parse(text, env)
        return cls(path, text, tokens, env.get("references", {}))

    @property
    def title(self):
        for i, token in enumerate(self.tokens):
            if token.type == "heading_open" and token.tag == "h1":
                return plain_text(self.tokens[i + 1])
        return None

    @property
    def lead(self):
        """First top-level paragraph in the opening section."""
        for i, token in enumerate(self.tokens):
            if token.level != 0:
                continue
            if token.type == "heading_open" and token.tag != "h1":
                break
            if token.type == "paragraph_open":
                if text := plain_text(self.tokens[i + 1]):
                    return text
        return None

    def links(self):
        for token in self.tokens:
            for child in token.children or [token]:
                if child.type == "link_open":
                    yield child.attrGet("href") or ""
                elif child.type in {"html_inline", "html_block"}:
                    yield from html_links(child.content)


def plain_text(token):
    parts = []
    for child in token.children:
        if child.type in {"text", "code_inline"}:
            parts.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
    return "".join(parts).strip()


def html_links(content):
    parser = AnchorHrefs()
    parser.feed(content)
    parser.close()
    return parser.hrefs


def process_md(
    page: Page, index: LeanIndex, write: bool
) -> tuple[str | None, list[str]]:
    md_path, text = page.path, page.text
    errors: list[str] = []
    edits: list[tuple[int, int, str]] = []

    # markdown-it numbers lines after normalizing every line ending to \n.
    line_spans, pos = [], 0
    for m in NEWLINE_RE.finditer(text):
        line_spans.append((pos, m.start()))
        pos = m.end()
    line_spans.append((pos, len(text)))
    cursors: dict[int, int] = {}

    def err(line: int, href: str, msg: str) -> None:
        errors.append(f"{md_path}:{line}: {href}: {msg}")

    def_hrefs: set[str] = set()
    for label, ref in page.references.items():
        href = ref.get("href", "")
        title = ref.get("title") or ""
        if lean_target(href) and ("#" in href or title.startswith(TITLE_PREFIX)):
            def_hrefs.add(href)
            err(
                (ref.get("map") or [0])[0] + 1,
                f"[{label}]: {href}",
                f"reference-style Lean symbol/line links are unsupported; {USAGE_HINT}",
            )

    def check_html(content: str, line: int) -> None:
        for href in html_links(content):
            if lean_target(href) and "#" in href:
                err(
                    line,
                    href,
                    f"HTML <a> Lean line links are unsupported; {USAGE_HINT}",
                )

    def locate(tok) -> list[list[int] | None]:
        out = []
        for i, cline in enumerate(tok.content.split("\n")):
            ln = tok.map[0] + i if tok.map else -1
            if not 0 <= ln < len(line_spans):
                out.append(None)
                continue
            s, e = line_spans[ln]
            cur = cursors.get(ln, 0)
            offs = align(cline, text[s:e], s, cur) if cur >= 0 else None
            if offs is None:
                cursors[ln] = -1
            elif offs:
                cursors[ln] = offs[-1] + 1 - s
            out.append(offs)
        return out

    def check_link(tok, children, i: int, offsets) -> None:
        opener = children[i]
        href = opener.attrGet("href") or ""
        title = opener.attrGet("title")
        if lean_target(href) is None:
            return
        content = tok.content
        ls, le = opener.meta.get("span", (0, 0))
        li = content.count("\n", 0, ls)
        col = ls - (content.rfind("\n", 0, ls) + 1)
        line = (tok.map[0] if tok.map else 0) + li + 1
        close = next(
            (
                j
                for j in range(i + 1, len(children))
                if children[j].type == "link_close"
            ),
            len(children),
        )
        label = children[i + 1 : close]

        symbol: str | None = None
        if title is not None:
            if title.startswith(TITLE_PREFIX):
                symbol = title[len(TITLE_PREFIX) :].strip()
                if not symbol:
                    err(
                        line, href, f"empty symbol after '{TITLE_PREFIX}'; {USAGE_HINT}"
                    )
                    return
        elif (
            len(label) == 1
            and label[0].type == "code_inline"
            and SYMBOL_RE.match(label[0].content)
            and not label[0].content.endswith(".lean")
        ):
            symbol = label[0].content
        if symbol is None:
            if "#" in href:
                err(line, href, f"unmanaged fragment on .lean link; {USAGE_HINT}")
            return

        dest = opener.meta.get("dest")
        if dest is None:
            if href not in def_hrefs:
                err(line, href, f"reference-style Lean symbol/line link; {USAGE_HINT}")
            return
        if "\n" in content[ls:le]:
            err(line, href, f"multiline Lean symbol/line link; {USAGE_HINT}")
            return
        line_offs = offsets[li]
        ds, de = dest
        if line_offs is None:
            err(line, href, "cannot locate this link in the source; " + USAGE_HINT)
            return
        d0 = col + (ds - ls)
        s, e = line_offs[d0], line_offs[d0 + (de - ds) - 1] + 1
        raw = text[s:e]
        if raw != content[ds:de]:
            err(line, href, "cannot locate this link in the source; " + USAGE_HINT)
            return
        m_url = MANAGED_URL_RE.match(raw)
        if m_url is None:
            err(line, href, f"unsupported Lean symbol/line link; {USAGE_HINT}")
            return

        rel_path = m_url.group(1)
        lean_file = (md_path.parent / rel_path).resolve()
        if not lean_file.is_file():
            errors.append(f"{md_path}:{line}: missing file '{rel_path}'")
            return
        span, why = index.resolve(lean_file, symbol)
        if why is not None or span is None:
            errors.append(f"{md_path}:{line}: {rel_path}: {why}")
            return
        index.citations.add((md_path, lean_file, symbol))
        s_ln, e_ln = span
        want = f"{rel_path}#L{s_ln}" + ("" if s_ln == e_ln else f"-L{e_ln}")
        if raw == want:
            return
        if write:
            edits.append((s, e, want))
        else:
            err(line, raw, f"expected {want} for '{symbol}'")

    for tok in page.tokens:
        line = tok.map[0] + 1 if tok.map else 1
        if tok.type == "html_block":
            check_html(tok.content, line)
        if tok.type != "inline" or not tok.children:
            continue
        offsets = locate(tok)
        for i, child in enumerate(tok.children):
            if child.type == "html_inline":
                check_html(child.content, line)
            elif child.type == "link_open":
                check_link(tok, tok.children, i, offsets)

    if write and not errors and edits:
        out, prev = [], 0
        for s, e, rep in sorted(edits):
            out += [text[prev:s], rep]
            prev = e
        out.append(text[prev:])
        return "".join(out), errors
    return None, errors
