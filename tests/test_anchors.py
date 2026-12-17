# Adapted from incomplete/nix/lean-anchors-test.py (Apache-2.0).
from pathlib import Path
import unittest
import tempfile

from mathdocs.anchors import Page, process_md
from mathdocs.lean import LeanIndex

LEAN = b"theorem alpha : True := trivial\n\ntheorem beta :\n    True := trivial\n"

OK = ("ok",)


def fix(after: str, line: int = 1):
    return ("fix", after, line)


def reject(line: int = 1):
    return ("reject", line)


# Each case is Markdown bytes and its outcome:
#   ok      --check passes and a write pass leaves the bytes alone;
#   fix     --check reports the line, a write pass yields exactly `after`,
#           which then passes --check;
#   reject  --check and the write pass both report the line and leave the
#           bytes alone.
CASES = [
    ("label form", "[`alpha`](A.lean#L1)\n", OK),
    ("title form", '[the theorem](A.lean#L3-L4 "lean:beta")\n', OK),
    ("label form refresh", "[`alpha`](A.lean#L9)\n", fix("[`alpha`](A.lean#L1)\n")),
    ("label form added", "[`beta`](A.lean)\n", fix("[`beta`](A.lean#L3-L4)\n")),
    (
        "title form refresh",
        'x [t](A.lean#L1 "lean:beta") y\n',
        fix('x [t](A.lean#L3-L4 "lean:beta") y\n'),
    ),
    ("plain file link", "[A.lean](A.lean) [`A.lean`](A.lean)\n", OK),
    ("ordinary tooltip", '[`alpha`](A.lean "a file")\n', OK),
    ("unknown symbol", "x\n\n[`gamma`](A.lean#L1)\n", reject(3)),
    ("missing file", "[`alpha`](B.lean#L1)\n", reject()),
    ("unmanaged fragment", "[text](A.lean#L1)\n", reject()),
    ("empty lean title", '[t](A.lean#L1 "lean:")\n', reject()),
    ("reference", "[`alpha`][r]\n\n[r]: A.lean#L1\n", reject(3)),
    ("reference title", '[x][r]\n\n[r]: A.lean "lean:alpha"\n', reject(3)),
    ("multiline before url", "[`alpha`](\nA.lean#L1)\n", reject()),
    ("multiline after url", "x\n\n[`alpha`](A.lean#L1\n)\n", reject(3)),
    ("multiline title", '[text](A.lean#L1\n "lean:alpha")\n', reject()),
    (
        "escaped masks multiline",
        "\\[`alpha`](A.lean#L1) [intentionally wrong](\nA.lean#L1)\n",
        reject(),
    ),
    ("query", "[`alpha`](A.lean?view=1#L999)\n", reject()),
    ("entity", "[`alpha`](A.le&#97;n#L999)\n", reject()),
    ("html", '<a href="A.lean#L1">alpha</a>\n', reject()),
    (
        "html data-href first",
        '<a data-href="README.md" href="A.lean#L999">alpha</a>\n',
        reject(),
    ),
    ("html entity", '<a href="A.le&#97;n#L999">alpha</a>\n', reject()),
    ("html comment", '<!-- <a href="A.lean#L999">alpha</a> -->\n', OK),
    ("html file link", '<a data-x="A.lean#L1" href="A.lean">alpha</a>\n', OK),
    ("escaped", "\\[`alpha`](A.lean)\n", OK),
    ("indented code", "para\n\n    [`alpha`](A.lean)\n", OK),
    ("fenced code", "```markdown\n[`alpha`](A.lean#L9)\n```\n", OK),
    ("inline code", "`[`alpha`](A.lean)` and ``[`alpha`](A.lean)``\n", OK),
    (
        "inline code with ]( before stale",
        "`example ](text` and [`alpha`](A.lean#L99)\n",
        fix("`example ](text` and [`alpha`](A.lean#L1)\n"),
    ),
    (
        "inline code with ]( before omitted",
        "`example ](text` and [`alpha`](A.lean)\n",
        fix("`example ](text` and [`alpha`](A.lean#L1)\n"),
    ),
    (
        "table",
        "| a | b |\n| - | - |\n| [`alpha`](A.lean#L2) | [`beta`](A.lean) |\n",
        fix(
            "| a | b |\n| - | - |\n| [`alpha`](A.lean#L1) | [`beta`](A.lean#L3-L4) |\n",
            3,
        ),
    ),
    (
        "table escaped pipe",
        "| a | b |\n| - | - |\n| `x\\|y` [`alpha`](A.lean) | [`alpha`](A.lean) |\n",
        fix(
            "| a | b |\n| - | - |\n"
            "| `x\\|y` [`alpha`](A.lean#L1) | [`alpha`](A.lean#L1) |\n",
            3,
        ),
    ),
    (
        "quoted list",
        "> - item\n>   [`alpha`](A.lean#L7)\n",
        fix("> - item\n>   [`alpha`](A.lean#L1)\n", 2),
    ),
    (
        "literal beside rendered",
        "\\[`alpha`](A.lean) [`alpha`](A.lean)\n",
        fix("\\[`alpha`](A.lean) [`alpha`](A.lean#L1)\n"),
    ),
    (
        "crlf",
        "# T\r\n\r\ntext  \r\n[`alpha`](A.lean#L5) \\[`beta`](A.lean)\r\n\r\n",
        fix("# T\r\n\r\ntext  \r\n[`alpha`](A.lean#L1) \\[`beta`](A.lean)\r\n\r\n", 4),
    ),
]


class AnchorTests(unittest.TestCase):
    def test_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "A.lean").write_bytes(LEAN)
            path = root / "README.md"
            index = LeanIndex(root)
            for name, text, outcome in CASES:
                with self.subTest(name=name):
                    path.write_bytes(text.encode())
                    page = Page.read(path)
                    kind = outcome[0]
                    _, errors = process_md(page, index, False)
                    result, problems = process_md(page, index, True)
                    self.assertEqual(path.read_bytes(), text.encode())
                    if kind == "ok":
                        self.assertEqual(errors, [])
                        self.assertIsNone(result)
                    else:
                        self.assertIn(f"README.md:{outcome[-1]}:", "\n".join(errors))
                    if kind == "reject":
                        self.assertIn(f"README.md:{outcome[-1]}:", "\n".join(problems))
                        self.assertIsNone(result)
                    else:
                        self.assertEqual(problems, [])
                    if kind == "fix":
                        self.assertEqual(result, outcome[1])
                        path.write_bytes(result.encode())
                        self.assertEqual(
                            process_md(Page.read(path), index, False), (None, [])
                        )

    def test_char_literal_double_quote_does_not_open_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lean = root / "Json.lean"
            lean.write_text(
                "namespace Droste.Json\n"
                "def escape (c : Char) : List Char :=\n"
                "  if c = '\"' then ['\\\\', '\"'] else [c]\n"
                "theorem parse_render (x : Nat) : x = x := rfl\n"
                "end Droste.Json\n",
                encoding="utf-8",
            )
            index = LeanIndex(root)
            span, err = index.resolve(lean, "Droste.Json.parse_render")
            self.assertIsNone(err)
            self.assertEqual(span, (4, 4))
