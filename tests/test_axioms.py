import contextlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from mathdocs.__main__ import main
from mathdocs.axioms import check_axiom_output, parse_axiom_output, unwrap_axiom_lines


PERMITTED = {"propext", "Classical.choice", "Quot.sound"}


def _write_stub_lake(bin_dir: Path, body: str) -> None:
    lake = bin_dir / "lake"
    lake.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    lake.chmod(lake.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _write_project(
    root: Path,
    theorem_names: list[str],
    audit_text: str,
    permitted_axioms: list[str] | None = None,
) -> None:
    comp = root / "comparator"
    comp.mkdir(parents=True, exist_ok=True)
    (comp / "config.json").write_text(
        json.dumps(
            {
                "challenge_module": "comparator.Challenge",
                "solution_module": "comparator.Solution",
                "enable_nanoda": True,
                "permitted_axioms": permitted_axioms
                if permitted_axioms is not None
                else ["propext", "Quot.sound", "Classical.choice"],
                "theorem_names": theorem_names,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (comp / "axiom-audit.lean").write_text(audit_text, encoding="utf-8")


class AxiomParserTests(unittest.TestCase):
    def test_multiline_wrapped_output(self):
        output = (
            "'Aporia.Very.Long.Namespace.theorem_with_prime'' depends on axioms: [propext,\n"
            "  Classical.choice,\n"
            "  Quot.sound]\n"
            "'Aporia.Another.Long.Name' depends on axioms:\n"
            "  [propext, Quot.sound]\n"
            "'Aporia.Third.Long.Name'\n"
            "  depends on axioms: [\n"
            "    Classical.choice,\n"
            "    propext\n"
            "  ]\n"
        )
        decls, errors = parse_axiom_output(output)
        self.assertEqual(errors, [])
        self.assertEqual(
            decls,
            {
                "Aporia.Very.Long.Namespace.theorem_with_prime'": [
                    "propext",
                    "Classical.choice",
                    "Quot.sound",
                ],
                "Aporia.Another.Long.Name": ["propext", "Quot.sound"],
                "Aporia.Third.Long.Name": ["Classical.choice", "propext"],
            },
        )
        self.assertEqual(
            check_axiom_output(
                output,
                [
                    "Aporia.Very.Long.Namespace.theorem_with_prime'",
                    "Aporia.Another.Long.Name",
                    "Aporia.Third.Long.Name",
                ],
                PERMITTED,
            ),
            [],
        )

    def test_zero_axiom_theorem(self):
        output = "'Headline.pure_theorem' does not depend on any axioms\n"
        decls, errors = parse_axiom_output(output)
        self.assertEqual(errors, [])
        self.assertEqual(decls, {"Headline.pure_theorem": []})
        self.assertEqual(
            check_axiom_output(output, ["Headline.pure_theorem"], PERMITTED),
            [],
        )

    def test_rejects_sorry_and_custom_axioms(self):
        output = (
            "'Headline.good' depends on axioms: [propext, Classical.choice]\n"
            "'Headline.bad_sorry' depends on axioms: [propext, sorryAx]\n"
            "'Headline.bad_custom' depends on axioms: [MyCustomAxiom]\n"
        )
        errors = check_axiom_output(
            output,
            ["Headline.good", "Headline.bad_sorry", "Headline.bad_custom"],
            PERMITTED,
        )
        self.assertEqual(len(errors), 2)
        self.assertTrue(
            any("Headline.bad_sorry" in e and "sorryAx" in e for e in errors)
        )
        self.assertTrue(
            any("Headline.bad_custom" in e and "MyCustomAxiom" in e for e in errors)
        )

    def test_rejects_missing_theorem(self):
        output = "'Headline.first' depends on axioms: [propext]\n"
        errors = check_axiom_output(
            output,
            ["Headline.first", "Headline.second"],
            PERMITTED,
        )
        self.assertEqual(
            errors,
            ["Headline.second: missing from axiom audit output"],
        )

    def test_rejects_unexpected_output(self):
        output = (
            "warning: comparator/Challenge.lean:10:8: declaration uses 'sorry'\n"
            "'Headline.first' depends on axioms: [propext]\n"
        )
        errors = check_axiom_output(output, ["Headline.first"], PERMITTED)
        self.assertEqual(len(errors), 1)
        self.assertIn("unexpected axiom audit output", errors[0])

    def test_unwrap_preserves_leading_orphan_line(self):
        self.assertEqual(
            unwrap_axiom_lines("  stray indented line\n"), ["stray indented line"]
        )


class AxiomCLIIntegrationTests(unittest.TestCase):
    def _run_cli(self, bin_dir: Path, argv: list[str]) -> tuple[int, str, str]:
        old_path = os.environ.get("PATH", "")
        stdout = io.StringIO()
        stderr = io.StringIO()
        try:
            os.environ["PATH"] = f"{bin_dir}:{old_path}"
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main(argv)
        finally:
            os.environ["PATH"] = old_path
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_passes_multiline_and_zero_axiom(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            _write_project(
                root,
                ["Headline.pure_result", "Headline.very_long_theorem_name"],
                "import comparator.Solution\n#print axioms Headline.pure_result\n#print axioms Headline.very_long_theorem_name\n",
            )
            _write_stub_lake(
                bin_dir,
                'if [ "$1" != "env" ] || [ "$2" != "lean" ] || [ "$3" != "--trust=0" ]; then exit 2; fi\n'
                "printf \"'Headline.pure_result' does not depend on any axioms\\n\"\n"
                "printf \"'Headline.very_long_theorem_name' depends on axioms: [propext,\\n\"\n"
                'printf "  Classical.choice,\\n"\n'
                'printf "  Quot.sound]\\n"\n',
            )
            code, out, err = self._run_cli(bin_dir, ["axioms", str(root)])
            self.assertEqual(code, 0, err)
            self.assertEqual(err, "")
            self.assertIn("Headline.pure_result", out)

    def test_negative_control_challenge_import_flags_sorryAx(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            _write_project(
                root,
                ["Headline.main_thm"],
                "import comparator.Challenge\n#print axioms Headline.main_thm\n",
            )
            _write_stub_lake(
                bin_dir,
                'if grep -q "comparator.Challenge" "$4"; then\n'
                "  printf \"'Headline.main_thm' depends on axioms: [propext, sorryAx]\\n\"\n"
                "else\n"
                "  printf \"'Headline.main_thm' depends on axioms: [propext]\\n\"\n"
                "fi\n",
            )
            code, _out, err = self._run_cli(bin_dir, ["axioms", str(root)])
            self.assertNotEqual(code, 0)
            self.assertIn("sorryAx", err)
            self.assertIn("Headline.main_thm", err)

    def test_negative_control_missing_config_theorem(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            _write_project(
                root,
                ["Headline.present", "Headline.omitted"],
                "import comparator.Solution\n#print axioms Headline.present\n",
            )
            _write_stub_lake(
                bin_dir,
                "printf \"'Headline.present' depends on axioms: [propext, Quot.sound]\\n\"\n",
            )
            code, _out, err = self._run_cli(bin_dir, ["axioms", str(root)])
            self.assertNotEqual(code, 0)
            self.assertIn("Headline.omitted", err)
            self.assertIn("missing from axiom audit output", err)

    def test_negative_control_lean_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            _write_project(
                root,
                ["Headline.main_thm"],
                "import comparator.Solution\n#print axioms Headline.main_thm\n",
            )
            _write_stub_lake(
                bin_dir,
                'echo "unknown identifier Headline.main_thm" >&2\nexit 1\n',
            )
            code, _out, err = self._run_cli(bin_dir, ["axioms", str(root)])
            self.assertNotEqual(code, 0)
            self.assertIn("exited with code 1", err)
            self.assertIn("unknown identifier", err)

    def test_custom_audit_file_with_no_require_theorems(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            _write_project(
                root,
                ["Headline.main_thm"],
                "import comparator.Solution\n#print axioms Headline.main_thm\n",
            )
            scripts = root / "scripts"
            scripts.mkdir()
            (scripts / "Axioms.lean").write_text(
                "import MyLib\n#print axioms MyLib.internal_lemma\n",
                encoding="utf-8",
            )
            _write_stub_lake(
                bin_dir,
                "printf \"'MyLib.internal_lemma' does not depend on any axioms\\n\"\n",
            )
            code, out, err = self._run_cli(
                bin_dir,
                [
                    "axioms",
                    str(root),
                    "--audit-file",
                    "scripts/Axioms.lean",
                    "--no-require-theorems",
                ],
            )
            self.assertEqual(code, 0, err)
            self.assertIn("MyLib.internal_lemma", out)


if __name__ == "__main__":
    unittest.main()
