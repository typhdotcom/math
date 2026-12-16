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
        self.assertIn("math-blueprint --update", self.check()[0])
        self.assertIn("math-blueprint --update", self.check(fresh=self.rows)[0])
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

    def split_subject(self):
        self.subject = self.root / "docs/answers.md"
        text = self.home.read_text()
        start = text.index("<!-- finding:q")
        self.subject.write_text("# Generalizations\n\n" + text[start:])
        self.home.write_text(text[:start] + "<!-- subjects -->\n\n<!-- /subjects -->\n")

    def test_routes_use_newly_published_lead_and_survive_rename(self):
        self.split_subject()
        self.publish()
        self.assertIn("[Generalizations](docs/answers.md)", self.home.read_text())
        self.assertIn("Does it generalize?", self.home.read_text())
        self.assertEqual(self.check(), [])
        self.rows["q"]["text"] = "What if we weaken the hypothesis?"
        self.subject = self.subject.rename(self.root / "docs/weaker case.md")
        self.publish()
        readme = self.home.read_text()
        self.assertIn("docs/weaker%20case.md", readme)
        self.assertNotIn("answers.md", readme)
        self.assertIn("What if we weaken the hypothesis?", readme)
        self.assertEqual(self.check(), [])

    def test_offline_refresh_and_no_partial_writes(self):
        self.split_subject()
        self.publish()
        before = self.home.read_bytes()
        old_index = self.index.read_bytes()
        self.subject.write_text(
            "# **Open** question\n\nRead the [argument](../README.md) for `x`.\n\n"
            + self.subject.read_text().split("\n", 2)[2]
        )
        self.assertIn("stale subjects", self.check()[0])
        (self.root / "docs/orphan.md").write_text("Forgotten")
        self.assertTrue(self.check(write=True))
        self.assertEqual(self.home.read_bytes(), before)
        (self.root / "docs/orphan.md").unlink()
        self.assertEqual(self.check(write=True), [])
        self.assertIn("[Open question]", self.home.read_text())
        self.assertIn("Read the argument for x.", self.home.read_text())
        self.assertEqual(self.index.read_bytes(), old_index)
        self.assertEqual(self.check(), [])

    def test_move_offline_requires_unchanged_prose_and_evidence(self):
        self.split_subject()
        self.publish()
        old = self.index.read_bytes()
        moved = self.subject.rename(self.root / "docs/next.md")
        original = moved.read_text()
        moved.write_text(original.replace("generalize", "fail"))
        self.assertTrue(self.check(write=True))
        self.assertEqual(old, self.index.read_bytes())
        moved.write_text(original)
        self.assertEqual(self.check(write=True), [])
        self.assertIn("docs/next.md", self.home.read_text())
        self.assertEqual(self.check(), [])
        self.assertEqual(self.check(fresh=self.rows), [])

    def test_subjects_need_a_slot_and_a_lead(self):
        self.split_subject()
        home = self.home.read_text()
        self.home.write_text(home.split("<!-- subjects")[0])
        self.assertIn("<!-- subjects -->", self.check(True, self.rows)[0])
        self.home.write_text(home)
        self.subject.write_text("## Details\n\n" + self.subject.read_text())
        self.assertIn("opening paragraph", self.check(True, self.rows)[0])
        self.assertFalse(self.index.exists())

    def test_removing_an_edge_never_strands_a_subject(self):
        self.split_subject()
        self.publish()
        before = self.home.read_text()
        self.rows["q"]["uses"] = []
        self.assertIn("unreachable", self.check(True, self.rows)[0])
        self.assertEqual(self.home.read_text(), before)
        self.home.write_text(before + "\nSee the [question](docs/answers.md).\n")
        self.publish()
        self.assertEqual(self.home.read_text().count("docs/answers.md"), 1)
        self.assertEqual(self.check(), [])

    def test_only_direct_neighbors_in_both_directions(self):
        self.split_subject()
        self.rows["q"]["uses"] = []
        self.rows["a"]["direct"] = ["q"]
        self.rows["x"] = dict(self.rows["q"], uses=["q"], text="Another question?")
        (self.root / "docs/further.md").write_text(
            "# Further\n\n<!-- finding:x -->\n\n<!-- /finding -->\n"
        )
        self.subject.write_text(self.subject.read_text() + "\n[Further](further.md)\n")
        self.publish()
        self.assertIn("answers.md", self.home.read_text())
        self.assertNotIn("further.md", self.home.read_text())
        self.assertEqual(self.check(), [])

    def test_subjects_block_cannot_swallow_a_finding(self):
        self.home.write_text(
            "<!-- subjects -->\n\n" + self.home.read_text() + "\n<!-- /subjects -->\n"
        )
        with self.assertRaisesRegex(ValueError, "inside subjects"):
            self.check(True, self.rows)
        self.assertFalse(self.index.exists())

    def test_multiple_headlines_promote_one_independent_subject(self):
        self.split_subject()
        comparator = self.root / "comparator"
        comparator.mkdir()
        (comparator / "formalization.yaml").write_text('version: "v0.3"\n')
        names = ["Headline.x", "Headline.y"]
        proofs = "".join(f"theorem {n} : True := trivial\n" for n in names)
        (comparator / "Challenge.lean").write_text(
            proofs.replace("trivial", "by sorry")
        )
        (comparator / "Solution.lean").write_text(proofs)
        self.rows["q"].update(
            kind="theorem",
            uses=[],
            evidence={n: "comparator/Solution.lean" for n in names},
        )
        self.subject.write_text(
            self.subject.read_text()
            + "\n"
            + "".join(f'[{n}](../comparator/Solution.lean "lean:{n}")\n' for n in names)
        )
        self.publish()
        readme = self.home.read_text()
        self.assertEqual(readme.count("docs/answers.md"), 1)
        self.assertIn("[Challenge statement 1]", readme)
        self.assertIn("[Challenge statement 2]", readme)
        self.assertIn("comparator/Challenge.lean#L1", readme)
        self.assertIn("comparator/Challenge.lean#L2", readme)
        self.assertEqual(self.check(), [])
