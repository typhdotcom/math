import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mathdocs.lean import modules
from mathdocs.project import catalogue, read_pages, validate


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="project (test) ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "README.md"
        self.docs = self.root / "docs"
        self.docs.mkdir()
        self.page = self.docs / "topic.md"
        self.home.write_text("# Library\n\n[Topic](docs/topic.md)\n")

    def test_routes(self):
        self.page.write_text("[Further][ref]\n\n[ref]: more%20detail.md#proof\n")
        (self.docs / "more detail.md").write_text("# Proof\n\n[Back](topic.md)\n")
        (self.root / "REVIEW.md").write_text("[Broken](missing)\n")
        (self.docs / "AGENTS.md").write_text("[Broken](missing)\n")
        self.assertEqual(validate(self.root, write=False, built=False), [])
        (self.root / "RELATED.md").write_text("# Stray\n")
        self.assertTrue(
            any(
                "unmanaged Markdown" in e
                for e in validate(self.root, write=False, built=False)
            )
        )
        (self.root / "RELATED.md").unlink()
        self.home.write_text("See `docs/topic.md` or `[Topic](docs/topic.md)`.\n")
        rows = catalogue(self.root, read_pages(self.root))
        self.assertEqual(
            [r["path"] for r in rows if not r["reachable"]],
            ["docs/more detail.md", "docs/topic.md"],
        )
        self.assertEqual(len(validate(self.root, write=False, built=False)), 2)

    def test_batch_update(self):
        (self.root / "A.lean").write_text(
            "/- /- theorem ignored -/ -/\nnamespace A\n@[expose] public section\n"
            "  public theorem same\n    (x : Nat) : x = x := rfl\nend\nend A\n"
            "namespace B\ntheorem same : True := trivial\nend B\n"
        )
        old = self.home.read_bytes() + b'\n[the result](A.lean#L9 "lean:A.same")\n'
        self.home.write_bytes(old)
        self.page.write_text("[`same`](../A.lean)\n")
        errors = validate(self.root, write=True, built=False)
        self.assertIn("ambiguous", errors[0])
        self.assertEqual(self.home.read_bytes(), old)
        self.page.write_text("[Back](../README.md#absent)\n")
        self.assertTrue(validate(self.root, write=True, built=False))
        self.assertEqual(self.home.read_bytes(), old)
        self.page.write_text("[`B.same`](../A.lean)\n")
        self.assertEqual(validate(self.root, write=True, built=False), [])
        self.assertEqual(self.home.read_bytes(), old.replace(b"#L9", b"#L4-L5"))
        self.assertEqual(self.page.read_text(), "[`B.same`](../A.lean#L9)\n")
        self.assertEqual(validate(self.root, write=False, built=False), [])

    def test_links_include_the_claim_after_local_bindings(self):
        (self.root / "A.lean").write_text(
            "theorem example_claim :\n"
            "    haveI : Fact (Nat.Prime 3) := ⟨Nat.prime_three⟩\n"
            "    let n := 3\n"
            "    Nat.Prime n := by\n"
            "  exact Nat.prime_three\n"
        )
        self.page.write_text("[`example_claim`](../A.lean)\n")
        self.assertEqual(validate(self.root, write=True, built=False), [])
        self.assertIn("A.lean#L1-L4", self.page.read_text())

    def test_many_claims_share_one_check(self):
        folder = self.root / "comparator"
        folder.mkdir()
        (folder / "formalization.yaml").write_text('version: "v0.3"\n')
        self.page.write_text("[`Headline.a`](../comparator/Challenge.lean)\n")
        challenge = folder / "Challenge.lean"
        solution = folder / "Solution.lean"
        config = folder / "config.json"
        audit = folder / "axiom-audit.lean"
        challenge.write_text(
            "namespace Headline\ntheorem a : True := by sorry\n"
            "theorem b : True := by sorry\nend Headline\n"
        )
        solution.write_text("theorem Headline.a : True := trivial\n")

        def update():
            return validate(self.root, write=True, built=False)

        errors = update()
        self.assertTrue(any("missing from" in e for e in errors))
        self.assertTrue(any("link to" in e for e in errors))
        self.assertFalse(config.exists())
        self.assertNotIn("#L", self.page.read_text())
        solution.write_text(
            solution.read_text() + "theorem Headline.b : True := trivial\n"
        )
        self.home.write_text(
            self.home.read_text() + '[B](comparator/Challenge.lean "lean:Headline.b")\n'
            "[Audit](comparator/axiom-audit.lean)\n"
        )
        self.page.write_text(
            self.page.read_text() + "[Config](../comparator/config.json)\n"
        )
        before = self.home.read_text()
        self.home.write_text(before + "[Typo](comparator/config.json.bak)\n")
        self.assertEqual(update(), ["offline link check failed"])
        self.assertFalse(config.exists())
        self.assertFalse(audit.exists())
        self.home.write_text(before)
        self.assertEqual(update(), [])
        self.assertEqual(
            json.loads(config.read_text())["theorem_names"],
            ["Headline.a", "Headline.b"],
        )
        self.assertEqual(audit.read_text().count("#print axioms"), 2)
        self.assertEqual(validate(self.root, write=False, built=False), [])
        data = json.loads(config.read_text())
        data["theorem_names"].pop()
        config.write_text(json.dumps(data))
        self.assertTrue(validate(self.root, write=False, built=False))
        self.assertEqual(update(), [])
        data["permitted_axioms"].append("sorryAx")
        config.write_text(json.dumps(data))
        self.assertTrue(update())

    def test_metadata(self):
        (self.root / "lakefile.toml").write_text(
            '[[lean_lib]]\nname="A"\nsrcDir="src"\n'
        )
        source = self.root / "src/A/Test.lean"
        source.parent.mkdir(parents=True)
        source.write_text(
            "/-!\n# An example\n-/\nnamespace A\ntheorem foo : True := trivial\nend A\n"
        )
        self.page.write_text("[`A.foo`](../src/A/Test.lean#L5)\n")
        self.assertEqual(
            modules(self.root),
            [{"module": "A.Test", "path": "src/A/Test.lean", "title": "An example"}],
        )

        def check():
            return validate(self.root, write=False, built=True)

        self.assertIn("lake build", check()[0])
        artifact = self.root / ".lake/build/lib/lean/A/Test.ilean"
        artifact.parent.mkdir(parents=True)

        def record(line):
            artifact.write_text(
                json.dumps(
                    {
                        "module": "A.Test",
                        "decls": {"A.foo": [0, 0, 4, 28, line, 8, line, 11]},
                    }
                )
            )

        with patch("mathdocs.lean.run") as lake:
            lake.return_value.returncode = 0
            record(2)
            self.assertIn("Lean metadata", check()[0])
            record(4)
            os.utime(artifact, (1, 1))
            self.assertEqual(check(), [])
            self.assertEqual(
                lake.call_args.args[0],
                ["lake", "--rehash", "--no-build", "build", "+A.Test:ilean"],
            )
            self.assertEqual(lake.call_args.kwargs["cwd"], self.root)
            lake.return_value.returncode = 1
            lake.return_value.stdout = ""
            lake.return_value.stderr = "out of date"
            self.assertIn("out of date", check()[0])

    def test_requires_opening_lead_paragraph(self):
        self.page.write_text("# Topic\n\n## Section\n\nBody text.\n")
        errors = validate(self.root, write=False, built=False)
        self.assertTrue(
            any(
                "docs/topic.md: missing opening overview paragraph" in e for e in errors
            )
        )
        self.page.write_text(
            "# Topic\n\n> Quoted warning only.\n\n## Section\n\nBody text.\n"
        )
        errors = validate(self.root, write=False, built=False)
        self.assertTrue(
            any(
                "docs/topic.md: missing opening overview paragraph" in e for e in errors
            )
        )
        self.page.write_text(
            "# Topic\n\nOverview paragraph for the catalogue.\n\n## Section\n\nBody.\n"
        )
        self.assertEqual(validate(self.root, write=False, built=False), [])
