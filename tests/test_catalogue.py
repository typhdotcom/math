from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from mathdocs.__main__ import main


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "pege"
        self.docs = self.project / "docs"
        self.docs.mkdir(parents=True)
        (self.project / "lakefile.toml").touch()
        self.home = self.project / "README.md"
        self.home.write_text("# Pege\n\nWhere **axioms** enter.\n")
        self.subject = self.docs / "splitting.md"
        self.subject.write_text("# Splitting\n\nWhen does a\n`p`-group split?\n")

    def catalogue(self, *args, status=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["catalogue", str(self.root), *map(str, args)])
        self.assertEqual(code, status, err.getvalue())
        return out.getvalue()

    def test_workspace_links_and_local_reachability(self):
        other = self.root / "other"
        other.mkdir()
        (other / "lakefile.lean").touch()
        (other / "README.md").write_text(
            "# Other\n\n[Pege](../pege) and [splitting](../pege/docs/splitting.md#proof).\n"
        )
        for name in (".hidden", "forks/dependency", "pege/.lake/packages/lib"):
            nested = self.root / name
            nested.mkdir(parents=True)
            (nested / "lakefile.toml").touch()
        (self.root / "alias").symlink_to(other)
        (self.docs / "REVIEW.md").touch()

        other_page, home, subject = json.loads(self.catalogue("--json"))
        self.assertEqual(
            other_page["links"], ["pege/README.md", "pege/docs/splitting.md"]
        )
        self.assertEqual(home["lead"], "Where axioms enter.")
        self.assertEqual(subject["lead"], "When does a p-group split?")
        self.assertFalse(subject["reachable"])
        self.assertIn("pege/docs/splitting.md [unreachable]", self.catalogue())
        self.home.write_text("# Pege\n\n[Splitting](docs/splitting.md)\n")
        self.assertTrue(json.loads(self.catalogue("--json"))[-1]["reachable"])

    def test_snapshot_tracks_only_catalogue_changes(self):
        snapshot = self.root / "catalogue.json"
        snapshot.write_text(self.catalogue("--json"))
        (self.project / "Proof.lean").touch()
        self.subject.write_text(self.subject.read_text() + "\n## Proof\n\nDetails.\n")
        self.assertEqual(self.catalogue("--check", snapshot), "")
        self.home.write_text("# Pege\n\nA new question.\n")
        self.subject.rename(self.docs / "new.md")
        self.assertEqual(
            self.catalogue("--check", snapshot, status=1).splitlines(),
            [
                "changed pege/README.md",
                "added pege/docs/new.md",
                "removed pege/docs/splitting.md",
            ],
        )

    def test_preserve_the_whole_opening_argument(self):
        lead = "A question. " * 20 + "Only when the subgroup is normal."
        self.home.write_text(f"# Pege\n\n{lead}\n\n## Proof\n\nDetails.\n")
        self.assertIn(lead, self.catalogue())
        self.home.write_text("# Pege\n\n## Proof\n\nDetails.\n")
        self.assertIsNone(json.loads(self.catalogue("--json"))[0]["lead"])

    def test_incomplete_scan_cannot_be_saved_as_a_catalogue(self):
        broken = self.root / "broken"
        broken.mkdir()
        (broken / "lakefile.lean").touch()
        self.assertIn("pege/README.md", self.catalogue(status=1))
        self.assertEqual(self.catalogue("--json", status=1), "")
