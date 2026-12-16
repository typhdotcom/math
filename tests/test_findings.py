import json
from pathlib import Path
import tempfile
import unittest

from mathdocs.blueprint import findings
from mathdocs.findings import INDEX, SOURCE
from mathdocs.project import validate


def report():
    return {
        "nodes": [
            dict(
                id="a",
                kind="theorem",
                tags=[],
                assessment=dict(
                    proof="complete", statement="complete", axiomLike=False
                ),
            ),
            dict(id="q", kind="proposition", tags=["question"], assessment={}),
        ],
        "statements": [
            dict(id=dict(node="a"), texts=["A result."], decls=["A.a"]),
            dict(id=dict(node="q"), texts=["Does it generalize?"], decls=[]),
        ],
        "sources": [dict(name="A.a", module="A", direct=[])],
        "uses": [{"from": "q", "to": "a", "issue": None, "origin": "manual"}],
        "diagnostics": [],
    }


class CaptureTests(unittest.TestCase):
    def test_missing_or_weaker_evidence(self):
        data = report()
        data["nodes"][0]["assessment"]["proof"] = "unfinished"
        with self.assertRaisesRegex(ValueError, "unfinished"):
            findings(data)
        data["statements"][0]["decls"] = []
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            findings(data)

    def test_deduction_and_question(self):
        data = report()
        self.assertEqual(findings(data)["q"]["kind"], "question")
        data["nodes"][1].update(kind="corollary", tags=[])
        self.assertEqual(findings(data)["q"]["uses"], ["a"])
        data["uses"][0]["to"] = "missing"
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            findings(data)
        data["uses"] = []
        with self.assertRaisesRegex(ValueError, "premises"):
            findings(data)

    def test_direct_edges_ignore_order_and_manual_edges(self):
        data = report()
        data["nodes"][1] = dict(data["nodes"][0], id="q")
        data["statements"][1]["decls"] = ["A.q"]
        data["sources"].append(dict(name="A.q", module="A", direct=[]))
        data["sources"][0]["direct"] = ["A.q"]
        rows = findings(data)
        self.assertEqual(rows["a"]["direct"], ["q"])
        self.assertEqual(rows["q"]["direct"], [])
        self.assertEqual(rows["q"]["uses"], ["a"])


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "README.md"
        self.index = self.root / INDEX
        self.index.parent.mkdir()
        (self.root / SOURCE).write_text("chapter")
        (self.root / "A.lean").write_text("theorem A.a : True := trivial\n")
        self.home.write_text(
            "# Title\n\n<!-- finding:a -->\n\n<!-- /finding -->\n\n"
            '[Proof](A.lean "lean:A.a")\n\n'
            "<!-- finding:q -->\n\n<!-- /finding -->\n"
        )
        self.rows = findings(report())

    def check(self, write=False, fresh=None):
        return validate(self.root, built=False, write=write, fresh=fresh)

    def publish(self):
        self.assertEqual(self.check(True, self.rows), [])

    def test_update_preserves_links_and_checks_drift_offline(self):
        self.publish()
        self.assertIn("A.lean#L1", self.home.read_text())
        self.assertIn("A result.", self.home.read_text())
        self.assertNotIn("A result.", self.index.read_text())
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check(fresh=self.rows), [])
        self.home.write_text(self.home.read_text().replace("A result.", "A guess."))
        self.assertTrue(self.check())
        self.assertTrue(self.check(fresh=self.rows))
        self.publish()
        (self.root / SOURCE).write_text("changed")
        self.assertTrue(self.check())
        self.publish()
        data = json.loads(self.index.read_text())
        data["findings"]["a"]["evidence"] = {}
        self.index.write_text(json.dumps(data))
        self.assertTrue(self.check())

    def test_coverage_in_both_directions(self):
        before = self.home.read_text()
        self.assertIn("no matching finding", self.check(True, {"a": self.rows["a"]})[0])
        self.home.write_text(before.split("<!-- finding:q")[0])
        self.assertIn("no placement", self.check(True, self.rows)[0])
        self.assertFalse(self.index.exists())
        self.assertNotIn("A result.", self.home.read_text())

    def test_require_local_evidence_and_challenge_coverage(self):
        self.home.write_text(self.home.read_text().replace(' "lean:A.a"', ""))
        self.assertIn("cite A.lean", self.check(True, self.rows)[0])
        comparator = self.root / "comparator"
        comparator.mkdir()
        (comparator / "Challenge.lean").write_text(
            "theorem Headline.x : True := by sorry\n"
        )
        self.assertTrue(
            any("no finding backed" in e for e in self.check(True, self.rows))
        )

    def test_no_generated_links_or_duplicate_placements(self):
        self.rows["a"]["text"] = "[Lost](missing.md)"
        self.assertIn("links outside", self.check(True, self.rows)[0])
        self.home.write_text(self.home.read_text() * 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.check(True, self.rows)
