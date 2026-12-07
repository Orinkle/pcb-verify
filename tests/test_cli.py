"""W4 CLI 自测：基线一条命令等价、变异体 code 命中、退出码、产物过 schema。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from kernel import cli, findings  # noqa: E402

FIXTURE = REPO_ROOT / "fixtures" / "blink" / "out"
TRUTH = FIXTURE / "netlist.net"
PAD_TRUTH = REPO_ROOT / "fixtures" / "blink" / "pad-truth.json"
MUTANTS = REPO_ROOT / "fixtures" / "mutants"


_PASTE_GERBER = """%FSLAX45Y45*%
%MOMM*%
%TF.FileFunction,Paste,TopSide*%
%ADD10C,0.5*%
G01X10000Y10000D03*
M02*
"""

_PROFILE_GERBER = """%FSLAX45Y45*%
%MOMM*%
%TF.FileFunction,Profile,NP*%
%ADD10C,0.5*%
G01X10000Y10000D03*
M02*
"""


def _run(package: Path, out: Path, mode: str | None = None) -> int:
    argv = ["--package", str(package), "--truth", str(TRUTH),
            "--pad-truth", str(PAD_TRUTH), "--out", str(out)]
    if mode:
        argv += ["--mode", mode]
    return cli.run(argv)


class TestBaselineCli(unittest.TestCase):
    def test_baseline_equivalent_and_outputs_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            code = _run(FIXTURE, out)
            self.assertEqual(code, 0)
            verdict = json.loads((out / "verdict.json").read_text(encoding="utf-8"))
            findings_doc = json.loads((out / "findings.json").read_text(encoding="utf-8"))
            manifest = json.loads((out / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(verdict["verdict"], "equivalent")
            self.assertEqual(verdict["exit_code"], 0)
            self.assertTrue(all(c["status"] == "pass" for c in verdict["checks"]))
            findings.validate_findings(findings_doc)
            findings.validate(verdict, findings.load_schema("verdict.schema.json"))
            findings.validate(manifest, findings.load_schema("run-manifest.schema.json"))
            self.assertEqual(manifest["kernel"]["stdlib_only"], True)
            self.assertRegex(manifest["tool"]["commit"], r"^[a-f0-9]{7,40}$")

    def test_missing_pad_mutant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            code = _run(MUTANTS / "M4_missing_pad", out)
            self.assertEqual(code, 0)  # observe 下有发现也返回 0
            doc = json.loads((out / "findings.json").read_text(encoding="utf-8"))
            codes = {f["code"] for f in doc}
            self.assertIn("MISSING_PAD", codes)

    def test_missing_via_mutant(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            _run(MUTANTS / "M3_missing_via", out)
            doc = json.loads((out / "findings.json").read_text(encoding="utf-8"))
            codes = {f["code"] for f in doc}
            self.assertIn("MISSING_VIA", codes)

    def test_enforce_exit_two_observe_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_e = Path(tmp) / "enforce"
            self.assertEqual(_run(MUTANTS / "M2_short", out_e, "enforce"), 2)
            out_o = Path(tmp) / "observe"
            self.assertEqual(_run(MUTANTS / "M2_short", out_o, "observe"), 0)

    def test_mode_b_without_pad_truth_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            argv = ["--package", str(FIXTURE), "--truth", str(TRUTH),
                    "--out", str(out)]
            self.assertEqual(cli.run(argv), 3)
            verdict = json.loads(
                (out / "verdict.json").read_text(encoding="utf-8"))
            self.assertEqual(verdict["verdict"], "blocked")
            self.assertEqual(verdict["input_mode"], "B")
            manifest = json.loads(
                (out / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertIn("Mode B: 缺 pad-truth", manifest["notes"])
            checks = {c["id"]: c["status"] for c in verdict["checks"]}
            self.assertEqual(checks["pad_net_assignment"], "unverified")

    def test_non_diagnostic_records_false_in_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            self.assertEqual(_run(FIXTURE, out), 0)
            manifest = json.loads(
                (out / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertIn("diagnostic: false", manifest["notes"])

    def test_diagnostic_does_not_change_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            argv = ["--package", str(FIXTURE), "--truth", str(TRUTH),
                    "--pad-truth", str(PAD_TRUTH), "--out", str(out),
                    "--diagnostic"]
            self.assertEqual(cli.run(argv), 0)
            verdict = json.loads((out / "verdict.json").read_text(encoding="utf-8"))
            self.assertEqual(verdict["verdict"], "equivalent")
            self.assertEqual(verdict["exit_code"], 0)
            manifest = json.loads(
                (out / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertIn("diagnostic: true", manifest["notes"])


    def test_empty_parse_blocked_counts_unverified(self) -> None:
        # T5 护栏：只有钢网 / 板框层的空包，重建侧为 0，计数检查不得判 pass，
        # verdict blocked、exit 3、计数 unverified，护栏 finding 留痕。
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            pkg.mkdir()
            (pkg / "P01.gbr").write_text(
                _PASTE_GERBER, encoding="utf-8", newline="\n")
            (pkg / "O01.gbr").write_text(
                _PROFILE_GERBER, encoding="utf-8", newline="\n")
            manifest = {"files": [
                {"name": "P01.gbr", "role": "other", "kind": "gerber"},
                {"name": "O01.gbr", "role": "other", "kind": "gerber"},
            ]}
            (pkg / "manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8", newline="\n")
            out = Path(tmp) / "run"
            argv = ["--package", str(pkg), "--truth", str(TRUTH),
                    "--pad-truth", str(PAD_TRUTH), "--out", str(out)]
            self.assertEqual(cli.run(argv), 3)
            verdict = json.loads(
                (out / "verdict.json").read_text(encoding="utf-8"))
            self.assertEqual(verdict["verdict"], "blocked")
            self.assertEqual(verdict["exit_code"], 3)
            checks = {c["id"]: c["status"] for c in verdict["checks"]}
            for cid in ("pad_count", "multi_pin_net_count",
                        "net_size_distribution"):
                self.assertEqual(checks[cid], "unverified", cid)
            doc = json.loads(
                (out / "findings.json").read_text(encoding="utf-8"))
            self.assertIn("INTERNAL_ERROR", {f["code"] for f in doc})
            manifest_doc = json.loads(
                (out / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertIn("empty-parse guardrail", manifest_doc["notes"])


class TestReportShell(unittest.TestCase):
    def test_report_writes_markdown(self) -> None:
        from cli import pcb_verify
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            _run(FIXTURE, out)
            rc = pcb_verify.main(["report", "--out", str(out)])
            self.assertEqual(rc, 0)
            report = (out / "report.md").read_text(encoding="utf-8")
            self.assertIn("verdict", report)


if __name__ == "__main__":
    unittest.main()
